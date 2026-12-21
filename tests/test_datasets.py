import hashlib
import io
import zipfile
from sqlalchemy import select

from sera_ocr.persistence.models import DatasetSample, DocumentPage
from tests.test_annotations import auth, seed_result


def approve_revision(app, client, suffix):
    result_id, _ = seed_result(app, client)
    created = client.post("/api/v1/annotations", headers=auth("test-user"), json={"source_result_id": result_id, "purpose": "OCR_TRANSCRIPTION"}).json()
    regions = created["current_revision"]["regions"]
    payload = [{"source_region_id": r["source_region_id"], "polygon": r["polygon"], "transcription": f"{r['transcription']}-{suffix}", "status": "NORMAL"} for r in regions]
    revised = client.patch(f"/api/v1/annotations/{created['id']}", headers=auth("test-user"), json={"expected_version": created["version"], "regions": payload}).json()
    submitted = client.post(f"/api/v1/annotations/{created['id']}/submit", headers=auth("test-user"), json={"expected_version": revised["version"]}).json()
    approved = client.post(f"/api/v1/annotations/{created['id']}/approve", headers=auth("review-user"), json={"expected_version": submitted["version"]}).json()
    with app.state.session_factory() as session:
        for page in session.scalars(select(DocumentPage)):
            page.sha256 = hashlib.sha256(app.state.storage.read_bytes(page.storage_key)).hexdigest()
        session.commit()
    return approved["current_revision_id"]


def test_dataset_snapshot_split_export_and_freeze(app, client):
    revision_ids = [approve_revision(app, client, str(i)) for i in range(3)]
    created = client.post("/api/v1/datasets", headers=auth("test-user"), json={"name": "Approved corpus", "description": "phase 3", "dataset_type": "COMBINED"})
    assert created.status_code == 201, created.text
    version = client.post(f"/api/v1/datasets/{created.json()['id']}/versions", headers=auth("test-user"), json={"annotation_revision_ids": revision_ids, "random_seed": 17, "train_ratio": .34, "validation_ratio": .33, "test_ratio": .33})
    assert version.status_code == 201, version.text; version_id = version.json()["id"]
    checked = client.post(f"/api/v1/dataset-versions/{version_id}/validate", headers=auth("test-user"))
    assert checked.status_code == 200, checked.text; assert checked.json()["valid"] is True; assert checked.json()["sample_count"] == 9
    sample_data = client.get(f"/api/v1/dataset-versions/{version_id}/samples?page_size=20", headers=auth("test-user")).json()["items"]
    by_document = {}
    for sample in sample_data: by_document.setdefault(sample["document_id"], set()).add(sample["split"])
    assert all(len(splits) == 1 for splits in by_document.values())
    published = client.post(f"/api/v1/dataset-versions/{version_id}/publish", headers=auth("test-user"))
    assert published.status_code == 200, published.text; assert published.json()["state"] == "PUBLISHED"
    exported = client.get(f"/api/v1/dataset-versions/{version_id}/export", headers=auth("test-user")); assert exported.status_code == 200
    with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
        assert "manifest.json" in archive.namelist(); labels = [n for n in archive.namelist() if n.endswith("labels.txt")]
        assert labels and all("\t" in archive.read(name).decode() for name in labels)
    frozen = client.post(f"/api/v1/dataset-versions/{version_id}/annotations", headers=auth("test-user"), json={"annotation_revision_ids": [revision_ids[0]]})
    assert frozen.status_code == 409


def test_dataset_management_requires_engineer(client):
    response = client.post("/api/v1/datasets", headers=auth("viewer-user"), json={"name": "blocked", "dataset_type": "DETECTION"})
    assert response.status_code == 403
