from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from sera_ocr.model_setup import install_pipeline
from sera_ocr.ocr.artifacts import REQUIRED_FILES
from sera_ocr.persistence.base import Base


def source(path: Path, marker: bytes) -> Path:
    path.mkdir()
    for name in REQUIRED_FILES:
        (path / name).write_bytes(marker + name.encode())
    return path


def test_install_pipeline_copies_verifies_and_refuses_overwrite(tmp_path: Path):
    engine = create_engine(f"sqlite:///{tmp_path / 'models.db'}")
    Base.metadata.create_all(engine)
    detector = source(tmp_path / "detector-source", b"detector")
    recognizer = source(tmp_path / "recognizer-source", b"recognizer")
    with Session(engine) as session:
        pipeline = install_pipeline(session, tmp_path / "models", "ppocr", "1", detector, recognizer)
        assert Path(pipeline.detector_path).is_dir()
        assert len(pipeline.detector_sha256) == 64
        with pytest.raises(ValueError, match="already exists"):
            install_pipeline(session, tmp_path / "models", "ppocr", "1", detector, recognizer)
