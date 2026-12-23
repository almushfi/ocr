from pathlib import Path

import numpy as np
import pytest

from sera_ocr.ocr.artifacts import REQUIRED_FILES
from sera_ocr.ocr.paddle_adapter import PaddleOcrAdapter


def model(path: Path) -> Path:
    path.mkdir()
    for name in REQUIRED_FILES:
        (path / name).write_bytes(b"artifact")
    return path


class Result:
    json = {"res": {"rec_texts": ["visible"], "rec_scores": np.array([0.9]), "rec_polys": np.array([[[0, 0], [5, 0], [5, 2], [0, 2]]])}}


class Engine:
    def predict(self, path, **options):
        return [Result()]


def test_adapter_uses_explicit_paths_and_normalizes_result(tmp_path: Path):
    captured = {}
    def factory(**kwargs):
        captured.update(kwargs)
        return Engine()
    detector, recognizer = model(tmp_path / "det"), model(tmp_path / "rec")
    (detector / "inference.yml").write_text("Global:\n  model_name: PP-OCRv6_tiny_det\n", encoding="utf-8")
    (recognizer / "inference.yml").write_text("Global:\n  model_name: PP-OCRv6_tiny_rec\n", encoding="utf-8")
    adapter = PaddleOcrAdapter(detector, recognizer, engine_factory=factory)
    result = adapter.predict(tmp_path / "image.png")
    assert captured["text_detection_model_dir"] == str(detector.resolve())
    assert captured["text_detection_model_name"] == "PP-OCRv6_tiny_det"
    assert captured["text_recognition_model_name"] == "PP-OCRv6_tiny_rec"
    assert result.regions[0].text == "visible"
    assert result.raw["rec_scores"] == [0.9]


def test_adapter_rejects_uncontrolled_options(tmp_path: Path):
    adapter = PaddleOcrAdapter(model(tmp_path / "det"), model(tmp_path / "rec"), engine_factory=lambda **_: Engine())
    with pytest.raises(ValueError, match="unsupported"):
        adapter.predict(tmp_path / "image.png", {"arbitrary": "value"})
