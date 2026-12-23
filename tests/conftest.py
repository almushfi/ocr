from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from sera_ocr.api.app import create_app
from sera_ocr.config import Settings
from sera_ocr.ocr.artifacts import REQUIRED_FILES
from sera_ocr.persistence.base import Base
from sera_ocr.persistence.models import ModelPipeline


def make_model(path: Path) -> Path:
    path.mkdir(parents=True)
    for name in REQUIRED_FILES:
        (path / name).write_bytes(f"test-{name}".encode())
    return path


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        storage_root=tmp_path / "storage",
        model_root=tmp_path / "models",
        api_key="test-secret",
        require_auth=True,
        max_upload_bytes=1_000_000,
        max_image_pixels=1_000_000,
        trusted_hosts="localhost,127.0.0.1,testserver",
        role_assignments='{"test-user":["AI_ENGINEER","ANNOTATOR","REVIEWER"],"review-user":["REVIEWER"],"viewer-user":["VIEWER"],"admin-user":["ADMINISTRATOR"]}',
    )


@pytest.fixture
def app(settings: Settings, tmp_path: Path):
    application = create_app(settings)
    engine = application.state.session_factory.kw["bind"]
    Base.metadata.create_all(engine)
    detector = make_model(tmp_path / "detector")
    recognizer = make_model(tmp_path / "recognizer")
    with application.state.session_factory() as session:
        session.add(ModelPipeline(name="test", version="1", detector_path=str(detector), recognizer_path=str(recognizer), detector_sha256="d" * 64, recognizer_sha256="r" * 64))
        session.commit()
    return application


@pytest.fixture
def client(app):
    with TestClient(app) as value:
        yield value


@pytest.fixture
def auth_headers():
    return {"Authorization": "Bearer test-secret", "X-SERA-User-ID": "test-user"}
