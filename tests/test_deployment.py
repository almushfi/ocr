from pathlib import Path
from types import SimpleNamespace

import pytest

from sera_ocr.deployment.runtime import DeploymentEngineManager
from sera_ocr.deployment.services import DeploymentConflict,DeploymentError,deploy
from sera_ocr.domain.enums import DeploymentAction,DeploymentStatus,PipelineRevisionState
from sera_ocr.persistence.models import DeploymentEvent,DeploymentTarget,PipelineRevision,User,UserRole


def admin(session):
    user=User(subject="phase6-admin",display_name="Admin",is_active=True);session.add(user);session.flush()
    session.add(UserRole(user_id=user.id,role="ADMINISTRATOR",created_at=__import__("sera_ocr.persistence.base",fromlist=["utcnow"]).utcnow()));session.commit();return user

def revision(session,name):
    item=PipelineRevision(name=name,version="1",detection_version_id=f"d-{name}",recognition_version_id=f"r-{name}",detector_sha256="d"*64,recognizer_sha256="r"*64,state=PipelineRevisionState.AVAILABLE,created_by_id=session.scalar(__import__("sqlalchemy").select(User.id)),detector_path="det",recognizer_path="rec")
    session.add(item);session.commit();return item

def loader(label,fail=False):
    def load(_revision):
        if fail:raise RuntimeError("load failed")
        return SimpleNamespace(predict=lambda *_args,**_kwargs:SimpleNamespace(regions=(label,)))
    return load

def test_failed_candidate_never_replaces_active_and_attempt_is_audited(app,tmp_path):
    with app.state.session_factory() as session:
        user=admin(session);old=revision(session,"old");new=revision(session,"new");target=DeploymentTarget(name="production",active_revision_id=old.id,generation=3);session.add(target);session.commit()
        with pytest.raises(DeploymentError):deploy(session,user,target_id=target.id,revision_id=new.id,reason="candidate",expected_generation=3,smoke_image=tmp_path/"smoke.png",loader=loader("new",True))
        session.refresh(target);assert target.active_revision_id==old.id and target.generation==3
        event=session.query(DeploymentEvent).one();assert event.status==DeploymentStatus.FAILED and "load failed" in event.error_message

def test_activation_concurrency_and_restart_safe_rollback(app,tmp_path):
    with app.state.session_factory() as session:
        user=admin(session);old=revision(session,"old2");new=revision(session,"new2");target=DeploymentTarget(name="staging",active_revision_id=old.id,generation=0);session.add(target);session.commit()
        # Establish old as a previously successful, rollback-eligible revision.
        session.add(DeploymentEvent(target_id=target.id,revision_id=old.id,action=DeploymentAction.ACTIVATE,status=DeploymentStatus.SUCCEEDED,actor_id=user.id,reason="initial",evidence={},created_at=__import__("sera_ocr.persistence.base",fromlist=["utcnow"]).utcnow()));session.commit()
        deploy(session,user,target_id=target.id,revision_id=new.id,reason="release",expected_generation=0,smoke_image=tmp_path/"smoke.png",loader=loader("new"))
        with pytest.raises(DeploymentConflict):deploy(session,user,target_id=target.id,revision_id=old.id,reason="stale",expected_generation=0,smoke_image=tmp_path/"smoke.png",loader=loader("old"))
        target_id=target.id;old_id=old.id
    # A fresh session simulates process restart; rollback relies only on persisted state.
    with app.state.session_factory() as session:
        user=session.query(User).filter_by(subject="phase6-admin").one();target=session.get(DeploymentTarget,target_id)
        deploy(session,user,target_id=target.id,revision_id=old_id,reason="incident rollback",expected_generation=1,smoke_image=tmp_path/"smoke.png",action=DeploymentAction.ROLLBACK,loader=loader("old"))
        session.refresh(target);assert target.active_revision_id==old_id and target.generation==2

def test_worker_loads_before_swap_and_observes_generation(app):
    calls=[]
    with app.state.session_factory() as session:
        user=admin(session);first=revision(session,"worker1");second=revision(session,"worker2");target=DeploymentTarget(name="workers",active_revision_id=first.id,generation=1);session.add(target);session.commit()
        manager=DeploymentEngineManager("worker-a",lambda revision,device:calls.append(revision.id) or object())
        engine1=manager.get(session,target.id);assert manager.get(session,target.id) is engine1 and calls==[first.id]
        target.active_revision_id=second.id;target.generation=2;session.commit()
        engine2=manager.get(session,target.id);assert engine2 is not engine1 and calls==[first.id,second.id]
