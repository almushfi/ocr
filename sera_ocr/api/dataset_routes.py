from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from sera_ocr.api.dataset_schemas import DatasetCreate, DatasetOut, DatasetUpdate, EventOut, RevisionsAdd, SampleOut, TrainingDataCandidate, VersionCreate, VersionOut
from sera_ocr.api.routes import get_current_user, get_session
from sera_ocr.dataset.services import DatasetConflict, DatasetError, DatasetPermissionError, add_revisions, create_dataset, create_version, publish, require_manager, validate_and_split
from sera_ocr.persistence.base import utcnow
from sera_ocr.persistence.models import Annotation, AnnotationRegion, AnnotationRevision, Dataset, DatasetEvent, DatasetSample, DatasetVersion, Document, OcrJob, OcrResult, User

router = APIRouter(prefix="/api/v1")


def fail(exc):
    code = status.HTTP_403_FORBIDDEN if isinstance(exc, DatasetPermissionError) else status.HTTP_409_CONFLICT if isinstance(exc, DatasetConflict) else status.HTTP_422_UNPROCESSABLE_CONTENT
    raise HTTPException(code, detail={"code": "DATASET_ERROR", "message": str(exc)}) from exc


def get_version(session, version_id):
    version = session.scalar(select(DatasetVersion).where(DatasetVersion.id == version_id).options(selectinload(DatasetVersion.dataset)))
    if not version: raise HTTPException(404, detail={"code": "VERSION_NOT_FOUND", "message": "Dataset version not found"})
    return version


@router.get("/training-data/candidates", response_model=list[TrainingDataCandidate])
def training_data_candidates(session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    try:
        require_manager(user)
    except DatasetPermissionError as exc:
        fail(exc)
    rows = session.execute(
        select(
            AnnotationRevision.id,
            Annotation.id,
            Document.id,
            Document.original_filename,
            func.count(AnnotationRegion.id),
            Annotation.updated_at,
        )
        .join(Annotation, Annotation.current_revision_id == AnnotationRevision.id)
        .join(OcrResult, OcrResult.id == Annotation.source_result_id)
        .join(OcrJob, OcrJob.id == OcrResult.job_id)
        .join(Document, Document.id == OcrJob.document_id)
        .outerjoin(AnnotationRegion, AnnotationRegion.revision_id == AnnotationRevision.id)
        .where(Annotation.state == "APPROVED", Annotation.purpose == "OCR_TRANSCRIPTION")
        .group_by(AnnotationRevision.id, Annotation.id, Document.id, Document.original_filename, Annotation.updated_at)
        .order_by(Annotation.updated_at.desc())
    ).all()
    return [TrainingDataCandidate(revision_id=revision_id, annotation_id=annotation_id, document_id=document_id, filename=filename, region_count=region_count, approved_at=approved_at) for revision_id, annotation_id, document_id, filename, region_count, approved_at in rows]


@router.post("/datasets", response_model=DatasetOut, status_code=201)
def create(body: DatasetCreate, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    try: return create_dataset(session, user, body.name, body.description, body.dataset_type)
    except (DatasetError, DatasetPermissionError) as exc: fail(exc)


@router.get("/datasets")
def list_all(search: str | None = None, dataset_type: str | None = None, state: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), session: Session = Depends(get_session), _: User = Depends(get_current_user)):
    query = select(Dataset)
    if search: query = query.where(or_(Dataset.name.ilike(f"%{search}%"), Dataset.description.ilike(f"%{search}%")))
    if dataset_type: query = query.where(Dataset.dataset_type == dataset_type)
    if state: query = query.where(Dataset.versions.any(DatasetVersion.state == state))
    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = list(session.scalars(query.order_by(Dataset.created_at.desc()).offset((page-1)*page_size).limit(page_size)))
    return {"items": [DatasetOut.model_validate(x) for x in items], "page": page, "page_size": page_size, "total": total}


@router.patch("/datasets/{dataset_id}", response_model=DatasetOut)
def update(dataset_id: str, body: DatasetUpdate, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    item = session.get(Dataset, dataset_id)
    if not item: raise HTTPException(404, detail="Dataset not found")
    try: require_manager(user)
    except DatasetPermissionError as exc: fail(exc)
    if body.name is not None: item.name = body.name.strip()
    if "description" in body.model_fields_set: item.description = body.description
    session.add(DatasetEvent(dataset_id=item.id, version_id=None, actor_id=user.id, action="DATASET_UPDATED", detail={"fields": sorted(body.model_fields_set)}, created_at=utcnow()))
    session.commit(); session.refresh(item); return item


@router.post("/datasets/{dataset_id}/versions", response_model=VersionOut, status_code=201)
def new_version(dataset_id: str, body: VersionCreate, request: Request, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    item = session.get(Dataset, dataset_id)
    if not item: raise HTTPException(404, detail="Dataset not found")
    try:
        version = create_version(session, user, item, body.random_seed, (body.train_ratio, body.validation_ratio, body.test_ratio))
        if body.annotation_revision_ids: add_revisions(session, user, get_version(session, version.id), body.annotation_revision_ids)
        return get_version(session, version.id)
    except (DatasetError, DatasetPermissionError) as exc: session.rollback(); fail(exc)


@router.get("/datasets/{dataset_id}/versions", response_model=list[VersionOut])
def versions(dataset_id: str, session: Session = Depends(get_session), _: User = Depends(get_current_user)):
    return list(session.scalars(select(DatasetVersion).where(DatasetVersion.dataset_id == dataset_id).order_by(DatasetVersion.version_number.desc())))


@router.post("/dataset-versions/{version_id}/annotations")
def add(version_id: str, body: RevisionsAdd, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    try: return {"added": add_revisions(session, user, get_version(session, version_id), body.annotation_revision_ids)}
    except (DatasetError, DatasetPermissionError) as exc: session.rollback(); fail(exc)


@router.post("/dataset-versions/{version_id}/validate")
def validate(version_id: str, request: Request, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    try: return validate_and_split(session, request.app.state.storage, user, get_version(session, version_id))
    except (DatasetError, DatasetPermissionError) as exc: session.rollback(); fail(exc)


@router.post("/dataset-versions/{version_id}/publish", response_model=VersionOut)
def freeze(version_id: str, request: Request, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    try: return publish(session, request.app.state.storage, user, get_version(session, version_id))
    except (DatasetError, DatasetPermissionError) as exc: session.rollback(); fail(exc)


@router.get("/dataset-versions/{version_id}/samples")
def samples(version_id: str, kind: str | None = None, split: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200), session: Session = Depends(get_session), _: User = Depends(get_current_user)):
    get_version(session, version_id); q = select(DatasetSample).where(DatasetSample.version_id == version_id)
    if kind: q = q.where(DatasetSample.sample_kind == kind)
    if split: q = q.where(DatasetSample.split == split)
    total = session.scalar(select(func.count()).select_from(q.subquery())) or 0; rows = list(session.scalars(q.order_by(DatasetSample.created_at, DatasetSample.id).offset((page-1)*page_size).limit(page_size)))
    return {"items": [SampleOut.model_validate(x) for x in rows], "page": page, "page_size": page_size, "total": total}


@router.get("/datasets/{dataset_id}/events", response_model=list[EventOut])
def events(dataset_id: str, session: Session = Depends(get_session), _: User = Depends(get_current_user)):
    return list(session.scalars(select(DatasetEvent).where(DatasetEvent.dataset_id == dataset_id).order_by(DatasetEvent.created_at.desc())))


@router.get("/dataset-versions/{version_id}/export", response_class=FileResponse)
def export(version_id: str, request: Request, session: Session = Depends(get_session), _: User = Depends(get_current_user)):
    version = get_version(session, version_id)
    if not version.export_storage_key: raise HTTPException(409, detail={"code": "NOT_PUBLISHED", "message": "Publish the validated version first"})
    return FileResponse(request.app.state.storage.path_for(version.export_storage_key), media_type="application/zip", filename=f"dataset-v{version.version_number}-paddleocr.zip")
