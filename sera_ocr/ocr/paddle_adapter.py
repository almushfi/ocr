import threading
import time
import re
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sera_ocr.ocr.artifacts import validate_model_directory
from sera_ocr.ocr.types import OcrPageResult, OcrRegion

ALLOWED_PREPROCESSING = {
    "text_det_limit_side_len",
    "text_det_limit_type",
    "text_det_thresh",
    "text_det_box_thresh",
    "text_det_unclip_ratio",
    "text_rec_score_thresh",
    "return_word_box",
}


def validate_preprocessing(options: dict[str, Any]) -> None:
    unexpected = set(options) - ALLOWED_PREPROCESSING
    if unexpected:
        raise ValueError(f"unsupported preprocessing options: {sorted(unexpected)}")
    for key in ("text_det_thresh", "text_det_box_thresh", "text_rec_score_thresh"):
        if key in options and (not isinstance(options[key], (int, float)) or isinstance(options[key], bool) or not 0 <= options[key] <= 1):
            raise ValueError(f"{key} must be a number from 0 to 1")
    if "text_det_limit_side_len" in options and (not isinstance(options["text_det_limit_side_len"], int) or options["text_det_limit_side_len"] <= 0):
        raise ValueError("text_det_limit_side_len must be a positive integer")
    if "text_det_limit_type" in options and options["text_det_limit_type"] not in {"min", "max"}:
        raise ValueError("text_det_limit_type must be min or max")
    if "text_det_unclip_ratio" in options and (not isinstance(options["text_det_unclip_ratio"], (int, float)) or options["text_det_unclip_ratio"] <= 0):
        raise ValueError("text_det_unclip_ratio must be positive")
    if "return_word_box" in options and not isinstance(options["return_word_box"], bool):
        raise ValueError("return_word_box must be boolean")


class PaddleOcrAdapter:
    def __init__(
        self,
        detector_path: Path,
        recognizer_path: Path,
        *,
        device: str = "cpu",
        engine_factory: Callable[..., Any] | None = None,
    ):
        validate_model_directory(detector_path)
        validate_model_directory(recognizer_path)
        if device not in {"cpu", "gpu"}:
            raise ValueError("device must be cpu or gpu")
        if engine_factory is None:
            from paddleocr import PaddleOCR

            engine_factory = PaddleOCR
        engine_options = {
            "text_detection_model_dir": str(detector_path.resolve()),
            "text_recognition_model_dir": str(recognizer_path.resolve()),
            "device": device,
            "use_doc_orientation_classify": False,
            "use_doc_unwarping": False,
            "use_textline_orientation": False,
        }
        detector_name = _model_name(detector_path)
        recognizer_name = _model_name(recognizer_path)
        if detector_name:
            engine_options["text_detection_model_name"] = detector_name
        if recognizer_name:
            engine_options["text_recognition_model_name"] = recognizer_name
        self._engine = engine_factory(**engine_options)

    def predict(self, image_path: Path, preprocessing: dict[str, Any] | None = None) -> OcrPageResult:
        options = preprocessing or {}
        validate_preprocessing(options)
        started = time.perf_counter()
        predictions = list(self._engine.predict(str(image_path), **options))
        elapsed = (time.perf_counter() - started) * 1000
        if len(predictions) != 1:
            raise RuntimeError("expected one OCR result for one page image")
        raw = _extract_result(predictions[0])
        texts = raw.get("rec_texts", [])
        scores = raw.get("rec_scores", [])
        polygons = raw.get("rec_polys", raw.get("dt_polys", []))
        if not (len(texts) == len(scores) == len(polygons)):
            raise RuntimeError("OCR result contains inconsistent region arrays")
        regions = tuple(
            OcrRegion(_plain(polygon), str(text), float(score))
            for polygon, text, score in zip(polygons, texts, scores, strict=True)
        )
        normalized = _plain(raw)
        return OcrPageResult(regions, elapsed, normalized)


def _model_name(model_path: Path) -> str | None:
    """Read PaddleX's declared model name without accepting arbitrary YAML."""
    match = re.search(
        r"(?m)^\s*model_name:\s*([A-Za-z0-9_.-]+)\s*$",
        (model_path / "inference.yml").read_text(encoding="utf-8"),
    )
    return match.group(1) if match else None


def _extract_result(result: Any) -> dict[str, Any]:
    value = getattr(result, "json", None)
    if callable(value):
        value = value()
    if isinstance(value, dict):
        return value.get("res", value)
    value = getattr(result, "res", None)
    if isinstance(value, dict):
        return value
    if isinstance(result, dict):
        return result.get("res", result)
    raise RuntimeError("unsupported PaddleOCR result object")


def _plain(value: Any) -> Any:
    if hasattr(value, "tolist"):
        return value.tolist()
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


class EngineCache:
    def __init__(self, max_size: int):
        if max_size < 1:
            raise ValueError("cache size must be positive")
        self.max_size = max_size
        self._items: OrderedDict[tuple[str, str, str], PaddleOcrAdapter] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, detector: Path, recognizer: Path, device: str) -> PaddleOcrAdapter:
        key = (str(detector.resolve()), str(recognizer.resolve()), device)
        with self._lock:
            if key in self._items:
                adapter = self._items.pop(key)
                self._items[key] = adapter
                return adapter
            adapter = PaddleOcrAdapter(detector, recognizer, device=device)
            self._items[key] = adapter
            while len(self._items) > self.max_size:
                self._items.popitem(last=False)
            return adapter
