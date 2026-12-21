from pathlib import Path
from fastapi import APIRouter,Depends,HTTPException,Request,status
from sqlalchemy import func,select
from sqlalchemy.orm import Session

from sera_ocr.api.deployment_schemas import DeployRequest,EventOut,RevisionOut,RevisionRequest,ReviewPolicyRequest,TargetOcrRequest,TargetOut,TargetRequest
from sera_ocr.api.routes import get_current_user,get_session
from sera_ocr.application.services import create_existing_document_job
from sera_ocr.deployment.services import DeploymentConflict,DeploymentError,DeploymentPermissionError,create_target,deploy,prepare_revision,require_engineer,select_review_candidates
from sera_ocr.domain.enums import DeploymentAction
from sera_ocr.persistence.models import DeploymentEvent,DeploymentTarget,Document,DocumentPage,EvaluationJob,ModelPipeline,OcrJob,PipelineRevision,ReviewCandidate,TrainingJob,User
from sera_ocr.ocr.paddle_adapter import validate_preprocessing

router=APIRouter(prefix="/api/v1")
def fail(exc):
    code=status.HTTP_403_FORBIDDEN if isinstance(exc,DeploymentPermissionError) else status.HTTP_409_CONFLICT if isinstance(exc,DeploymentConflict) else status.HTTP_422_UNPROCESSABLE_CONTENT
    raise HTTPException(code,detail={"code":"DEPLOYMENT_ERROR","message":str(exc)}) from exc

@router.post("/pipeline-revisions",response_model=RevisionOut,status_code=201)
def revision(body:RevisionRequest,request:Request,session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:return prepare_revision(session,request.app.state.storage,user,**body.model_dump())
    except (DeploymentError,DeploymentPermissionError) as exc:session.rollback();fail(exc)

@router.get("/pipeline-revisions",response_model=list[RevisionOut])
def revisions(session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:require_engineer(user)
    except DeploymentPermissionError as exc:fail(exc)
    return list(session.scalars(select(PipelineRevision).order_by(PipelineRevision.created_at.desc())))

@router.post("/deployment-targets",response_model=TargetOut,status_code=201)
def target(body:TargetRequest,session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:return create_target(session,user,body.name)
    except (DeploymentError,DeploymentPermissionError) as exc:session.rollback();fail(exc)

@router.get("/deployment-targets",response_model=list[TargetOut])
def targets(session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:require_engineer(user)
    except DeploymentPermissionError as exc:fail(exc)
    return list(session.scalars(select(DeploymentTarget).order_by(DeploymentTarget.name)))

def _run(body,target_id,action,request,session,user):
    page=session.get(DocumentPage,body.smoke_page_id)
    if not page:raise HTTPException(404,detail="Smoke page not found")
    try:return deploy(session,user,target_id=target_id,revision_id=body.revision_id,reason=body.reason,expected_generation=body.expected_generation,smoke_image=request.app.state.storage.path_for(page.storage_key),action=action)
    except (DeploymentError,DeploymentPermissionError) as exc:session.rollback();fail(exc)

@router.post("/deployment-targets/{target_id}/activate",response_model=EventOut)
def activate(target_id:str,body:DeployRequest,request:Request,session:Session=Depends(get_session),user:User=Depends(get_current_user)):return _run(body,target_id,DeploymentAction.ACTIVATE,request,session,user)

@router.post("/deployment-targets/{target_id}/rollback",response_model=EventOut)
def rollback(target_id:str,body:DeployRequest,request:Request,session:Session=Depends(get_session),user:User=Depends(get_current_user)):return _run(body,target_id,DeploymentAction.ROLLBACK,request,session,user)

@router.get("/deployment-targets/{target_id}/history",response_model=list[EventOut])
def history(target_id:str,session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:require_engineer(user)
    except DeploymentPermissionError as exc:fail(exc)
    return list(session.scalars(select(DeploymentEvent).where(DeploymentEvent.target_id==target_id).order_by(DeploymentEvent.created_at.desc())))

@router.post("/review-candidates/select")
def sample(body:ReviewPolicyRequest,session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:items=select_review_candidates(session,user,**body.model_dump());return {"selected":len(items),"candidate_ids":[item.id for item in items]}
    except (DeploymentError,DeploymentPermissionError) as exc:session.rollback();fail(exc)

@router.get("/operations/dashboard")
def dashboard(session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:require_engineer(user)
    except DeploymentPermissionError as exc:fail(exc)
    def count(model):return session.scalar(select(func.count()).select_from(model)) or 0
    return {"documents":count(Document),"ocr_jobs":count(OcrJob),"training_jobs":count(TrainingJob),"evaluation_jobs":count(EvaluationJob),"deployment_events":count(DeploymentEvent),"review_candidates":count(ReviewCandidate)}

@router.post("/deployment-targets/{target_id}/documents/{document_id}/ocr-jobs",status_code=202)
def target_ocr(target_id:str,document_id:str,body:TargetOcrRequest,request:Request,session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    target=session.get(DeploymentTarget,target_id);document=session.scalar(select(Document).where(Document.id==document_id,Document.created_by_id==user.id))
    revision=session.get(PipelineRevision,target.active_revision_id) if target and target.active_revision_id else None
    pipeline=session.get(ModelPipeline,revision.model_pipeline_id) if revision and revision.model_pipeline_id else None
    if not target or not revision or not pipeline or not pipeline.is_available:raise HTTPException(409,detail="Deployment target has no available active revision")
    try:
        validate_preprocessing(body.preprocessing)
        if body.device not in request.app.state.settings.devices:raise ValueError("requested device is not enabled")
        if not document:raise HTTPException(404,detail="Document not found")
        return create_existing_document_job(session,document,user,pipeline,body.device,body.preprocessing,revision.id)
    except ValueError as exc:session.rollback();fail(DeploymentError(str(exc)))
