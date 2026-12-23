import hashlib
import io
import json
import shutil
import sys
import time
import zipfile
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select

from sera_ocr.domain.enums import TrainingJobState
from sera_ocr.ocr.artifacts import REQUIRED_FILES
from sera_ocr.persistence.base import utcnow
from sera_ocr.persistence.database import create_session_factory
from sera_ocr.persistence.models import DatasetVersion, TrainingCandidate, TrainingCheckpoint, TrainingJob, TrainingJobEvent
from sera_ocr.storage.local import LocalStorage
from sera_ocr.training.executor import SubprocessRunner, parse_metrics, safe_extract
from sera_ocr.training.services import add_event, claim_job, environment_snapshot, preflight, sha256_file, transition


def _artifact_path(root, value):
    path=Path(value);return path if path.is_absolute() else root/path


def _command(settings, job, asset, data_dir, output_dir, checkpoint):
    config=job.configuration
    folder="rec" if job.training_type=="RECOGNITION" else "det";train_labels=data_dir/folder/"train"/"labels.txt";validation_labels=data_dir/folder/"validation"/"labels.txt"
    return [sys.executable,str(settings.training_runtime_root/"tools/train.py"),"-c",str(_artifact_path(settings.training_runtime_root,asset["config"])),"-o",f"Global.pretrained_model={checkpoint}",f"Global.save_model_dir={output_dir}",f"Global.epoch_num={config['epochs']}",f"Global.eval_batch_step={config['evaluation_interval']}",f"Global.save_epoch_step={config['checkpoint_interval']}",f"Global.use_gpu={'true' if config['device']=='gpu' else 'false'}",f"Global.device_id={config['gpu_device']}",f"Optimizer.name={config['optimizer']}",f"Optimizer.lr.learning_rate={config['learning_rate']}",f"Optimizer.lr.warmup_epoch={config['warmup_epochs']}",f"Train.loader.batch_size_per_card={config['batch_size']}",f"Train.loader.num_workers={config['data_loader_workers']}",f"Train.dataset.data_dir={data_dir}",f"Train.dataset.label_file_list=[{train_labels}]",f"Eval.dataset.data_dir={data_dir}",f"Eval.dataset.label_file_list=[{validation_labels}]",f"Global.seed={config['random_seed']}"]


def _zip_inference(directory):
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,"w",zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(directory.rglob("*")):
            if path.is_file():
                info=zipfile.ZipInfo(path.relative_to(directory).as_posix(),(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;archive.writestr(info,path.read_bytes())
    return stream.getvalue()


def _execute_job(sessions, settings, storage, job_id, runner=None):
    runner=runner or SubprocessRunner();work=(settings.storage_root/"training"/job_id/"work").resolve();output=work/"output";inference=work/"inference"
    with sessions() as session:
        job=session.get(TrainingJob,job_id)
        errors,asset=preflight(session,settings,storage,job)
        if errors:
            transition(session,job,TrainingJobState.FAILED,"PREFLIGHT_FAILED","; ".join(errors));job.error_code="PREFLIGHT_FAILED";job.error_message="; ".join(errors)[:500];session.commit();return
        job.environment=environment_snapshot(job,asset);transition(session,job,TrainingJobState.RUNNING,"PREFLIGHT_PASSED","Training preflight passed");session.commit()
        version=session.get(DatasetVersion,job.dataset_version_id)
    if work.exists():shutil.rmtree(work)
    safe_extract(storage.path_for(version.export_storage_key),work/"dataset");output.mkdir(parents=True);inference.mkdir(parents=True)
    checkpoint=_artifact_path(settings.training_runtime_root,asset["checkpoint"])
    with sessions() as session:
        job=session.get(TrainingJob,job_id)
        if job.resume_checkpoint_id:
            stored=session.get(TrainingCheckpoint,job.resume_checkpoint_id);resume=work/"resume.pdparams";resume.write_bytes(storage.read_bytes(stored.weights_storage_key));checkpoint=resume
    log_count=0
    def cancelled():
        with sessions() as s:return s.get(TrainingJob,job_id).state==TrainingJobState.CANCEL_REQUESTED
    def heartbeat():
        with sessions() as s:
            j=s.get(TrainingJob,job_id);j.heartbeat_at=utcnow();j.lease_expires_at=utcnow()+timedelta(seconds=settings.training_lease_seconds);s.commit()
    def on_line(line):
        nonlocal log_count
        with sessions() as s:
            j=s.get(TrainingJob,job_id);metrics=parse_metrics(line)
            if "epoch" in metrics:j.current_epoch=metrics["epoch"];j.progress=min(1.0,j.current_epoch/j.configuration["epochs"])
            if "loss" in metrics:j.training_loss=metrics["loss"]
            if "accuracy" in metrics:j.validation_accuracy=metrics["accuracy"]
            if log_count<settings.training_log_limit:add_event(s,j,"LOG",line);log_count+=1
            s.commit()
    code=runner.run(_command(settings,job,asset,work/"dataset",output,checkpoint),settings.training_runtime_root,on_line,cancelled,heartbeat)
    with sessions() as session:
        job=session.get(TrainingJob,job_id)
        if job.state==TrainingJobState.CANCEL_REQUESTED:transition(session,job,TrainingJobState.CANCELLED,"CANCELLED","Training process stopped safely");session.commit();return
        if code:transition(session,job,TrainingJobState.FAILED,"TRAINING_FAILED",f"Training exited with code {code}");job.error_code="TRAINING_FAILED";job.error_message=f"Training exited with code {code}";session.commit();return
        for index,path in enumerate(sorted(output.glob("*.pdparams")),1):
            key=f"training/{job.id}/checkpoints/{path.name}";stored_key,digest=storage.write_bytes(key,path.read_bytes());optimizer=path.with_suffix(".pdopt");optimizer_key=optimizer_hash=None
            if optimizer.is_file():optimizer_key,optimizer_hash=storage.write_bytes(f"training/{job.id}/checkpoints/{optimizer.name}",optimizer.read_bytes())
            session.add(TrainingCheckpoint(job_id=job.id,epoch=index,weights_storage_key=stored_key,weights_sha256=digest,optimizer_storage_key=optimizer_key,optimizer_sha256=optimizer_hash,compatibility={"training_type":job.training_type,"base_asset":job.base_asset,"dataset_version_id":job.dataset_version_id},created_at=utcnow()))
        session.commit()
    best=next(iter(sorted(output.glob("*.pdparams"))),None)
    if not best:
        with sessions() as session:
            job=session.get(TrainingJob,job_id);transition(session,job,TrainingJobState.FAILED,"CHECKPOINT_MISSING","Training produced no checkpoint");job.error_code="CHECKPOINT_MISSING";session.commit();return
    export=[sys.executable,str(settings.training_runtime_root/"tools/export_model.py"),"-c",str(_artifact_path(settings.training_runtime_root,asset["config"])),"-o",f"Global.pretrained_model={best}",f"Global.save_inference_dir={inference}"]
    code=runner.run(export,settings.training_runtime_root,on_line,cancelled,heartbeat)
    missing=[name for name in REQUIRED_FILES if not (inference/name).is_file()]
    with sessions() as session:
        job=session.get(TrainingJob,job_id)
        if code or missing:
            transition(session,job,TrainingJobState.FAILED,"EXPORT_FAILED",f"Inference export invalid: {missing or code}");job.error_code="EXPORT_FAILED";session.commit();return
        package=_zip_inference(inference);artifact_key,artifact_hash=storage.write_bytes(f"training/{job.id}/candidate/inference.zip",package)
        metadata={"job_id":job.id,"dataset_version_id":job.dataset_version_id,"training_type":job.training_type,"base_asset":job.base_asset,"configuration":job.configuration,"environment":job.environment,"artifact_sha256":artifact_hash}
        metadata_bytes=json.dumps(metadata,sort_keys=True,separators=(",",":")).encode();meta_key,meta_hash=storage.write_bytes(f"training/{job.id}/candidate/metadata.json",metadata_bytes)
        session.add(TrainingCandidate(job_id=job.id,training_type=job.training_type,status="UNEVALUATED",artifact_storage_key=artifact_key,artifact_sha256=artifact_hash,metadata_storage_key=meta_key,metadata_sha256=meta_hash,created_at=utcnow()))
        job.progress=1.0;transition(session,job,TrainingJobState.COMPLETED,"COMPLETED","Training and inference export completed");session.commit()


def execute_job(sessions, settings, storage, job_id, runner=None):
    try:
        return _execute_job(sessions, settings, storage, job_id, runner)
    except Exception as exc:
        with sessions() as session:
            job=session.get(TrainingJob,job_id)
            if job and job.state in {TrainingJobState.VALIDATING,TrainingJobState.RUNNING,TrainingJobState.CANCEL_REQUESTED}:
                target=TrainingJobState.CANCELLED if job.state==TrainingJobState.CANCEL_REQUESTED else TrainingJobState.FAILED
                transition(session,job,target,"WORKER_ERROR","Training worker failed safely")
                job.error_code="WORKER_ERROR";job.error_message=f"{type(exc).__name__}: {str(exc)[:400]}";session.commit()
        return None


def run(settings,once=False,runner=None,worker_id=None,stop_event=None):
    settings.validate_runtime();sessions=create_session_factory(settings);storage=LocalStorage(settings.storage_root,fsync=settings.storage_fsync);worker_id=worker_id or f"training-{__import__('socket').gethostname()}-{__import__('os').getpid()}"
    while True:
        if stop_event is not None and stop_event.is_set():return
        with sessions() as session:job=claim_job(session,settings,worker_id)
        if job:execute_job(sessions,settings,storage,job.id,runner)
        elif once:return
        elif stop_event is not None:stop_event.wait(settings.worker_poll_seconds)
        else:time.sleep(settings.worker_poll_seconds)
        if once:return
