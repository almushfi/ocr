from typing import Annotated
from fastapi import APIRouter,Depends,Header,HTTPException,Query,Request,status
from sqlalchemy import func,select
from sqlalchemy.orm import Session

from sera_ocr.api.routes import get_current_user,get_session
from sera_ocr.api.training_schemas import CandidateOut,CheckpointOut,EventOut,JobOut,TrainingCreate,TrainingResume
from sera_ocr.persistence.models import TrainingCandidate,TrainingCheckpoint,TrainingJob,TrainingJobEvent,User
from sera_ocr.training.services import TrainingConflict,TrainingError,TrainingPermissionError,cancel,create_jobs,require_engineer,resume

router=APIRouter(prefix="/api/v1/training")


def fail(exc):
    code=status.HTTP_403_FORBIDDEN if isinstance(exc,TrainingPermissionError) else status.HTTP_409_CONFLICT if isinstance(exc,TrainingConflict) else status.HTTP_422_UNPROCESSABLE_CONTENT
    raise HTTPException(code,detail={"code":"TRAINING_ERROR","message":str(exc)}) from exc


def load(session,job_id):
    job=session.get(TrainingJob,job_id)
    if not job:raise HTTPException(404,detail={"code":"JOB_NOT_FOUND","message":"Training job not found"})
    return job


@router.post("/jobs",response_model=list[JobOut],status_code=202)
def create(body:TrainingCreate,request:Request,idempotency_key:Annotated[str|None,Header(alias="Idempotency-Key")]=None,session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:return create_jobs(session,request.app.state.settings,user,body.dataset_version_id,body.training_type,body.base_assets,body.configuration.model_dump(),idempotency_key or "")
    except (TrainingError,TrainingPermissionError) as exc:session.rollback();fail(exc)


@router.get("/jobs")
def list_jobs(state:str|None=None,training_type:str|None=None,page:int=Query(1,ge=1),page_size:int=Query(20,ge=1,le=100),session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:require_engineer(user)
    except TrainingPermissionError as exc:fail(exc)
    q=select(TrainingJob)
    if state:q=q.where(TrainingJob.state==state)
    if training_type:q=q.where(TrainingJob.training_type==training_type)
    total=session.scalar(select(func.count()).select_from(q.subquery())) or 0;rows=list(session.scalars(q.order_by(TrainingJob.created_at.desc()).offset((page-1)*page_size).limit(page_size)))
    return {"items":[JobOut.model_validate(x) for x in rows],"page":page,"page_size":page_size,"total":total}


@router.get("/jobs/{job_id}",response_model=JobOut)
def get(job_id:str,session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:require_engineer(user)
    except TrainingPermissionError as exc:fail(exc)
    return load(session,job_id)


@router.post("/jobs/{job_id}/cancel",response_model=JobOut)
def stop(job_id:str,session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:return cancel(session,user,load(session,job_id))
    except (TrainingError,TrainingPermissionError) as exc:session.rollback();fail(exc)


@router.post("/jobs/{job_id}/resume",response_model=JobOut)
def restart(job_id:str,body:TrainingResume,session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:return resume(session,user,load(session,job_id),body.checkpoint_id)
    except (TrainingError,TrainingPermissionError) as exc:session.rollback();fail(exc)


@router.get("/jobs/{job_id}/logs",response_model=list[EventOut])
def logs(job_id:str,after:str|None=None,limit:int=Query(200,ge=1,le=1000),session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:require_engineer(user)
    except TrainingPermissionError as exc:fail(exc)
    load(session,job_id);q=select(TrainingJobEvent).where(TrainingJobEvent.job_id==job_id)
    if after:q=q.where(TrainingJobEvent.id>after)
    return list(session.scalars(q.order_by(TrainingJobEvent.created_at,TrainingJobEvent.id).limit(limit)))


@router.get("/jobs/{job_id}/checkpoints",response_model=list[CheckpointOut])
def checkpoints(job_id:str,session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:require_engineer(user)
    except TrainingPermissionError as exc:fail(exc)
    load(session,job_id);return list(session.scalars(select(TrainingCheckpoint).where(TrainingCheckpoint.job_id==job_id).order_by(TrainingCheckpoint.epoch)))


@router.get("/jobs/{job_id}/candidate",response_model=CandidateOut)
def candidate(job_id:str,session:Session=Depends(get_session),user:User=Depends(get_current_user)):
    try:require_engineer(user)
    except TrainingPermissionError as exc:fail(exc)
    item=session.scalar(select(TrainingCandidate).where(TrainingCandidate.job_id==job_id))
    if not item:raise HTTPException(404,detail={"code":"CANDIDATE_NOT_FOUND","message":"No exported candidate"})
    return item
