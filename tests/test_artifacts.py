from pathlib import Path

import pytest

from sera_ocr.ocr.artifacts import ModelArtifactError, REQUIRED_FILES, validate_model_directory


def test_model_artifacts_have_stable_checksum(tmp_path: Path):
    for name in REQUIRED_FILES:
        (tmp_path / name).write_text(name)
    assert validate_model_directory(tmp_path) == validate_model_directory(tmp_path)


def test_model_artifacts_require_every_file(tmp_path: Path):
    with pytest.raises(ModelArtifactError, match="missing"):
        validate_model_directory(tmp_path)
