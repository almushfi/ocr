from fastapi import APIRouter,Depends,HTTPException,Request,status
from sqlalchemy import select
from sqlalchemy.orm import Session
from sera_ocr.api.evaluation_schemas import DecisionRequest,EvaluationOut,EvaluationRequest,RegisterRequest,RegistryModelOut,RegistryVersionOut
from sera_ocr.api.routes import get_current_user,get_session
from sera_ocr.evaluation.services import EvaluationConflict,EvaluationError,EvaluationPermissionError,approve,archive,create_evaluation,register_candidate,require_engineer
from sera_ocr.ocr.paddle_adapter import validate_preprocessing
from sera_ocr.persistence.models import EvaluationDecision,EvaluationJob,EvaluationResult,RegistryModel,RegistryVersion,User

router=APIRouter(prefix="/api/v1")
def fail(exc):
    code=status.HTTP_403_FORBIDDEN if isinstance(exc,EvaluationPermissionError) else status.HTTP_409_CONFLICT if isinstance(exc,EvaluationConflict) else status.HTTP_422_UNPROCESSABLE_CONTENT
    raise HTTPException(code,detail={"code":"EVALUATION_ERROR","message":str(exc)}) from exc
def version(session,id):
    item=session.get(RegistryVersion,id)
    if not item:raise HTTPException(404,detail="Registry version not found")
    return item

@router.post('/registry/versions',response_model=RegistryVersionOut,status_code=201)
def register(body:RegisterRequest,request:Request,session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:return register_candidate(session,request.app.state.storage,user,body.candidate_id,body.model_name,body.version)
    except (EvaluationError,EvaluationPermissionError) as exc:session.rollback();fail(exc)
@router.get('/registry/models',response_model=list[RegistryModelOut])
def models(session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:require_engineer(user)
    except EvaluationPermissionError as exc:fail(exc)
    return list(session.scalars(select(RegistryModel).order_by(RegistryModel.name)))
@router.get('/registry/models/{model_id}/versions',response_model=list[RegistryVersionOut])
def versions(model_id:str,session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:require_engineer(user)
    except EvaluationPermissionError as exc:fail(exc)
    return list(session.scalars(select(RegistryVersion).where(RegistryVersion.model_id==model_id).order_by(RegistryVersion.created_at.desc())))
@router.get('/registry/versions/{version_id}',response_model=RegistryVersionOut)
def get_version(version_id:str,session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:require_engineer(user)
    except EvaluationPermissionError as exc:fail(exc)
    return version(session,version_id)
@router.post('/evaluations',response_model=EvaluationOut,status_code=202)
def evaluate(body:EvaluationRequest,session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:validate_preprocessing(body.preprocessing);return create_evaluation(session,user,body.registry_version_id,body.baseline_pipeline_id,body.gate_policy,body.preprocessing)
    except (EvaluationError,EvaluationPermissionError,ValueError) as exc:session.rollback();fail(exc)
@router.get('/evaluations/{job_id}')
def evaluation(job_id:str,session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:require_engineer(user)
    except EvaluationPermissionError as exc:fail(exc)
    job=session.get(EvaluationJob,job_id)
    if not job:raise HTTPException(404,detail="Evaluation not found")
    results=list(session.scalars(select(EvaluationResult).where(EvaluationResult.job_id==job.id)));decision=session.scalar(select(EvaluationDecision).where(EvaluationDecision.job_id==job.id))
    return {'job':EvaluationOut.model_validate(job),'results':[{'role':r.model_role,'metrics':r.metrics,'evidence_sha256':r.evidence_sha256} for r in results],'decision':None if not decision else {'passed':decision.passed,'evidence':decision.evidence}}
@router.get('/evaluations/{job_id}/comparison')
def comparison(job_id:str,session:Session=Depends(get_session),user:User=Depends(get_current_user)):return evaluation(job_id,session,user)
@router.post('/registry/versions/{version_id}/decision',response_model=RegistryVersionOut)
def decide(version_id:str,body:DecisionRequest,session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:return approve(session,user,version(session,version_id),body.approve,body.reason)
    except (EvaluationError,EvaluationPermissionError) as exc:session.rollback();fail(exc)
@router.post('/registry/versions/{version_id}/archive',response_model=RegistryVersionOut)
def archive_version(version_id:str,session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:return archive(session,user,version(session,version_id))
    except (EvaluationError,EvaluationPermissionError) as exc:session.rollback();fail(exc)
