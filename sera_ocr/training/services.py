import hashlib
import json
import os
import platform
import re
import shutil
import sys
import uuid
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from sera_ocr.annotation.services import role_names
from sera_ocr.domain.enums import DatasetType, DatasetVersionState, Role, TrainingJobState, TrainingType
from sera_ocr.persistence.base import utcnow
from sera_ocr.persistence.models import DatasetVersion, TrainingCheckpoint, TrainingJob, TrainingJobEvent, User

TERMINAL = {TrainingJobState.CANCELLED, TrainingJobState.COMPLETED, TrainingJobState.FAILED, TrainingJobState.INTERRUPTED}
TRANSITIONS = {
    TrainingJobState.QUEUED: {TrainingJobState.VALIDATING, TrainingJobState.CANCELLED},
    TrainingJobState.VALIDATING: {TrainingJobState.RUNNING, TrainingJobState.FAILED, TrainingJobState.CANCEL_REQUESTED, TrainingJobState.INTERRUPTED},
    TrainingJobState.RUNNING: {TrainingJobState.CANCEL_REQUESTED, TrainingJobState.COMPLETED, TrainingJobState.FAILED, TrainingJobState.INTERRUPTED},
    TrainingJobState.CANCEL_REQUESTED: {TrainingJobState.CANCELLED, TrainingJobState.FAILED},
    TrainingJobState.CANCELLED: {TrainingJobState.QUEUED}, TrainingJobState.FAILED: {TrainingJobState.QUEUED}, TrainingJobState.INTERRUPTED: {TrainingJobState.QUEUED},
}


class TrainingError(ValueError): pass
class TrainingPermissionError(PermissionError): pass
class TrainingConflict(TrainingError): pass


def require_engineer(user):
    if not ({Role.AI_ENGINEER.value, Role.ADMINISTRATOR.value} & role_names(user)): raise TrainingPermissionError("AI_ENGINEER or ADMINISTRATOR role required")


def add_event(session, job, event_type, message=None, data=None):
    safe = re.sub(r"(?i)(password|token|secret|api[_-]?key)=\S+", r"\1=[REDACTED]", message or "")[:1000] or None
    session.add(TrainingJobEvent(job_id=job.id, event_type=event_type, state=job.state, message=safe, data=data or {}, created_at=utcnow()))


def transition(session, job, target, event_type, message=None, data=None):
    target = TrainingJobState(target)
    if target not in TRANSITIONS.get(TrainingJobState(job.state), set()): raise TrainingConflict(f"invalid training transition {job.state} -> {target}")
    job.state = target.value
    if target == TrainingJobState.RUNNING and not job.started_at: job.started_at = utcnow()
    if target in TERMINAL: job.completed_at = utcnow(); job.lease_expires_at = None
    add_event(session, job, event_type, message, data)


def validate_configuration(config):
    rules = (("epochs",1,10000),("batch_size",1,4096),("learning_rate",1e-9,1.0),("warmup_epochs",0,1000),("evaluation_interval",1,10000),("checkpoint_interval",1,10000),("data_loader_workers",0,128),("random_seed",0,2**31-1))
    for key, low, high in rules:
        value = config.get(key)
        if not isinstance(value, (int,float)) or isinstance(value,bool) or not low <= value <= high: raise TrainingError(f"invalid {key}")
    if config.get("optimizer") not in {"Adam","AdamW","Momentum"}: raise TrainingError("unsupported optimizer")
    if config.get("device") not in {"cpu","gpu"}: raise TrainingError("device must be cpu or gpu")
    gpu = config.get("gpu_device", 0)
    if not isinstance(gpu,int) or gpu < 0 or gpu > 63: raise TrainingError("invalid GPU device")
    patience = config.get("early_stopping_patience")
    if patience is not None and (not isinstance(patience,int) or not 1 <= patience <= 1000): raise TrainingError("invalid early stopping patience")


def create_jobs(session: Session, settings, user: User, dataset_version_id: str, requested_type: str, base_assets: dict, config: dict, idempotency_key: str):
    require_engineer(user); validate_configuration(config)
    if not idempotency_key or len(idempotency_key) > 80: raise TrainingError("a bounded idempotency key is required")
    existing = list(session.scalars(select(TrainingJob).where(TrainingJob.idempotency_key.like(f"{idempotency_key}:%")).order_by(TrainingJob.training_type)))
    if existing: return existing
    version = session.get(DatasetVersion, dataset_version_id)
    if not version or version.state != DatasetVersionState.PUBLISHED or not version.export_storage_key: raise TrainingError("training requires a published dataset version")
    if requested_type == "COMBINED":
        if version.dataset.dataset_type != DatasetType.COMBINED: raise TrainingError("combined training requires a combined dataset")
        types = [TrainingType.DETECTION, TrainingType.RECOGNITION]
    else:
        try: types = [TrainingType(requested_type)]
        except ValueError as exc: raise TrainingError("invalid training type") from exc
        if version.dataset.dataset_type not in {types[0].value, DatasetType.COMBINED}: raise TrainingError("dataset type is incompatible with training type")
    catalog = settings.training_asset_catalog(); group = str(uuid.uuid4()) if len(types) > 1 else None; jobs=[]
    for kind in types:
        asset = base_assets.get(kind.value)
        entry = catalog.get(asset)
        if not asset or not isinstance(entry,dict) or entry.get("training_type") != kind.value: raise TrainingError(f"approved {kind.value} base asset is unavailable")
        job=TrainingJob(group_id=group,dataset_version_id=version.id,training_type=kind.value,base_asset=asset,state=TrainingJobState.QUEUED,configuration=config,environment=None,idempotency_key=f"{idempotency_key}:{kind.value}",requested_by_id=user.id)
        session.add(job);session.flush();add_event(session,job,"QUEUED","Training job accepted",{"dataset_manifest_sha256":version.manifest_sha256});jobs.append(job)
    session.commit(); return jobs


def cancel(session, user, job):
    require_engineer(user)
    if job.state == TrainingJobState.QUEUED: transition(session,job,TrainingJobState.CANCELLED,"CANCELLED","Cancelled before execution")
    elif job.state in {TrainingJobState.VALIDATING,TrainingJobState.RUNNING}: transition(session,job,TrainingJobState.CANCEL_REQUESTED,"CANCEL_REQUESTED","Cancellation requested")
    elif job.state != TrainingJobState.CANCEL_REQUESTED: raise TrainingConflict("job cannot be cancelled in its current state")
    session.commit();session.refresh(job);return job


def resume(session,user,job,checkpoint_id=None):
    require_engineer(user)
    if job.state not in {x.value for x in (TrainingJobState.CANCELLED,TrainingJobState.FAILED,TrainingJobState.INTERRUPTED)}: raise TrainingConflict("only cancelled, failed, or interrupted jobs may resume")
    checkpoint = session.get(TrainingCheckpoint,checkpoint_id) if checkpoint_id else session.scalar(select(TrainingCheckpoint).where(TrainingCheckpoint.job_id==job.id).order_by(TrainingCheckpoint.epoch.desc()))
    if not checkpoint or checkpoint.job_id != job.id: raise TrainingError("a compatible checkpoint is required")
    expected={"training_type":job.training_type,"base_asset":job.base_asset,"dataset_version_id":job.dataset_version_id}
    if any(checkpoint.compatibility.get(k)!=v for k,v in expected.items()): raise TrainingError("checkpoint is incompatible with this job")
    transition(session,job,TrainingJobState.QUEUED,"RESUMED","Job queued from compatible checkpoint",{"checkpoint_id":checkpoint.id});job.resume_checkpoint_id=checkpoint.id;job.worker_id=None;job.error_code=None;job.error_message=None;job.completed_at=None;session.commit();session.refresh(job);return job


def recover_expired(session):
    now=utcnow(); jobs=list(session.scalars(select(TrainingJob).where(TrainingJob.state.in_([TrainingJobState.VALIDATING,TrainingJobState.RUNNING,TrainingJobState.CANCEL_REQUESTED]),TrainingJob.lease_expires_at < now)))
    for job in jobs:
        if job.state == TrainingJobState.CANCEL_REQUESTED: transition(session,job,TrainingJobState.CANCELLED,"LEASE_RECOVERY","Expired cancelling worker recovered")
        else: transition(session,job,TrainingJobState.INTERRUPTED,"LEASE_EXPIRED","Worker lease expired")
    session.commit(); return len(jobs)


def claim_job(session, settings, worker_id):
    recover_expired(session)
    active=session.scalar(select(func.count()).select_from(TrainingJob).where(TrainingJob.state.in_([TrainingJobState.VALIDATING,TrainingJobState.RUNNING,TrainingJobState.CANCEL_REQUESTED]),TrainingJob.lease_expires_at >= utcnow())) or 0
    if active >= settings.training_max_concurrency:return None
    candidate=session.scalar(select(TrainingJob).where(TrainingJob.state==TrainingJobState.QUEUED).order_by(TrainingJob.created_at).limit(1))
    if not candidate:return None
    expiry=utcnow()+timedelta(seconds=settings.training_lease_seconds)
    changed=session.execute(update(TrainingJob).where(TrainingJob.id==candidate.id,TrainingJob.state==TrainingJobState.QUEUED).values(state=TrainingJobState.VALIDATING,worker_id=worker_id,heartbeat_at=utcnow(),lease_expires_at=expiry)).rowcount
    if not changed:session.rollback();return None
    session.commit();job=session.get(TrainingJob,candidate.id);add_event(session,job,"CLAIMED",f"Claimed by {worker_id}");session.commit();return job


def sha256_file(path):
    digest=hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda:stream.read(1024*1024),b""):digest.update(block)
    return digest.hexdigest()


def preflight(session, settings, storage, job):
    errors=[]; version=session.get(DatasetVersion,job.dataset_version_id); catalog=settings.training_asset_catalog(); asset=catalog.get(job.base_asset,{})
    if not version or version.state!=DatasetVersionState.PUBLISHED:errors.append("dataset version is not published")
    elif sha256_file(storage.path_for(version.export_storage_key))!=version.export_sha256:errors.append("dataset export hash mismatch")
    root=settings.training_runtime_root
    for script in (root/"tools/train.py",root/"tools/export_model.py"):
        if not script.is_file():errors.append(f"training runtime file missing: {script.name}")
    for field in ("config","checkpoint","dictionary"):
        path=Path(asset.get(field,""))
        if not path.is_absolute():path=root/path
        expected=asset.get(f"{field}_sha256")
        if not path.is_file():errors.append(f"approved {field} is missing")
        elif not expected or sha256_file(path)!=expected:errors.append(f"approved {field} hash mismatch")
    device=job.configuration["device"]
    if device not in settings.enabled_training_devices:errors.append("requested training device is disabled")
    if device=="gpu":
        try:
            import paddle
            if not paddle.is_compiled_with_cuda():errors.append("PaddlePaddle CUDA runtime unavailable")
            else:
                try:
                    free_memory,total_memory=paddle.device.cuda.mem_get_info(job.configuration.get("gpu_device",0))
                    if free_memory <= 0 or total_memory <= 0:errors.append("GPU memory availability could not be verified")
                except Exception:errors.append("GPU memory availability could not be verified")
        except ImportError:errors.append("PaddlePaddle runtime unavailable")
    if shutil.disk_usage(settings.storage_root).free < settings.training_min_free_bytes:errors.append("insufficient training disk space")
    try:
        probe=settings.storage_root/"training"/f".{job.id}.probe";probe.parent.mkdir(parents=True,exist_ok=True);probe.write_bytes(b"ok");probe.unlink()
    except OSError:errors.append("training output directory is not writable")
    return errors,asset


def environment_snapshot(job,asset):
    return {"python":sys.version.split()[0],"platform":platform.platform(),"machine":platform.machine(),"training_type":job.training_type,"base_asset":job.base_asset,"architecture":asset.get("architecture"),"process_id":os.getpid()}
