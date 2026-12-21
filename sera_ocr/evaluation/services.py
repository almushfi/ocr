import hashlib
import json
import platform
import re
from sqlalchemy import func, select

from sera_ocr.annotation.services import role_names
from sera_ocr.domain.enums import EvaluationState, RegistryVersionState, Role
from sera_ocr.persistence.base import utcnow
from sera_ocr.persistence.models import DatasetSample, DatasetVersion, EvaluationJob, ModelPipeline, RegistryModel, RegistryVersion, TrainingCandidate, TrainingJob, User


class EvaluationError(ValueError):pass
class EvaluationPermissionError(PermissionError):pass
class EvaluationConflict(EvaluationError):pass


def require_engineer(user):
    if not ({Role.AI_ENGINEER.value,Role.ADMINISTRATOR.value}&role_names(user)):raise EvaluationPermissionError("AI_ENGINEER or ADMINISTRATOR role required")
def require_admin(user):
    if Role.ADMINISTRATOR.value not in role_names(user):raise EvaluationPermissionError("ADMINISTRATOR role required")


def register_candidate(session,storage,user,candidate_id,name,version):
    require_engineer(user)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}",version):raise EvaluationError("invalid model version")
    candidate=session.get(TrainingCandidate,candidate_id)
    if not candidate or candidate.status!="UNEVALUATED":raise EvaluationError("unevaluated candidate not found")
    if session.scalar(select(RegistryVersion.id).where(RegistryVersion.candidate_id==candidate.id)):raise EvaluationConflict("candidate is already registered")
    job=session.get(TrainingJob,candidate.job_id);source=storage.read_bytes(candidate.artifact_storage_key)
    if hashlib.sha256(source).hexdigest()!=candidate.artifact_sha256:raise EvaluationError("candidate artifact hash mismatch")
    model=session.scalar(select(RegistryModel).where(RegistryModel.name==name))
    architecture=(job.environment or {}).get("architecture","PP-OCRv6")
    if model and (model.model_type!=candidate.training_type or model.architecture!=architecture):raise EvaluationConflict("registry model identity is incompatible")
    if not model:model=RegistryModel(name=name,model_type=candidate.training_type,architecture=architecture,created_by_id=user.id);session.add(model);session.flush()
    if session.scalar(select(RegistryVersion.id).where(RegistryVersion.model_id==model.id,RegistryVersion.version==version)):raise EvaluationConflict("model version already exists")
    try:key,digest=storage.write_bytes(f"registry/{model.id}/{version}/inference.zip",source)
    except ValueError as exc:raise EvaluationConflict("registry artifact path already exists") from exc
    item=RegistryVersion(model_id=model.id,version=version,candidate_id=candidate.id,training_job_id=job.id,dataset_version_id=job.dataset_version_id,base_model_version=job.base_asset,state=RegistryVersionState.REGISTERED,artifact_storage_key=key,artifact_sha256=digest,training_configuration=job.configuration,software_environment=job.environment or {},created_by_id=user.id)
    session.add(item);session.commit();session.refresh(item);return item


ALLOWED_GATES={"cer_max_regression","wer_max_regression","exact_match_min","normalized_edit_distance_min","hmean_max_regression","precision_min","recall_min","p95_latency_max_ratio","peak_memory_max_ratio","require_smoke"}
def validate_gate_policy(policy):
    if not policy or set(policy)-ALLOWED_GATES:raise EvaluationError("a non-empty supported gate policy is required")
    for key,value in policy.items():
        if key=="require_smoke":
            if value is not True:raise EvaluationError("require_smoke must be true")
        elif not isinstance(value,(int,float)) or isinstance(value,bool) or value<0:raise EvaluationError(f"invalid gate value: {key}")
        elif key in {"cer_max_regression","wer_max_regression","exact_match_min","normalized_edit_distance_min","hmean_max_regression","precision_min","recall_min"} and value>1:raise EvaluationError(f"gate must be between 0 and 1: {key}")


def create_evaluation(session,user,registry_version_id,baseline_pipeline_id,policy,preprocessing):
    require_engineer(user);validate_gate_policy(policy)
    version=session.get(RegistryVersion,registry_version_id);baseline=session.get(ModelPipeline,baseline_pipeline_id)
    if not version or version.state!=RegistryVersionState.REGISTERED:raise EvaluationConflict("registry version must be REGISTERED")
    if not baseline or not baseline.is_available:raise EvaluationError("baseline pipeline unavailable")
    dataset=session.get(DatasetVersion,version.dataset_version_id)
    if not dataset or dataset.state!="PUBLISHED":raise EvaluationError("published evaluation dataset unavailable")
    kind=session.get(TrainingCandidate,version.candidate_id).training_type
    count=session.scalar(select(func.count()).select_from(DatasetSample).where(DatasetSample.version_id==dataset.id,DatasetSample.sample_kind==kind,DatasetSample.split=="TEST")) or 0
    if not count:raise EvaluationError("held-out TEST samples unavailable")
    method={"version":"sera-eval-v1","split":"TEST","preprocessing":preprocessing,"aggregation":"micro edit rates; macro sample exact/NED; global detection matching","confidence_is_accuracy":False}
    item=EvaluationJob(registry_version_id=version.id,baseline_pipeline_id=baseline.id,dataset_version_id=dataset.id,state=EvaluationState.QUEUED,methodology=method,gate_policy=policy,requested_by_id=user.id)
    version.state=RegistryVersionState.EVALUATING;session.add(item);session.commit();session.refresh(item);return item


def gate_decision(policy,baseline,candidate,smoke):
    evidence=[]
    def check(name,actual,limit,operator):
        passed=operator(actual,limit);evidence.append({"gate":name,"actual":actual,"limit":limit,"passed":passed});return passed
    passed=True
    for key,limit in policy.items():
        if key=="require_smoke":result=check(key,bool(smoke),True,lambda a,b:a is b)
        elif key=="cer_max_regression":result=check(key,candidate["cer"]-baseline["cer"],limit,lambda a,b:a<=b)
        elif key=="wer_max_regression":result=check(key,candidate["wer"]-baseline["wer"],limit,lambda a,b:a<=b)
        elif key=="exact_match_min":result=check(key,candidate["exact_match_accuracy"],limit,lambda a,b:a>=b)
        elif key=="normalized_edit_distance_min":result=check(key,candidate["normalized_edit_distance"],limit,lambda a,b:a>=b)
        elif key=="hmean_max_regression":result=check(key,baseline["hmean"]-candidate["hmean"],limit,lambda a,b:a<=b)
        elif key in {"precision_min","recall_min"}:result=check(key,candidate[key.removesuffix("_min")],limit,lambda a,b:a>=b)
        elif key=="p95_latency_max_ratio":result=check(key,candidate["p95_latency_ms"]/max(baseline["p95_latency_ms"],1e-12),limit,lambda a,b:a<=b)
        elif key=="peak_memory_max_ratio":
            left=candidate.get("peak_memory_bytes");right=baseline.get("peak_memory_bytes");result=check(key,left/max(right or 0,1),limit,lambda a,b:a<=b) if left is not None and right is not None else False;evidence.append({"gate":key,"passed":False,"reason":"measurement unavailable"}) if not result and (left is None or right is None) else None
        passed=passed and result
    return passed,evidence


def approve(session,user,version,approve_value,reason=None):
    require_admin(user)
    if version.state!=RegistryVersionState.EVALUATED:raise EvaluationConflict("only evaluated versions may be decided")
    if approve_value:
        if version.gate_status!="PASSED":raise EvaluationConflict("evaluation gates did not pass")
        version.state=RegistryVersionState.APPROVED;version.approved_by_id=user.id;version.approved_at=utcnow()
    else:
        if not reason or not reason.strip():raise EvaluationError("rejection reason is required")
        version.state=RegistryVersionState.REJECTED;version.approved_by_id=user.id;version.approved_at=utcnow();version.rejection_reason=reason.strip()
    session.commit();session.refresh(version);return version


def archive(session,user,version):
    require_admin(user)
    if version.state not in {RegistryVersionState.APPROVED,RegistryVersionState.REJECTED}:raise EvaluationConflict("only decided versions may be archived")
    version.state=RegistryVersionState.ARCHIVED;session.commit();session.refresh(version);return version


def hardware_identity():return {"platform":platform.platform(),"machine":platform.machine(),"processor":platform.processor()}
