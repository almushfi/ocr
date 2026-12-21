import io

import pytest
from PIL import Image
from sqlalchemy import select

from sera_ocr.annotation.services import approved_training_revisions
from sera_ocr.application.services import now
from sera_ocr.persistence.models import Annotation, AnnotationRevision, AuditLog, Document, DocumentPage, ModelPipeline, OcrJob, OcrResult, OcrTextRegion, User, new_id


def png() -> bytes:
    stream = io.BytesIO(); Image.new("RGB", (100, 80), "white").save(stream, "PNG"); return stream.getvalue()


def auth(subject: str) -> dict[str, str]:
    return {"Authorization": "Bearer test-secret", "X-SERA-User-ID": subject}


def seed_result(app, client, subject="test-user") -> tuple[str, str]:
    client.get("/api/v1/models", headers=auth(subject))
    # Models endpoint authenticates but does not materialize a user; a protected history endpoint does.
    client.get("/api/v1/documents", headers=auth(subject))
    content = png()
    with app.state.session_factory() as session:
        user = session.scalar(select(User).where(User.subject == subject)); pipeline = session.scalar(select(ModelPipeline))
        document = Document(original_filename="annotation.png", media_type="image/png", storage_key="pending", sha256="a"*64, byte_size=len(content), page_count=1, status="COMPLETED", created_by_id=user.id)
        session.add(document); session.flush(); document.storage_key=f"documents/{document.id}/source.png"; app.state.storage.write_bytes(document.storage_key, content)
        page_key=f"documents/{document.id}/pages/00001.png"; app.state.storage.write_bytes(page_key, content)
        page=DocumentPage(document_id=document.id,page_number=1,width=100,height=80,rotation=0,storage_key=page_key,sha256="b"*64); session.add(page); session.flush()
        job=OcrJob(document_id=document.id,pipeline_id=pipeline.id,requested_by_id=user.id,status="COMPLETED",device="cpu",preprocessing={}); session.add(job); session.flush()
        result=OcrResult(id=new_id(),job_id=job.id,page_id=page.id,raw_result={"immutable":True},inference_ms=1,average_confidence=.5,created_at=now())
        result.regions=[OcrTextRegion(sequence=0,polygon=[[10,10],[50,10],[50,25],[10,25]],text="original",confidence=.5),OcrTextRegion(sequence=1,polygon=[[10,30],[60,30],[60,45],[10,45]],text="second",confidence=.95)]
        session.add(result)
        session.commit(); return result.id, document.id


def test_revision_submit_review_approval_and_supersede(app, client):
    result_id, document_id = seed_result(app, client)
    created=client.post("/api/v1/annotations",headers=auth("test-user"),json={"source_result_id":result_id,"purpose":"OCR_TRANSCRIPTION"})
    assert created.status_code==201,created.text
    annotation=created.json(); assert annotation["state"]=="DRAFT"; assert len(annotation["current_revision"]["regions"])==2
    assert annotation["current_revision"]["regions"][0]["crop_sha256"]
    crop=client.get(annotation["current_revision"]["regions"][0]["crop_url"],headers=auth("test-user")); assert crop.status_code==200; assert crop.headers["content-type"]=="image/png"
    regions=annotation["current_revision"]["regions"]
    payload=[{"source_region_id":regions[0]["source_region_id"],"polygon":[[12,12],[52,12],[52,28],[12,28]],"transcription":"corrected","status":"NORMAL"},{"source_region_id":None,"polygon":[[65,30],[90,30],[90,50],[65,50]],"transcription":"missing","status":"NORMAL"}]
    revised=client.patch(f"/api/v1/annotations/{annotation['id']}",headers=auth("test-user"),json={"expected_version":annotation["version"],"regions":payload,"note":"correct OCR"})
    assert revised.status_code==200,revised.text
    annotation=revised.json(); assert len(annotation["revision_history"])==2
    stale=client.patch(f"/api/v1/annotations/{annotation['id']}",headers=auth("test-user"),json={"expected_version":1,"regions":payload})
    assert stale.status_code==409
    submitted=client.post(f"/api/v1/annotations/{annotation['id']}/submit",headers=auth("test-user"),json={"expected_version":annotation["version"]}).json()
    own_review=client.post(f"/api/v1/annotations/{annotation['id']}/approve",headers=auth("test-user"),json={"expected_version":submitted["version"]})
    assert own_review.status_code==403
    approved=client.post(f"/api/v1/annotations/{annotation['id']}/approve",headers=auth("review-user"),json={"expected_version":submitted["version"]})
    assert approved.status_code==200,approved.text; assert approved.json()["state"]=="APPROVED"
    with app.state.session_factory() as session:
        assert len(list(approved_training_revisions(session)))==1
        original=session.get(OcrResult,result_id); assert original.raw_result=={"immutable":True}; assert original.regions[0].text=="original"
        assert session.scalar(select(AuditLog).where(AuditLog.action=="annotation.approved"))
    replacement=client.post("/api/v1/annotations",headers=auth("test-user"),json={"source_result_id":result_id,"purpose":"OCR_TRANSCRIPTION"})
    assert replacement.status_code==201; assert replacement.json()["supersedes_id"]==annotation["id"]
    with app.state.session_factory() as session:
        assert session.get(Annotation,annotation["id"]).state=="SUPERSEDED"
    assert client.get(f"/api/v1/documents/{document_id}/annotations",headers=auth("test-user")).status_code==200


def test_predictions_and_revisions_are_actually_immutable(app, client):
    result_id,_=seed_result(app,client)
    annotation=client.post("/api/v1/annotations",headers=auth("test-user"),json={"source_result_id":result_id}).json()
    with app.state.session_factory() as session:
        result=session.get(OcrResult,result_id); result.raw_result={"changed":True}
        with pytest.raises(ValueError,match="immutable"):
            session.commit()
        session.rollback()
        revision=session.get(AnnotationRevision,annotation["current_revision_id"]); revision.note="changed"
        with pytest.raises(ValueError,match="immutable"):
            session.commit()


def test_rejection_requires_reason_and_can_be_revised(app, client):
    result_id,_=seed_result(app,client)
    annotation=client.post("/api/v1/annotations",headers=auth("test-user"),json={"source_result_id":result_id}).json()
    submitted=client.post(f"/api/v1/annotations/{annotation['id']}/submit",headers=auth("test-user"),json={"expected_version":annotation["version"]}).json()
    assert client.post(f"/api/v1/annotations/{annotation['id']}/reject",headers=auth("review-user"),json={"expected_version":submitted["version"],"reason":""}).status_code==422
    rejected=client.post(f"/api/v1/annotations/{annotation['id']}/reject",headers=auth("review-user"),json={"expected_version":submitted["version"],"reason":"incorrect transcription"}).json()
    assert rejected["state"]=="REJECTED"
    regions=[{"source_region_id":r["source_region_id"],"polygon":r["polygon"],"transcription":r["transcription"],"status":r["status"]} for r in rejected["current_revision"]["regions"]]
    revised=client.patch(f"/api/v1/annotations/{annotation['id']}",headers=auth("test-user"),json={"expected_version":rejected["version"],"regions":regions})
    assert revised.status_code==200; assert revised.json()["state"]=="DRAFT"


def test_roles_and_business_field_labels_are_enforced(app, client):
    result_id,_=seed_result(app,client)
    forbidden=client.post("/api/v1/annotations",headers=auth("viewer-user"),json={"source_result_id":result_id})
    assert forbidden.status_code==403
    business=client.post("/api/v1/annotations",headers=auth("test-user"),json={"source_result_id":result_id,"purpose":"BUSINESS_FIELD"}).json()
    submitted=client.post(f"/api/v1/annotations/{business['id']}/submit",headers=auth("test-user"),json={"expected_version":business["version"]}).json()
    client.post(f"/api/v1/annotations/{business['id']}/approve",headers=auth("review-user"),json={"expected_version":submitted["version"]})
    with app.state.session_factory() as session:
        assert list(approved_training_revisions(session))==[]
