# SERA_OCR Regression Baseline

Baseline date: 2026-12-21 (Asia/Jakarta)  
Platform: Windows, Python 3.12.12, CPU-only PaddlePaddle

## Repository state

- Git contains no commits (`git log` has no entries).
- All project files are untracked, including `.gitignore`, source, sample, output, and dependency files.
- There is no CI configuration or test configuration.
- This baseline therefore records observed behavior but cannot compare against a committed revision.

## Executed checks

| Check | Result | Classification |
|---|---|---|
| `.venv/Scripts/python.exe --version` | PASS: Python 3.12.12 | Environment |
| `uv --version` | PASS: uv 0.9.22 | Environment |
| `python main.py` | PASS: prints `Hello from sera-ocr!` | Existing behavior |
| `python -m pytest -q` | NOT RUN: `No module named pytest` | Existing environment gap |
| `python test_ocr.py` | PASS: PP-OCRv6 Medium detector/recognizer loaded from cache; result and image written | Manual integration smoke |
| Paddle device check | PASS: PaddlePaddle reports CPU and no CUDA compilation | Environment |
| `uv pip list --python ...` | BLOCKED: access denied in user-level uv cache | Tool/environment limitation |

The `test_ocr.py` file is not a pytest test: it has no assertions or test functions and performs inference and file writes during import. Consequently, the repository currently has zero automated regression tests.

## OCR smoke baseline

- Input: `document.jpg`
- Input SHA-256: `BAB457F2C66C09C5CFA915E903CD2087E95EE57BE23C8FC51C4F00A273640A96`
- Pipeline request: PP-OCRv6, CPU, document orientation disabled, unwarping disabled, text-line orientation disabled.
- Resolved cached models: `PP-OCRv6_medium_det`, `PP-OCRv6_medium_rec`.
- Recognized regions: 28.
- Mean reported confidence: 0.9899657433.
- Minimum/maximum reported confidence: 0.9451605678 / 0.9999965429.
- Result JSON SHA-256 after audit run: `443F643FDD0F213067BABC4D8264F2910461D05E31029A7F5B8C13816852351D`.
- Visualization SHA-256 after audit run: `C1CF3E3AC32EC2097390362F85B0C03F84D80836B70734E64967C93778558CF7`.

Confidence is recorded only as output behavior and must not be interpreted as OCR accuracy. There is no ground-truth label, CER, WER, or detection metric for this sample.

The smoke execution overwrote the two generated files under `output/`, as the existing script is designed to do. Their working-tree status remains untracked.

## Existing failures and limitations

These predate Phase 0 documentation and are not introduced regressions:

1. `pytest` is unavailable and no automated tests exist.
2. Dependencies are undeclared; a fresh `uv sync` would not reproduce PaddleOCR inference.
3. The OCR experiment relies on user-cached models and does not prove offline startup on a clean host.
4. There are no error-path checks, invalid-input checks, performance thresholds, or deterministic result assertions.
5. There is no GPU runtime, so GPU inference or training cannot be baselined.
6. `uv pip list` cannot access part of the user cache under current sandbox permissions; direct package metadata inspection succeeded instead.
7. Generated OCR text is printed to the console, including identity-like data.

## Regression contract for Phase 1

Before Phase 1 is accepted:

- Pin and lock runtime dependencies, then confirm a clean environment can be created.
- Convert the current experiment into a marked real-inference smoke test that is opt-in and does not download implicitly.
- Add fast unit/contract tests using a fake OCR adapter plus at least one explicit local-model integration smoke test.
- Preserve recognition of the current sample at an agreed normalized contract level. Exact float or pixel equality should not be assumed across library/runtime upgrades without evidence.
- Preserve `main.py` behavior or deliberately replace it with a documented CLI entry point after approval.
- Ensure tests do not log recognized content and write only to isolated temporary directories.

## Suggested verification commands for the current baseline

```powershell
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe test_ocr.py
.\.venv\Scripts\python.exe -c "import paddle, paddleocr; print(paddle.__version__, paddleocr.__version__, paddle.device.get_device())"
```

`python -m pytest -q` is expected to fail until Phase 1 adds pytest as a development dependency.
