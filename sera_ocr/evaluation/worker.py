import hashlib
import json
import shutil
import time
from pathlib import Path
from sqlalchemy import select,update

from sera_ocr.domain.enums import EvaluationState,RegistryVersionState
from sera_ocr.evaluation.metrics import detection_metrics,operational_metrics,recognition_metrics
from sera_ocr.evaluation.services import gate_decision,hardware_identity
from sera_ocr.ocr.paddle_adapter import PaddleOcrAdapter
from sera_ocr.persistence.base import utcnow
from sera_ocr.persistence.database import create_session_factory
from sera_ocr.persistence.models import DatasetSample,EvaluationDecision,EvaluationJob,EvaluationResult,ModelPipeline,RegistryVersion,TrainingCandidate
from sera_ocr.storage.local import LocalStorage
from sera_ocr.training.executor import safe_extract


class PaddleEvaluationRunner:
    def evaluate(self,role,version,baseline,samples,storage,work,preprocessing):
        detector=Path(baseline.detector_path);recognizer=Path(baseline.recognizer_path)
        if role=="CANDIDATE":
            candidate=work/"candidate";safe_extract(storage.path_for(version.artifact_storage_key),candidate)
            if version_model_type(version)=="DETECTION":detector=candidate
            else:recognizer=candidate
        adapter=PaddleOcrAdapter(detector,recognizer,device="cpu");predictions=[];latencies=[]
        for sample in samples:
            result=adapter.predict(storage.path_for(sample.image_storage_key),preprocessing);latencies.append(result.inference_ms)
            predictions.append(result.regions[0].text if sample.sample_kind=="RECOGNITION" and result.regions else "" if sample.sample_kind=="RECOGNITION" else [r.polygon for r in result.regions])
        size=sum(p.stat().st_size for p in (detector if version_model_type(version)=="DETECTION" else recognizer).rglob("*") if p.is_file())
        return {"predictions":predictions,"latencies_ms":latencies,"model_size_bytes":size,"resources":{"cpu_utilization_percent":None,"peak_memory_bytes":None,"gpu_utilization_percent":None},"smoke":True}


def version_model_type(version):
    return version._evaluation_model_type


def claim(session):
    item=session.scalar(select(EvaluationJob).where(EvaluationJob.state==EvaluationState.QUEUED).order_by(EvaluationJob.created_at).limit(1))
    if not item:return None
    changed=session.execute(update(EvaluationJob).where(EvaluationJob.id==item.id,EvaluationJob.state==EvaluationState.QUEUED).values(state=EvaluationState.RUNNING,started_at=utcnow())).rowcount
    session.commit();return session.get(EvaluationJob,item.id) if changed else None


def execute(sessions,storage,job_id,runner=None):
    runner=runner or PaddleEvaluationRunner();work=(storage.root/"evaluations"/job_id).resolve()
    try:
        if work.exists():shutil.rmtree(work)
        work.mkdir(parents=True)
        with sessions() as session:
            job=session.get(EvaluationJob,job_id);version=session.get(RegistryVersion,job.registry_version_id);baseline=session.get(ModelPipeline,job.baseline_pipeline_id);candidate=session.get(TrainingCandidate,version.candidate_id);version._evaluation_model_type=candidate.training_type
            if hashlib.sha256(storage.read_bytes(version.artifact_storage_key)).hexdigest()!=version.artifact_sha256:raise ValueError("registry artifact hash mismatch")
            samples=list(session.scalars(select(DatasetSample).where(DatasetSample.version_id==job.dataset_version_id,DatasetSample.sample_kind==candidate.training_type,DatasetSample.split=="TEST").order_by(DatasetSample.id)))
            job.hardware_identity=hardware_identity();session.commit()
        outputs={role:runner.evaluate(role,version,baseline,samples,storage,work,job.methodology["preprocessing"]) for role in ("BASELINE","CANDIDATE")}
        metrics={}
        for role,output in outputs.items():
            if candidate.training_type=="RECOGNITION":task=recognition_metrics([(sample.label_text,prediction) for sample,prediction in zip(samples,output["predictions"],strict=True)])
            else:task=detection_metrics([([item["points"] for item in json.loads(sample.label_text)],prediction) for sample,prediction in zip(samples,output["predictions"],strict=True)])
            task.update(operational_metrics(output["latencies_ms"],output["model_size_bytes"],output["resources"]));metrics[role]=task
        passed,evidence=gate_decision(job.gate_policy,metrics["BASELINE"],metrics["CANDIDATE"],outputs["CANDIDATE"].get("smoke"))
        with sessions() as session:
            job=session.get(EvaluationJob,job_id);version=session.get(RegistryVersion,job.registry_version_id)
            for role in ("BASELINE","CANDIDATE"):
                payload={"job_id":job.id,"role":role,"dataset_version_id":job.dataset_version_id,"methodology":job.methodology,"hardware":job.hardware_identity,"metrics":metrics[role]};data=json.dumps(payload,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode();key,digest=storage.write_bytes(f"evaluations/{job.id}/{role.lower()}.json",data);session.add(EvaluationResult(job_id=job.id,model_role=role,metrics=metrics[role],evidence_storage_key=key,evidence_sha256=digest,created_at=utcnow()))
            session.add(EvaluationDecision(job_id=job.id,passed=passed,evidence={"gates":evidence,"policy":job.gate_policy},created_at=utcnow()));job.state=EvaluationState.COMPLETED;job.completed_at=utcnow();version.state=RegistryVersionState.EVALUATED;version.evaluation_metrics={"baseline":metrics["BASELINE"],"candidate":metrics["CANDIDATE"]};version.gate_status="PASSED" if passed else "FAILED";session.commit()
    except Exception as exc:
        with sessions() as session:
            job=session.get(EvaluationJob,job_id)
            if job:job.state=EvaluationState.FAILED;job.completed_at=utcnow();job.error_code="EVALUATION_FAILED";job.error_message=f"{type(exc).__name__}: {str(exc)[:400]}";version=session.get(RegistryVersion,job.registry_version_id);version.state=RegistryVersionState.REGISTERED;session.commit()


def run(settings,once=False,runner=None,stop_event=None):
    settings.validate_runtime();sessions=create_session_factory(settings);storage=LocalStorage(settings.storage_root,fsync=settings.storage_fsync)
    while True:
        if stop_event is not None and stop_event.is_set():return
        with sessions() as session:job=claim(session)
        if job:execute(sessions,storage,job.id,runner)
        elif once:return
        elif stop_event is not None:stop_event.wait(settings.worker_poll_seconds)
        else:time.sleep(settings.worker_poll_seconds)
        if once:return
