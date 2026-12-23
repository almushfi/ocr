import logging
import statistics
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, selectinload

from sera_ocr.application.uploads import ValidatedUpload
from sera_ocr.domain.enums import DocumentStatus, OcrJobStatus
from sera_ocr.ocr.paddle_adapter import EngineCache
from sera_ocr.persistence.models import (
    AuditLog,
    Document,
    DocumentPage,
    ModelPipeline,
    OcrJob,
    OcrResult,
    OcrTextRegion,
    User,
    UserRole,
)
from sera_ocr.storage.local import LocalStorage

logger = logging.getLogger(__name__)


def now() -> datetime:
    return datetime.now(timezone.utc)


def get_or_create_user(session: Session, subject: str) -> tuple[User, bool]:
    user = session.scalar(select(User).where(User.subject == subject))
    created = user is None
    if user is None:
        user = User(subject=subject, display_name=subject)
        session.add(user)
        session.flush()
    if not user.is_active:
        raise PermissionError("inactive user")
    return user, created


def sync_user_roles(session: Session, user: User, roles: set[str]) -> bool:
    existing = {assignment.role: assignment for assignment in user.roles}
    removed_roles = set(existing) - roles
    added_roles = roles - set(existing)
    for removed in removed_roles:
        session.delete(existing[removed])
    for added in added_roles:
        user.roles.append(UserRole(role=added, created_at=now()))
    return bool(removed_roles or added_roles)


def create_document_job(
    session: Session,
    storage: LocalStorage,
    upload: ValidatedUpload,
    user: User,
    pipeline: ModelPipeline,
    device: str,
    preprocessing: dict[str, Any],
    pipeline_revision_id: str | None = None,
) -> OcrJob:
    if device not in {"cpu", "gpu"}:
        raise ValueError("device must be cpu or gpu")
    document = Document(
        original_filename=upload.filename,
        media_type=upload.media_type,
        storage_key="pending",
        sha256=upload.sha256,
        byte_size=len(upload.content),
        page_count=len(upload.pages),
        status=DocumentStatus.ACCEPTED,
        created_by_id=user.id,
    )
    session.add(document)
    session.flush()
    source_key = f"documents/{document.id}/source.{upload.extension}"
    storage.write_bytes(source_key, upload.content)
    document.storage_key = source_key
    for page in upload.pages:
        # A single uploaded image is already the exact page artifact. Reusing
        # its durable source object avoids a duplicate write + fsync on the
        # latency-sensitive OCR path. Rendered PDF pages remain independent.
        if len(upload.pages) == 1 and page.sha256 == upload.sha256 and page.content is upload.content:
            page_key = source_key
        else:
            page_key = f"documents/{document.id}/pages/{page.number:05d}.{page.extension}"
            storage.write_bytes(page_key, page.content)
        document.pages.append(
            DocumentPage(
                page_number=page.number,
                width=page.width,
                height=page.height,
                storage_key=page_key,
                sha256=page.sha256,
            )
        )
    job = OcrJob(
        document=document,
        pipeline_id=pipeline.id,
        requested_by_id=user.id,
        status=OcrJobStatus.QUEUED,
        device=device,
        preprocessing=preprocessing,
        pipeline_revision_id=pipeline_revision_id,
    )
    session.add(job)
    session.flush()
    session.add(AuditLog(actor_id=user.id, action="ocr.job.create", resource_type="ocr_job", resource_id=job.id, outcome="SUCCESS", detail={"page_count": len(upload.pages)}, created_at=now()))
    session.commit()
    return job


def create_existing_document_job(session: Session, document: Document, user: User, pipeline: ModelPipeline, device: str, preprocessing: dict[str, Any], pipeline_revision_id: str | None = None) -> OcrJob:
    if device not in {"cpu", "gpu"}:
        raise ValueError("device must be cpu or gpu")
    job = OcrJob(document=document, pipeline_id=pipeline.id, pipeline_revision_id=pipeline_revision_id, requested_by_id=user.id, status=OcrJobStatus.QUEUED, device=device, preprocessing=preprocessing)
    document.status = DocumentStatus.ACCEPTED
    session.add(job)
    session.flush()
    session.add(AuditLog(actor_id=user.id, action="ocr.job.create", resource_type="ocr_job", resource_id=job.id, outcome="SUCCESS", detail={"existing_document": True, "page_count": document.page_count}, created_at=now()))
    session.commit()
    return job


def list_documents_query(search: str | None, status: str | None, sort: str) -> Select[tuple[Document]]:
    query = select(Document)
    if search:
        escaped = search.replace("%", "\\%").replace("_", "\\_")
        query = query.where(or_(Document.original_filename.ilike(f"%{escaped}%", escape="\\"), Document.sha256 == search))
    if status:
        query = query.where(Document.status == status)
    orders = {
        "created_at": Document.created_at.asc(),
        "-created_at": Document.created_at.desc(),
        "filename": Document.original_filename.asc(),
        "-filename": Document.original_filename.desc(),
    }
    if sort not in orders:
        raise ValueError("unsupported sort")
    return query.order_by(orders[sort])


def claim_job(session: Session) -> OcrJob | None:
    query = select(OcrJob).where(OcrJob.status == OcrJobStatus.QUEUED).order_by(OcrJob.created_at).limit(1)
    if session.bind and session.bind.dialect.name == "postgresql":
        query = query.with_for_update(skip_locked=True)
    job = session.scalar(query)
    if job is None:
        session.rollback()
        return None
    job.status = OcrJobStatus.RUNNING
    job.started_at = now()
    job.document.status = DocumentStatus.PROCESSING
    session.commit()
    return job


def process_job(session: Session, storage: LocalStorage, engines: EngineCache, job_id: str) -> None:
    job = session.scalar(
        select(OcrJob)
        .where(OcrJob.id == job_id)
        .options(selectinload(OcrJob.document).selectinload(Document.pages))
    )
    if job is None or job.status != OcrJobStatus.RUNNING:
        return
    pipeline = session.get(ModelPipeline, job.pipeline_id)
    if pipeline is None or not pipeline.is_available:
        _fail_job(session, job, "MODEL_UNAVAILABLE", "configured model pipeline is unavailable")
        return
    try:
        engine = engines.get(Path(pipeline.detector_path), Path(pipeline.recognizer_path), job.device)
        for page in sorted(job.document.pages, key=lambda value: value.page_number):
            prediction = engine.predict(storage.path_for(page.storage_key), job.preprocessing)
            confidences = [region.confidence for region in prediction.regions]
            result = OcrResult(
                job_id=job.id,
                page_id=page.id,
                raw_result=prediction.raw,
                inference_ms=prediction.inference_ms,
                average_confidence=statistics.fmean(confidences) if confidences else None,
                created_at=now(),
            )
            result.regions = [
                OcrTextRegion(sequence=index, polygon=region.polygon, text=region.text, confidence=region.confidence)
                for index, region in enumerate(prediction.regions)
            ]
            session.add(result)
        job.status = OcrJobStatus.COMPLETED
        job.completed_at = now()
        job.document.status = DocumentStatus.COMPLETED
        session.add(AuditLog(actor_id=job.requested_by_id, action="ocr.job.complete", resource_type="ocr_job", resource_id=job.id, outcome="SUCCESS", detail={"page_count": len(job.document.pages)}, created_at=now()))
        session.commit()
    except Exception as exc:
        session.rollback()
        current = session.get(OcrJob, job_id)
        if current is not None:
            _fail_job(session, current, "OCR_PROCESSING_FAILED", "OCR processing failed")
        logger.exception("OCR job failed", extra={"job_id": job_id, "error_type": type(exc).__name__})


def _fail_job(session: Session, job: OcrJob, code: str, message: str) -> None:
    job.status = OcrJobStatus.FAILED
    job.completed_at = now()
    job.error_code = code
    job.error_message = message
    job.document.status = DocumentStatus.FAILED
    session.add(AuditLog(actor_id=job.requested_by_id, action="ocr.job.fail", resource_type="ocr_job", resource_id=job.id, outcome="FAILURE", detail={"error_code": code}, created_at=now()))
    session.commit()
