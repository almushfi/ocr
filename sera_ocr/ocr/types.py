from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class OcrRegion:
    polygon: list[list[float]]
    text: str
    confidence: float


@dataclass(frozen=True)
class OcrPageResult:
    regions: tuple[OcrRegion, ...]
    inference_ms: float
    raw: dict[str, Any]
