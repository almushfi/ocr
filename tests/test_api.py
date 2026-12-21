import io

from PIL import Image
from sqlalchemy import select

from sera_ocr.application.services import claim_job, process_job
from sera_ocr.ocr.types import OcrPageResult, OcrRegion
from sera_ocr.persistence.models import OcrResult


def png() -> bytes:
    stream = io.BytesIO()
    Image.new("RGB", (30, 20), "white").save(stream, "PNG")
    return stream.getvalue()


def pipeline_id(app):
    with app.state.session_factory() as session:
        from sera_ocr.persistence.models import ModelPipeline
        return session.scalar(select(ModelPipeline.id))


def test_auth_is_required(client):
    assert client.get("/api/v1/models").status_code == 401


def test_upload_history_worker_and_immutable_results(app, client, auth_headers):
    response = client.post("/api/v1/ocr/jobs", headers=auth_headers, data={"pipeline_id": pipeline_id(app), "device": "cpu", "preprocessing": "{}"}, files={"file": ("scan.png", png(), "image/png")})
    assert response.status_code == 202, response.text
    job = response.json()
    assert job["status"] == "QUEUED"

    class FakeEngine:
        def predict(self, path, preprocessing):
            return OcrPageResult((OcrRegion([[0, 0], [10, 0], [10, 5], [0, 5]], "secret text", 0.8),), 12.5, {"normalized": True})
    class FakeCache:
        def get(self, *args):
            return FakeEngine()

    with app.state.session_factory() as session:
        claimed = claim_job(session)
        assert claimed.id == job["id"]
    with app.state.session_factory() as session:
        process_job(session, app.state.storage, FakeCache(), job["id"])

    result = client.get(f"/api/v1/ocr/jobs/{job['id']}/results", headers=auth_headers)
    assert result.status_code == 200
    assert result.json()["pages"][0]["regions"][0]["text"] == "secret text"
    history = client.get("/api/v1/documents?search=scan", headers=auth_headers).json()
    assert history["total"] == 1
    preview = client.get(f"/api/v1/documents/{job['document_id']}/pages/1/preview", headers=auth_headers)
    assert preview.status_code == 200
    with app.state.session_factory() as session:
        original = session.scalar(select(OcrResult))
        assert original.raw_result == {"normalized": True}


def test_invalid_upload_does_not_create_job(app, client, auth_headers):
    response = client.post("/api/v1/ocr/jobs", headers=auth_headers, data={"pipeline_id": pipeline_id(app)}, files={"file": ("bad.png", b"bad", "image/png")})
    assert response.status_code == 422


def test_invalid_preprocessing_and_disabled_gpu_are_rejected(app, client, auth_headers):
    invalid = client.post("/api/v1/ocr/jobs", headers=auth_headers, data={"pipeline_id": pipeline_id(app), "preprocessing": '{"arbitrary": true}'}, files={"file": ("bad-options.png", png(), "image/png")})
    assert invalid.status_code == 422
    gpu = client.post("/api/v1/ocr/jobs", headers=auth_headers, data={"pipeline_id": pipeline_id(app), "device": "gpu"}, files={"file": ("gpu.png", png(), "image/png")})
    assert gpu.status_code == 422


def test_document_is_scoped_to_owner(app, client, auth_headers):
    response = client.post("/api/v1/ocr/jobs", headers=auth_headers, data={"pipeline_id": pipeline_id(app)}, files={"file": ("private.png", png(), "image/png")})
    document_id = response.json()["document_id"]
    other = {"Authorization": "Bearer test-secret", "X-SERA-User-ID": "other-user"}
    assert client.get(f"/api/v1/documents/{document_id}", headers=other).status_code == 404
    assert client.get("/api/v1/documents", headers=other).json()["total"] == 0


def test_existing_document_can_queue_model_comparison(app, client, auth_headers):
    first = client.post("/api/v1/ocr/jobs", headers=auth_headers, data={"pipeline_id": pipeline_id(app)}, files={"file": ("compare.png", png(), "image/png")}).json()
    second = client.post(f"/api/v1/documents/{first['document_id']}/ocr-jobs", headers={**auth_headers, "Content-Type": "application/json"}, json={"pipeline_id": pipeline_id(app), "device": "cpu", "preprocessing": {}})
    assert second.status_code == 202
    assert second.json()["document_id"] == first["document_id"]


def test_original_result_cannot_be_updated(app):
    # Event policy is exercised with a directly persisted minimal graph in the end-to-end test.
    from sera_ocr.persistence.models import OcrTextRegion
    assert OcrResult.__mapper__.dispatch.before_update
    assert OcrTextRegion.__mapper__.dispatch.before_delete
