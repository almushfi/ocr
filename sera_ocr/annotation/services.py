from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from sera_ocr.annotation.coordinates import PageGeometry, validate_polygon
from sera_ocr.annotation.crops import polygon_crop
from sera_ocr.application.services import now
from sera_ocr.domain.enums import AnnotationPurpose, AnnotationRegionStatus, AnnotationState, ReviewDecision, Role
from sera_ocr.persistence.models import (
    Annotation,
    AnnotationRegion,
    AnnotationReview,
    AnnotationRevision,
    AuditLog,
    Document,
    DocumentPage,
    OcrJob,
    OcrResult,
    OcrTextRegion,
    User,
)
from sera_ocr.storage.local import LocalStorage


class AnnotationError(ValueError):
    pass


class AnnotationConflict(AnnotationError):
    pass


class AnnotationPermissionError(PermissionError):
    pass


def role_names(user: User) -> set[str]:
    return {assignment.role for assignment in user.roles}


def require_role(user: User, *allowed: Role) -> None:
    roles = role_names(user)
    if Role.ADMINISTRATOR not in roles and not roles.intersection(role.value for role in allowed):
        raise AnnotationPermissionError("insufficient annotation permission")


def annotation_for_update(session: Session, annotation_id: str) -> Annotation:
    annotation = session.scalar(select(Annotation).where(Annotation.id == annotation_id).with_for_update())
    if annotation is None:
        raise AnnotationError("annotation not found")
    return annotation


def result_context(session: Session, result_id: str, user: User | None = None) -> tuple[OcrResult, DocumentPage, Document]:
    query = (
        select(OcrResult, DocumentPage, Document)
        .join(DocumentPage, DocumentPage.id == OcrResult.page_id)
        .join(OcrJob, OcrJob.id == OcrResult.job_id)
        .join(Document, Document.id == OcrJob.document_id)
        .where(OcrResult.id == result_id)
    )
    if user is not None:
        query = query.where(Document.created_by_id == user.id)
    row = session.execute(query).one_or_none()
    if row is None:
        raise AnnotationError("OCR result not found")
    return row


def create_annotation(session: Session, storage: LocalStorage, result_id: str, purpose: str, user: User) -> Annotation:
    require_role(user, Role.ANNOTATOR)
    if purpose not in {value.value for value in AnnotationPurpose}:
        raise AnnotationError("invalid annotation purpose")
    result, page, _ = result_context(session, result_id, user)
    session.execute(select(OcrResult.id).where(OcrResult.id == result.id).with_for_update()).scalar_one()
    existing = session.scalar(select(Annotation).where(Annotation.source_result_id == result_id, Annotation.purpose == purpose, Annotation.state != AnnotationState.SUPERSEDED).with_for_update())
    supersedes = None
    if existing is not None:
        if existing.state != AnnotationState.APPROVED:
            raise AnnotationConflict("an active annotation already exists")
        existing.state = AnnotationState.SUPERSEDED
        existing.version += 1
        supersedes = existing.id
    annotation = Annotation(source_result_id=result_id, state=AnnotationState.DRAFT, purpose=purpose, version=1, created_by_id=user.id, supersedes_id=supersedes)
    session.add(annotation)
    session.flush()
    source_regions = list(session.scalars(select(OcrTextRegion).where(OcrTextRegion.result_id == result.id).order_by(OcrTextRegion.sequence)))
    payload = [{"source_region_id": region.id, "polygon": region.polygon, "transcription": region.text, "status": AnnotationRegionStatus.NORMAL} for region in source_regions]
    revision = _create_revision(session, storage, annotation, page, payload, user, None)
    annotation.current_revision_id = revision.id
    session.add(AuditLog(actor_id=user.id, action="annotation.create", resource_type="annotation", resource_id=annotation.id, outcome="SUCCESS", detail={"purpose": purpose}, created_at=now()))
    session.commit()
    return load_annotation(session, annotation.id)


def save_revision(session: Session, storage: LocalStorage, annotation_id: str, expected_version: int, regions: list[dict[str, Any]], user: User, note: str | None) -> Annotation:
    require_role(user, Role.ANNOTATOR)
    annotation = annotation_for_update(session, annotation_id)
    _assert_owner(session, annotation, user)
    if annotation.version != expected_version:
        raise AnnotationConflict("annotation was changed by another user")
    if annotation.state not in {AnnotationState.DRAFT, AnnotationState.REJECTED}:
        raise AnnotationConflict("only draft or rejected annotations can be edited")
    _, page, _ = result_context(session, annotation.source_result_id, user)
    revision = _create_revision(session, storage, annotation, page, regions, user, note)
    annotation.current_revision_id = revision.id
    annotation.state = AnnotationState.DRAFT
    annotation.version += 1
    session.add(AuditLog(actor_id=user.id, action="annotation.revise", resource_type="annotation", resource_id=annotation.id, outcome="SUCCESS", detail={"revision_number": revision.revision_number}, created_at=now()))
    session.commit()
    return load_annotation(session, annotation.id)


def submit_annotation(session: Session, annotation_id: str, expected_version: int, user: User) -> Annotation:
    require_role(user, Role.ANNOTATOR)
    annotation = annotation_for_update(session, annotation_id)
    _assert_owner(session, annotation, user)
    if annotation.version != expected_version or annotation.state != AnnotationState.DRAFT:
        raise AnnotationConflict("annotation is not the expected draft version")
    if not annotation.current_revision_id:
        raise AnnotationError("annotation has no revision")
    annotation.state = AnnotationState.SUBMITTED
    annotation.version += 1
    session.add(AuditLog(actor_id=user.id, action="annotation.submit", resource_type="annotation", resource_id=annotation.id, outcome="SUCCESS", detail={}, created_at=now()))
    session.commit()
    return load_annotation(session, annotation.id)


def review_annotation(session: Session, annotation_id: str, expected_version: int, decision: str, reason: str | None, user: User) -> Annotation:
    require_role(user, Role.REVIEWER)
    annotation = annotation_for_update(session, annotation_id)
    result_context(session, annotation.source_result_id)
    if annotation.version != expected_version or annotation.state != AnnotationState.SUBMITTED:
        raise AnnotationConflict("annotation is not the expected submitted version")
    if annotation.created_by_id == user.id and Role.ADMINISTRATOR not in role_names(user):
        raise AnnotationPermissionError("annotators cannot review their own annotation")
    if decision not in {value.value for value in ReviewDecision}:
        raise AnnotationError("invalid review decision")
    if decision == ReviewDecision.REJECTED and not reason:
        raise AnnotationError("rejection reason is required")
    review = AnnotationReview(annotation_id=annotation.id, revision_id=annotation.current_revision_id, reviewer_id=user.id, decision=decision, reason=reason, created_at=now())
    session.add(review)
    annotation.state = AnnotationState.APPROVED if decision == ReviewDecision.APPROVED else AnnotationState.REJECTED
    annotation.version += 1
    session.add(AuditLog(actor_id=user.id, action=f"annotation.{decision.lower()}", resource_type="annotation", resource_id=annotation.id, outcome="SUCCESS", detail={"revision_id": annotation.current_revision_id}, created_at=now()))
    session.commit()
    return load_annotation(session, annotation.id)


def _create_revision(session: Session, storage: LocalStorage, annotation: Annotation, page: DocumentPage, regions: list[dict[str, Any]], user: User, note: str | None) -> AnnotationRevision:
    if len(regions) > 10_000:
        raise AnnotationError("too many annotation regions")
    current_number = session.scalar(select(AnnotationRevision.revision_number).where(AnnotationRevision.annotation_id == annotation.id).order_by(AnnotationRevision.revision_number.desc()).limit(1)) or 0
    revision = AnnotationRevision(annotation_id=annotation.id, revision_number=current_number + 1, parent_revision_id=annotation.current_revision_id, author_id=user.id, purpose=annotation.purpose, note=note, created_at=now())
    session.add(revision)
    session.flush()
    geometry = PageGeometry(page.width, page.height, page.rotation)
    page_path = storage.path_for(page.storage_key)
    seen_sources: set[str] = set()
    for sequence, item in enumerate(regions):
        status = str(item.get("status", AnnotationRegionStatus.NORMAL))
        if status not in {value.value for value in AnnotationRegionStatus}:
            raise AnnotationError("invalid region status")
        polygon = validate_polygon(item.get("polygon", []), geometry)
        transcription = str(item.get("transcription", ""))
        if len(transcription) > 10_000:
            raise AnnotationError("transcription is too long")
        if status == AnnotationRegionStatus.NORMAL and not transcription.strip():
            raise AnnotationError("normal regions require visible transcription")
        source_id = item.get("source_region_id")
        if source_id:
            if source_id in seen_sources:
                raise AnnotationError("source region cannot appear twice")
            valid_source = session.scalar(select(OcrTextRegion.id).where(OcrTextRegion.id == source_id, OcrTextRegion.result_id == annotation.source_result_id))
            if valid_source is None:
                raise AnnotationError("source region does not belong to the OCR result")
            seen_sources.add(source_id)
        crop_key = crop_hash = None
        if status != AnnotationRegionStatus.IGNORED:
            crop, crop_hash = polygon_crop(page_path, polygon)
            crop_key = f"annotations/{annotation.id}/revisions/{revision.revision_number:05d}/regions/{sequence:05d}.png"
            storage.write_bytes(crop_key, crop)
        revision.regions.append(AnnotationRegion(source_region_id=source_id, sequence=sequence, polygon=polygon, transcription=transcription, status=status, crop_storage_key=crop_key, crop_sha256=crop_hash))
    return revision


def _assert_owner(session: Session, annotation: Annotation, user: User) -> None:
    result_context(session, annotation.source_result_id, user)


def load_annotation(session: Session, annotation_id: str) -> Annotation:
    annotation = session.scalar(select(Annotation).where(Annotation.id == annotation_id).options(selectinload(Annotation.revisions).selectinload(AnnotationRevision.regions), selectinload(Annotation.reviews)))
    if annotation is None:
        raise AnnotationError("annotation not found")
    return annotation


def approved_training_revisions(session: Session):
    """Return only approved visible OCR transcription ground-truth revisions."""
    return session.scalars(
        select(AnnotationRevision)
        .join(Annotation, Annotation.current_revision_id == AnnotationRevision.id)
        .where(Annotation.state == AnnotationState.APPROVED, Annotation.purpose == AnnotationPurpose.OCR_TRANSCRIPTION)
    )
