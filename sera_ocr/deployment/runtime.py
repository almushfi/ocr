import threading
from pathlib import Path

from sqlalchemy import select

from sera_ocr.ocr.paddle_adapter import PaddleOcrAdapter
from sera_ocr.persistence.base import utcnow
from sera_ocr.persistence.models import DeploymentTarget, PipelineRevision, WorkerDeploymentState


class DeploymentEngineManager:
    """Generation-aware, load-before-swap engine holder for long-lived workers."""
    def __init__(self, worker_id: str, loader=None):
        self.worker_id=worker_id
        self.loader=loader or (lambda revision,device: PaddleOcrAdapter(Path(revision.detector_path),Path(revision.recognizer_path),device=device))
        self._lock=threading.RLock()
        self._active={}

    def get(self, session, target_id: str, device: str = "cpu"):
        key=(target_id,device)
        target=session.get(DeploymentTarget,target_id)
        if not target or not target.active_revision_id: raise ValueError("deployment target has no active revision")
        with self._lock:
            cached=self._active.get(key)
            if cached and cached[0]==target.generation:return cached[2]
        revision=session.get(PipelineRevision,target.active_revision_id)
        try:
            candidate=self.loader(revision,device)
        except Exception as exc:
            self._record(session,target,None,"FAILED",str(exc));raise
        session.refresh(target)
        if target.active_revision_id!=revision.id:
            return self.get(session,target_id,device)
        with self._lock:
            self._active[key]=(target.generation,revision.id,candidate)
        self._record(session,target,revision.id,"LOADED",None)
        return candidate

    def _record(self,session,target,revision_id,status,error):
        row=session.scalar(select(WorkerDeploymentState).where(WorkerDeploymentState.worker_id==self.worker_id,WorkerDeploymentState.target_id==target.id))
        if row is None:
            row=WorkerDeploymentState(worker_id=self.worker_id,target_id=target.id,observed_generation=target.generation,heartbeat_at=utcnow(),status=status)
            session.add(row)
        row.observed_generation=target.generation;row.loaded_revision_id=revision_id;row.status=status;row.error_message=(error or "")[:500] or None;row.heartbeat_at=utcnow();session.commit()
