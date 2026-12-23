from fastapi.testclient import TestClient

from sera_ocr.api.app import create_app
from sera_ocr.persistence.base import Base
from sera_ocr.persistence.models import ModelPipeline


def test_all_ui_pages_and_assets_are_served_outside_repository(settings, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    app = create_app(settings)
    Base.metadata.create_all(app.state.session_factory.kw["bind"])
    with app.state.session_factory() as session:
        session.add(ModelPipeline(name="test", version="1", detector_path="detector", recognizer_path="recognizer", detector_sha256="d" * 64, recognizer_sha256="r" * 64))
        session.commit()

    with TestClient(app) as client:
        for path in ("/", "/inference", "/fine-tuning", "/annotation-studio", "/datasets", "/training", "/registry", "/deployments"):
            response = client.get(path)
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/html")
            assert "SERA OCR" in response.text
            if path != "/":
                assert 'value="test-secret"' in response.text

        landing = client.get("/")
        assert "Open inference" in landing.text
        assert "Open fine-tuning" in landing.text

        playground = client.get("/inference")
        assert "Preparing bundled" in playground.text
        assert "/static/app.js?v=" in playground.text
        assert "test 1" in playground.text
        assert 'id="document-stage"' in playground.text
        assert "Loading registered models" not in playground.text

        for path in ("/static/app.css", "/static/app.js", "/static/landing.css", "/static/inference.css"):
            response = client.get(path)
            assert response.status_code == 200
            assert response.content
            assert response.headers["cache-control"] == "no-store, max-age=0"

        sample = client.get("/sample-document")
        assert sample.status_code == 200
        assert sample.headers["content-type"] == "image/jpeg"
        assert sample.content.startswith(b"\xff\xd8\xff")


def test_production_ui_never_embeds_api_key(settings):
    production = settings.model_copy(
        update={
            "environment": "production",
            "api_key": "production-secret-that-is-long-enough",
        }
    )

    with TestClient(create_app(production), base_url="http://localhost") as client:
        response = client.get("/")

    assert response.status_code == 200
    assert "production-secret-that-is-long-enough" not in response.text
