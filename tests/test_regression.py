from pathlib import Path

import pytest


def test_original_entry_point_is_preserved():
    assert 'print("Hello from sera-ocr!")' in Path("main.py").read_text()


@pytest.mark.integration
def test_real_ppocrv6_smoke_is_opt_in():
    import os
    if os.getenv("SERA_RUN_REAL_OCR") != "1":
        pytest.skip("set SERA_RUN_REAL_OCR=1 to run local-model integration")
    detector = os.environ["SERA_TEST_DETECTOR_PATH"]
    recognizer = os.environ["SERA_TEST_RECOGNIZER_PATH"]
    from sera_ocr.ocr.paddle_adapter import PaddleOcrAdapter
    result = PaddleOcrAdapter(Path(detector), Path(recognizer)).predict(Path("document.jpg"))
    assert len(result.regions) >= 20
