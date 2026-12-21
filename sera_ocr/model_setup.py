import shutil
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from sera_ocr.ocr.artifacts import REQUIRED_FILES, validate_model_directory
from sera_ocr.persistence.models import ModelPipeline


def install_pipeline(session: Session, model_root: Path, name: str, version: str, detector_source: Path, recognizer_source: Path) -> ModelPipeline:
    existing = session.scalar(select(ModelPipeline).where(ModelPipeline.name == name, ModelPipeline.version == version))
    if existing is not None:
        raise ValueError("model pipeline version already exists")
    detector_hash = validate_model_directory(detector_source)
    recognizer_hash = validate_model_directory(recognizer_source)
    target = model_root.resolve() / name / version
    if target.exists():
        raise ValueError("model target already exists; model versions are immutable")
    detector_target = target / "detector"
    recognizer_target = target / "recognizer"
    try:
        detector_target.mkdir(parents=True)
        recognizer_target.mkdir(parents=True)
        for filename in REQUIRED_FILES:
            shutil.copy2(detector_source / filename, detector_target / filename)
            shutil.copy2(recognizer_source / filename, recognizer_target / filename)
        if validate_model_directory(detector_target) != detector_hash or validate_model_directory(recognizer_target) != recognizer_hash:
            raise ValueError("copied model checksum mismatch")
        pipeline = ModelPipeline(name=name, version=version, detector_path=str(detector_target), recognizer_path=str(recognizer_target), detector_sha256=detector_hash, recognizer_sha256=recognizer_hash)
        session.add(pipeline)
        session.commit()
        session.refresh(pipeline)
        return pipeline
    except Exception:
        if target.is_dir():
            shutil.rmtree(target)
        session.rollback()
        raise
