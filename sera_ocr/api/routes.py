import json
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from sera_ocr.api.auth import Identity, authenticate
from sera_ocr.api.schemas import (
    DocumentDetail,
    DocumentListResponse,
    DocumentSummary,
    ExistingDocumentJobRequest,
    JobResponse,
    JobResultsResponse,
    PageResultResponse,
    PipelineResponse,
    RegionResponse,
)
from sera_ocr.application.services import create_document_job, create_existing_document_job, get_or_create_user, list_documents_query, sync_user_roles
from sera_ocr.application.uploads import UploadValidationError, validate_upload
from sera_ocr.persistence.models import Document, DocumentPage, ModelPipeline, OcrJob, OcrResult, User
from sera_ocr.ocr.paddle_adapter import validate_preprocessing
from sera_ocr.storage.local import StorageError

router = APIRouter(prefix="/api/v1")


def get_session(request: Request):
    with request.app.state.session_factory() as session:
        yield session


def get_identity(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
    x_sera_user_id: Annotated[str | None, Header()] = None,
) -> Identity:
    return authenticate(request.app.state.settings, authorization, x_sera_user_id)


def get_current_user(request: Request, identity: Identity = Depends(get_identity), session: Session = Depends(get_session)) -> User:
    try:
        user, is_new = get_or_create_user(session, identity.subject)
        roles_changed = sync_user_roles(session, user, request.app.state.settings.roles_for(identity.subject))
        if is_new or roles_changed:
            session.commit()
        return user
    except PermissionError as exc:
        session.rollback()
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail={"code": "USER_INACTIVE", "message": "User is inactive"}) from exc


@router.get("/models", response_model=list[PipelineResponse])
def list_models(session: Session = Depends(get_session), _: Identity = Depends(get_identity)):
    return list(session.scalars(select(ModelPipeline).where(ModelPipeline.is_available.is_(True)).order_by(ModelPipeline.name, ModelPipeline.version)))


@router.post("/ocr/jobs", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_ocr_job(
    request: Request,
    file: Annotated[UploadFile, File()],
    pipeline_id: Annotated[str, Form()],
    device: Annotated[str, Form()] = "cpu",
    preprocessing: Annotated[str, Form()] = "{}",
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    settings = request.app.state.settings
    content = await file.read(settings.max_upload_bytes + 1)
    try:
        upload = validate_upload(file.filename, content, settings)
        options = json.loads(preprocessing)
        if not isinstance(options, dict):
            raise ValueError("preprocessing must be an object")
        validate_preprocessing(options)
        if device not in settings.devices:
            raise ValueError("requested device is not enabled")
    except (UploadValidationError, ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail={"code": "INVALID_UPLOAD", "message": str(exc)}) from exc
    pipeline = session.get(ModelPipeline, pipeline_id)
    if pipeline is None or not pipeline.is_available:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "MODEL_NOT_FOUND", "message": "Model pipeline not found"})
    try:
        return create_document_job(session, request.app.state.storage, upload, user, pipeline, device, options)
    except (ValueError, StorageError) as exc:
        session.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail={"code": "INVALID_REQUEST", "message": str(exc)}) from exc


@router.get("/ocr/jobs/{job_id}", response_model=JobResponse)
def get_job(job_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    job = session.scalar(select(OcrJob).where(OcrJob.id == job_id, OcrJob.requested_by_id == user.id))
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "JOB_NOT_FOUND", "message": "OCR job not found"})
    return job


@router.post("/documents/{document_id}/ocr-jobs", response_model=JobResponse, status_code=status.HTTP_202_ACCEPTED)
def create_job_for_existing_document(
    document_id: str,
    body: ExistingDocumentJobRequest,
    request: Request,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    document = session.scalar(select(Document).where(Document.id == document_id, Document.created_by_id == user.id))
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "DOCUMENT_NOT_FOUND", "message": "Document not found"})
    pipeline = session.get(ModelPipeline, body.pipeline_id)
    if pipeline is None or not pipeline.is_available:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "MODEL_NOT_FOUND", "message": "Model pipeline not found"})
    try:
        validate_preprocessing(body.preprocessing)
        if body.device not in request.app.state.settings.devices:
            raise ValueError("requested device is not enabled")
        return create_existing_document_job(session, document, user, pipeline, body.device, body.preprocessing)
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail={"code": "INVALID_REQUEST", "message": str(exc)}) from exc


def _results(session: Session, job_id: str, user: User) -> tuple[OcrJob, list[PageResultResponse]]:
    job = session.scalar(select(OcrJob).where(OcrJob.id == job_id, OcrJob.requested_by_id == user.id))
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "JOB_NOT_FOUND", "message": "OCR job not found"})
    rows = session.execute(
        select(OcrResult, DocumentPage)
        .join(DocumentPage, DocumentPage.id == OcrResult.page_id)
        .where(OcrResult.job_id == job_id)
        .options(selectinload(OcrResult.regions))
        .order_by(DocumentPage.page_number)
    ).all()
    pages = [
        PageResultResponse(
            id=result.id,
            page_id=page.id,
            page_number=page.page_number,
            width=page.width,
            height=page.height,
            inference_ms=result.inference_ms,
            average_confidence=result.average_confidence,
            regions=[RegionResponse.model_validate(region) for region in sorted(result.regions, key=lambda item: item.sequence)],
        )
        for result, page in rows
    ]
    return job, pages


@router.get("/ocr/jobs/{job_id}/results", response_model=JobResultsResponse)
def get_results(job_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    job, pages = _results(session, job_id, user)
    return JobResultsResponse(job_id=job.id, document_id=job.document_id, pipeline_id=job.pipeline_id, status=job.status, pages=pages)


@router.get("/ocr/jobs/{job_id}/results.txt", response_class=PlainTextResponse)
def download_text(job_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    _, pages = _results(session, job_id, user)
    text = "\n\n".join("\n".join(region.text for region in page.regions) for page in pages)
    return PlainTextResponse(text, headers={"Content-Disposition": f'attachment; filename="ocr-{job_id}.txt"'})


@router.get("/documents", response_model=DocumentListResponse)
def list_documents(
    search: str | None = None,
    document_status: Annotated[str | None, Query(alias="status")] = None,
    sort: str = "-created_at",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    session: Session = Depends(get_session),
    user: User = Depends(get_current_user),
):
    try:
        query = list_documents_query(search, document_status, sort).where(Document.created_by_id == user.id)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail={"code": "INVALID_SORT", "message": str(exc)}) from exc
    total = session.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    items = list(session.scalars(query.offset((page - 1) * page_size).limit(page_size)))
    return DocumentListResponse(items=[DocumentSummary.model_validate(item) for item in items], page=page, page_size=page_size, total=total)


@router.get("/documents/{document_id}", response_model=DocumentDetail)
def get_document(document_id: str, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    document = session.scalar(select(Document).where(Document.id == document_id, Document.created_by_id == user.id).options(selectinload(Document.jobs)))
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "DOCUMENT_NOT_FOUND", "message": "Document not found"})
    data = DocumentSummary.model_validate(document).model_dump()
    return DocumentDetail(**data, jobs=[JobResponse.model_validate(job) for job in sorted(document.jobs, key=lambda item: item.created_at)])


@router.get("/documents/{document_id}/pages/{page_number}/preview", response_class=FileResponse)
def preview_page(document_id: str, page_number: int, request: Request, session: Session = Depends(get_session), user: User = Depends(get_current_user)):
    page = session.scalar(select(DocumentPage).join(Document).where(DocumentPage.document_id == document_id, DocumentPage.page_number == page_number, Document.created_by_id == user.id))
    if page is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail={"code": "PAGE_NOT_FOUND", "message": "Document page not found"})
    path = request.app.state.storage.path_for(page.storage_key)
    media_type = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return FileResponse(path, media_type=media_type, filename=None)
