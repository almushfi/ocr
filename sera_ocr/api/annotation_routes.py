from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from sera_ocr.annotation.services import (
    AnnotationConflict,
    AnnotationError,
    AnnotationPermissionError,
    create_annotation,
    load_annotation,
    review_annotation,
    role_names,
    save_revision,
    submit_annotation,
)
from sera_ocr.api.annotation_schemas import (
    AnnotationCreateRequest,
    AnnotationRegionResponse,
    AnnotationResponse,
    AnnotationReviewRequest,
    AnnotationRejectRequest,
    AnnotationReviewResponse,
    AnnotationRevisionResponse,
    AnnotationTransitionRequest,
    AnnotationUpdateRequest,
)
from sera_ocr.api.routes import get_current_user, get_session
from sera_ocr.domain.enums import Role
from sera_ocr.persistence.models import Annotation, AnnotationRegion, AnnotationRevision, Document, DocumentPage, OcrJob, OcrResult, OcrTextRegion, User

router = APIRouter(prefix="/api/v1")


def fail(exc: Exception):
    if isinstance(exc, AnnotationPermissionError):
        code, error = status.HTTP_403_FORBIDDEN, "FORBIDDEN"
    elif isinstance(exc, AnnotationConflict):
        code, error = status.HTTP_409_CONFLICT, "ANNOTATION_CONFLICT"
    else:
        code, error = status.HTTP_422_UNPROCESSABLE_CONTENT, "INVALID_ANNOTATION"
    raise HTTPException(code, detail={"code": error, "message": str(exc)}) from exc


def context(session: Session, annotation: Annotation):
    row = session.execute(
        select(Document, DocumentPage)
        .join(OcrJob, OcrJob.document_id == Document.id)
        .join(OcrResult, OcrResult.job_id == OcrJob.id)
        .join(DocumentPage, DocumentPage.id == OcrResult.page_id)
        .where(OcrResult.id == annotation.source_result_id)
    ).one()
    return row


def can_read(session: Session, annotation: Annotation, user: User) -> bool:
    document, _ = context(session, annotation)
    roles = role_names(user)
    return document.created_by_id == user.id or Role.REVIEWER in roles or Role.ADMINISTRATOR in roles


def serialize(session: Session, annotation: Annotation) -> AnnotationResponse:
    document, page = context(session, annotation)
    revisions = sorted(annotation.revisions, key=lambda item: item.revision_number)
    def revision_data(revision: AnnotationRevision) -> AnnotationRevisionResponse:
        source_ids = [region.source_region_id for region in revision.regions if region.source_region_id]
        confidences = dict(session.execute(select(OcrTextRegion.id, OcrTextRegion.confidence).where(OcrTextRegion.id.in_(source_ids))).all()) if source_ids else {}
        regions = []
        for region in sorted(revision.regions, key=lambda item: item.sequence):
            data = AnnotationRegionResponse.model_validate(region)
            data.source_confidence = confidences.get(region.source_region_id)
            if region.crop_storage_key:
                data.crop_url = f"/api/v1/annotations/{annotation.id}/revisions/{revision.id}/regions/{region.id}/crop"
            regions.append(data)
        return AnnotationRevisionResponse(id=revision.id, revision_number=revision.revision_number, parent_revision_id=revision.parent_revision_id, author_id=revision.author_id, purpose=revision.purpose, note=revision.note, created_at=revision.created_at, regions=regions)
    history = [revision_data(item) for item in revisions]
    current = next((item for item in history if item.id == annotation.current_revision_id), None)
    return AnnotationResponse(
        id=annotation.id, source_result_id=annotation.source_result_id, document_id=document.id, page_id=page.id,
        page_number=page.page_number, page_width=page.width, page_height=page.height, page_rotation=page.rotation,
        state=annotation.state, purpose=annotation.purpose, version=annotation.version, current_revision_id=annotation.current_revision_id,
        created_by_id=annotation.created_by_id, supersedes_id=annotation.supersedes_id, created_at=annotation.created_at, updated_at=annotation.updated_at,
        current_revision=current, revision_history=history,
        reviews=[AnnotationReviewResponse.model_validate(item) for item in sorted(annotation.reviews, key=lambda value: value.created_at)],
    )


@router.get("/documents/{document_id}/annotations", response_model=list[AnnotationResponse])
def document_annotations(document_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    document = session.scalar(select(Document).where(Document.id == document_id, Document.created_by_id == user.id))
    if document is None:
        raise HTTPException(404, detail={"code": "DOCUMENT_NOT_FOUND", "message": "Document not found"})
    items = session.scalars(
        select(Annotation).join(OcrResult, OcrResult.id == Annotation.source_result_id).join(OcrJob, OcrJob.id == OcrResult.job_id)
        .where(OcrJob.document_id == document_id).options(selectinload(Annotation.revisions).selectinload(AnnotationRevision.regions), selectinload(Annotation.reviews)).order_by(Annotation.created_at)
    ).unique().all()
    return [serialize(session, item) for item in items]


@router.get("/annotations/review-queue", response_model=list[AnnotationResponse])
def review_queue(session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    if Role.REVIEWER not in role_names(user) and Role.ADMINISTRATOR not in role_names(user):
        raise HTTPException(403, detail={"code": "FORBIDDEN", "message": "Reviewer role required"})
    items = session.scalars(select(Annotation).where(Annotation.state == "SUBMITTED").options(selectinload(Annotation.revisions).selectinload(AnnotationRevision.regions), selectinload(Annotation.reviews)).order_by(Annotation.updated_at)).unique().all()
    return [serialize(session, item) for item in items]


@router.get("/ocr-results/{result_id}/annotation", response_model=AnnotationResponse)
def active_for_result(result_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    annotation = session.scalar(select(Annotation).where(Annotation.source_result_id == result_id, Annotation.purpose == "OCR_TRANSCRIPTION", Annotation.state != "SUPERSEDED").options(selectinload(Annotation.revisions).selectinload(AnnotationRevision.regions), selectinload(Annotation.reviews)).order_by(Annotation.created_at.desc()))
    if annotation is None or not can_read(session, annotation, user):
        raise HTTPException(404, detail={"code": "ANNOTATION_NOT_FOUND", "message": "Annotation not found"})
    return serialize(session, annotation)


@router.post("/annotations", response_model=AnnotationResponse, status_code=201)
def create(body: AnnotationCreateRequest, request: Request, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    try:
        return serialize(session, create_annotation(session, request.app.state.storage, body.source_result_id, body.purpose, user))
    except (AnnotationError, AnnotationPermissionError) as exc:
        fail(exc)


@router.get("/annotations/{annotation_id}", response_model=AnnotationResponse)
def get(annotation_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    try:
        annotation = load_annotation(session, annotation_id)
    except AnnotationError as exc:
        raise HTTPException(404, detail={"code": "ANNOTATION_NOT_FOUND", "message": str(exc)}) from exc
    if not can_read(session, annotation, user):
        raise HTTPException(404, detail={"code": "ANNOTATION_NOT_FOUND", "message": "Annotation not found"})
    return serialize(session, annotation)


@router.patch("/annotations/{annotation_id}", response_model=AnnotationResponse)
def update(annotation_id: str, body: AnnotationUpdateRequest, request: Request, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    try:
        payload = [item.model_dump(mode="json") for item in body.regions]
        return serialize(session, save_revision(session, request.app.state.storage, annotation_id, body.expected_version, payload, user, body.note))
    except (AnnotationError, AnnotationPermissionError) as exc:
        session.rollback(); fail(exc)


@router.post("/annotations/{annotation_id}/submit", response_model=AnnotationResponse)
def submit(annotation_id: str, body: AnnotationTransitionRequest, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    try:
        return serialize(session, submit_annotation(session, annotation_id, body.expected_version, user))
    except (AnnotationError, AnnotationPermissionError) as exc:
        session.rollback(); fail(exc)


@router.post("/annotations/{annotation_id}/review", response_model=AnnotationResponse)
def review(annotation_id: str, body: AnnotationReviewRequest, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    try:
        return serialize(session, review_annotation(session, annotation_id, body.expected_version, body.decision, body.reason, user))
    except (AnnotationError, AnnotationPermissionError) as exc:
        session.rollback(); fail(exc)


@router.post("/annotations/{annotation_id}/approve", response_model=AnnotationResponse)
def approve(annotation_id: str, body: AnnotationTransitionRequest, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    try:
        return serialize(session, review_annotation(session, annotation_id, body.expected_version, "APPROVED", None, user))
    except (AnnotationError, AnnotationPermissionError) as exc:
        session.rollback(); fail(exc)


@router.post("/annotations/{annotation_id}/reject", response_model=AnnotationResponse)
def reject(annotation_id: str, body: AnnotationRejectRequest, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    try:
        return serialize(session, review_annotation(session, annotation_id, body.expected_version, "REJECTED", body.reason, user))
    except (AnnotationError, AnnotationPermissionError) as exc:
        session.rollback(); fail(exc)


@router.get("/annotations/{annotation_id}/revisions/{revision_id}/regions/{region_id}/crop", response_class=FileResponse)
def crop(annotation_id: str, revision_id: str, region_id: str, request: Request, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    annotation = load_annotation(session, annotation_id)
    if not can_read(session, annotation, user):
        raise HTTPException(404, detail={"code": "ANNOTATION_NOT_FOUND", "message": "Annotation not found"})
    region = session.scalar(select(AnnotationRegion).where(AnnotationRegion.id == region_id, AnnotationRegion.revision_id == revision_id, AnnotationRevision.annotation_id == annotation_id).join(AnnotationRevision))
    if region is None or not region.crop_storage_key:
        raise HTTPException(404, detail={"code": "CROP_NOT_FOUND", "message": "Crop not found"})
    return FileResponse(request.app.state.storage.path_for(region.crop_storage_key), media_type="image/png")
