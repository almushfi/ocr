import hashlib
import random
import shutil
import tempfile
from pathlib import Path

from sqlalchemy import func, select, update

from sera_ocr.annotation.services import role_names
from sera_ocr.domain.enums import DeploymentAction, DeploymentStatus, PipelineRevisionState, RegistryVersionState, ReviewCandidateStatus, Role
from sera_ocr.ocr.artifacts import validate_model_directory
from sera_ocr.ocr.paddle_adapter import PaddleOcrAdapter
from sera_ocr.persistence.base import utcnow
from sera_ocr.persistence.models import Annotation, AnnotationRevision, DeploymentEvent, DeploymentTarget, ModelPipeline, OcrResult, OcrTextRegion, PipelineRevision, RegistryModel, RegistryVersion, ReviewCandidate, User
from sera_ocr.training.executor import safe_extract


class DeploymentError(ValueError): pass
class DeploymentConflict(DeploymentError): pass
class DeploymentPermissionError(PermissionError): pass


def require_engineer(user: User):
    if not ({Role.AI_ENGINEER.value, Role.ADMINISTRATOR.value} & role_names(user)):
        raise DeploymentPermissionError("AI_ENGINEER or ADMINISTRATOR role required")


def require_admin(user: User):
    if Role.ADMINISTRATOR.value not in role_names(user):
        raise DeploymentPermissionError("ADMINISTRATOR role required")


def _approved_component(session, version_id: str, expected_type: str) -> RegistryVersion:
    version = session.get(RegistryVersion, version_id)
    model = session.get(RegistryModel, version.model_id) if version else None
    if not version or version.state not in {RegistryVersionState.APPROVED, RegistryVersionState.ACTIVE}:
        raise DeploymentError(f"{expected_type.lower()} registry version is not approved")
    if version.gate_status != "PASSED" or not model or model.model_type != expected_type:
        raise DeploymentError(f"{expected_type.lower()} registry version is incompatible or failed its gates")
    return version


def prepare_revision(session, storage, user, *, name: str, version: str, detection_version_id: str, recognition_version_id: str) -> PipelineRevision:
    require_engineer(user)
    detector = _approved_component(session, detection_version_id, "DETECTION")
    recognizer = _approved_component(session, recognition_version_id, "RECOGNITION")
    if session.scalar(select(PipelineRevision.id).where((PipelineRevision.name == name) & (PipelineRevision.version == version))):
        raise DeploymentConflict("pipeline revision already exists")
    item = PipelineRevision(name=name, version=version, detection_version_id=detector.id, recognition_version_id=recognizer.id,
        detector_sha256=detector.artifact_sha256, recognizer_sha256=recognizer.artifact_sha256,
        state=PipelineRevisionState.PREPARING, created_by_id=user.id)
    session.add(item); session.commit(); session.refresh(item)
    root = storage.root / "deployments" / item.id
    temporary = Path(tempfile.mkdtemp(prefix=f".{item.id}-", dir=root.parent if root.parent.exists() else storage.root))
    try:
        for registry, role in ((detector, "detector"), (recognizer, "recognizer")):
            source = storage.path_for(registry.artifact_storage_key)
            if hashlib.sha256(source.read_bytes()).hexdigest() != registry.artifact_sha256:
                raise DeploymentError(f"{role} registry artifact hash mismatch")
            safe_extract(source, temporary / role)
            validate_model_directory(temporary / role)
        root.parent.mkdir(parents=True, exist_ok=True)
        if root.exists(): raise DeploymentConflict("deployment artifact path already exists")
        temporary.replace(root)
        detector_path, recognizer_path = root / "detector", root / "recognizer"
        pipeline = ModelPipeline(name=f"deployment:{name}", version=version, detector_path=str(detector_path), recognizer_path=str(recognizer_path),
            detector_sha256=validate_model_directory(detector_path), recognizer_sha256=validate_model_directory(recognizer_path), is_available=True)
        session.add(pipeline); session.flush()
        item.model_pipeline_id=pipeline.id; item.detector_path=str(detector_path); item.recognizer_path=str(recognizer_path); item.state=PipelineRevisionState.AVAILABLE
        session.commit(); session.refresh(item); return item
    except Exception as exc:
        shutil.rmtree(temporary, ignore_errors=True)
        if root.exists() and item.model_pipeline_id is None: shutil.rmtree(root, ignore_errors=True)
        item.failure_reason=str(exc)[:500]; item.state=PipelineRevisionState.FAILED
        session.commit()
        raise


def create_target(session, user, name: str) -> DeploymentTarget:
    require_admin(user)
    if session.scalar(select(DeploymentTarget.id).where(DeploymentTarget.name == name)): raise DeploymentConflict("deployment target already exists")
    target=DeploymentTarget(name=name, generation=0); session.add(target); session.commit(); session.refresh(target); return target


def _default_loader(revision: PipelineRevision):
    return PaddleOcrAdapter(Path(revision.detector_path), Path(revision.recognizer_path))


def deploy(session, user, *, target_id: str, revision_id: str, reason: str, expected_generation: int, smoke_image: Path,
           action: str = DeploymentAction.ACTIVATE, loader=_default_loader) -> DeploymentEvent:
    require_admin(user)
    if not reason.strip(): raise DeploymentError("deployment reason is required")
    target=session.get(DeploymentTarget,target_id); revision=session.get(PipelineRevision,revision_id)
    if not target or not revision or revision.state != PipelineRevisionState.AVAILABLE: raise DeploymentError("available target and revision are required")
    if target.generation != expected_generation: raise DeploymentConflict("deployment target generation changed")
    if action == DeploymentAction.ROLLBACK:
        known=session.scalar(select(DeploymentEvent.id).where(DeploymentEvent.target_id==target.id,DeploymentEvent.revision_id==revision.id,DeploymentEvent.status==DeploymentStatus.SUCCEEDED))
        if not known: raise DeploymentConflict("rollback revision was never successfully deployed to this target")
    event=DeploymentEvent(target_id=target.id,revision_id=revision.id,previous_revision_id=target.active_revision_id,action=action,status=DeploymentStatus.PENDING,
        actor_id=user.id,reason=reason.strip(),evidence={"expected_generation":expected_generation},created_at=utcnow())
    session.add(event); session.commit(); session.refresh(event)
    try:
        engine=loader(revision)
        result=engine.predict(smoke_image, {})
        evidence={"expected_generation":expected_generation,"load":"passed","smoke":"passed","region_count":len(result.regions)}
        changed=session.execute(update(DeploymentTarget).where(DeploymentTarget.id==target.id,DeploymentTarget.generation==expected_generation)
            .values(active_revision_id=revision.id,generation=expected_generation+1,updated_at=utcnow()))
        if changed.rowcount != 1: raise DeploymentConflict("deployment target generation changed during validation")
        event.status=DeploymentStatus.SUCCEEDED; event.evidence=evidence; event.completed_at=utcnow(); session.commit(); session.refresh(event); return event
    except Exception as exc:
        session.rollback(); event=session.get(DeploymentEvent,event.id); event.status=DeploymentStatus.FAILED; event.error_message=str(exc)[:500]
        event.evidence={"expected_generation":expected_generation,"load_or_smoke":"failed"}; event.completed_at=utcnow(); session.commit()
        if isinstance(exc,DeploymentError): raise
        raise DeploymentError(f"candidate load or smoke failed: {exc}") from exc


def select_review_candidates(session, user, *, confidence_threshold: float = .75, random_rate: float = .02, seed: int = 0, validation_failed_result_ids: list[str] | None = None) -> list[ReviewCandidate]:
    require_engineer(user)
    if not 0 <= confidence_threshold <= 1 or not 0 <= random_rate <= 1: raise DeploymentError("review policy values must be between 0 and 1")
    rng=random.Random(seed); selected=[]; validation_failures=set(validation_failed_result_ids or [])
    for result in session.scalars(select(OcrResult).order_by(OcrResult.id)):
        count=session.scalar(select(func.count()).select_from(ReviewCandidate).where(ReviewCandidate.result_id==result.id)) or 0
        if count: continue
        region_count=len(result.regions)
        revision_count=session.scalar(select(func.count()).select_from(AnnotationRevision).join(Annotation,Annotation.id==AnnotationRevision.annotation_id).where(Annotation.source_result_id==result.id)) or 0
        texts=tuple(session.scalars(select(OcrTextRegion.text).where(OcrTextRegion.result_id==result.id).order_by(OcrTextRegion.sequence)))
        disagreement=None
        for comparison_id in session.scalars(select(OcrResult.id).where(OcrResult.page_id==result.page_id,OcrResult.id!=result.id)):
            comparison=tuple(session.scalars(select(OcrTextRegion.text).where(OcrTextRegion.result_id==comparison_id).order_by(OcrTextRegion.sequence)))
            if comparison != texts: disagreement=comparison_id;break
        if result.id in validation_failures: policy="VALIDATION_FAILURE"; score=None
        elif revision_count >= 2: policy="REPEATED_CORRECTION"; score=float(revision_count)
        elif disagreement: policy="MODEL_DISAGREEMENT"; score=None
        elif region_count == 0: policy="MISSING_REGIONS"; score=0.0
        elif result.average_confidence is not None and result.average_confidence < confidence_threshold: policy="LOW_CONFIDENCE"; score=result.average_confidence
        elif result.average_confidence is not None and result.average_confidence >= confidence_threshold and rng.random() < random_rate: policy="RANDOM_HIGH_CONFIDENCE"; score=result.average_confidence
        else: continue
        item=ReviewCandidate(result_id=result.id,policy=policy,status=ReviewCandidateStatus.QUEUED,score=score,
            evidence={"threshold":confidence_threshold,"random_rate":random_rate,"seed":seed,"region_count":region_count,"revision_count":revision_count,"comparison_result_id":disagreement},selected_by_id=user.id,created_at=utcnow())
        session.add(item); selected.append(item)
    session.commit()
    return selected
