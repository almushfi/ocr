# SERA OCR

Current scope includes offline PP-OCRv6 inference, persistent OCR history, Human-in-the-Loop annotation, immutable datasets, training, evaluation, registry, atomic deployment/rollback, and production operations.

SERA OCR is an incremental continuous OCR improvement platform. Phases 1–3 provide offline PP-OCRv6 inference, persistent OCR history, immutable results, a Human-in-the-Loop Annotation Studio, and versioned dataset management.

## Requirements

- Python 3.12
- uv
- PostgreSQL
- Approved local PP-OCRv6 detection and recognition inference directories containing `inference.json`, `inference.pdiparams`, and `inference.yml`

The pinned baseline is PaddleOCR/PaddleX 3.8.0 with PaddlePaddle 3.2.0. The default dependency is the CPU PaddlePaddle build. GPU installation must use the official build matching the target CUDA environment and must be validated separately.

## Local setup

```powershell
uv sync --dev
Copy-Item .env.example .env
docker compose up -d postgres
uv run alembic upgrade head
```

Set a strong `SERA_API_KEY`, set `SERA_POSTGRES_PASSWORD`, and use the same value in `SERA_DATABASE_URL`. The example values are placeholders and must be changed.

Configure development role assignments as JSON in `SERA_ROLE_ASSIGNMENTS`. Supported roles are `ADMINISTRATOR`, `AI_ENGINEER`, `ANNOTATOR`, `REVIEWER`, and `VIEWER`. The shared API-key identity mechanism remains development-only.

Install already acquired and approved local inference artifacts explicitly:

```powershell
uv run sera-ocr-models pp-ocrv6-medium 1.0 `
  --detector-source C:\approved-models\PP-OCRv6_medium_det `
  --recognizer-source C:\approved-models\PP-OCRv6_medium_rec
```

This copies artifacts into an immutable version directory, validates required files and checksums, and registers the pipeline. It never downloads during API or worker requests. Model acquisition is intentionally an out-of-band administrator action until an approved internal download source and checksum catalog are provided.

Start the API and OCR worker in separate terminals:

```powershell
uv run sera-ocr-api
uv run sera-ocr-worker
uv run sera-ocr-training-worker
uv run sera-ocr-evaluation-worker
```

For UI-only local development, `uv run python main.py` is an equivalent API
entry point. The browser interface is available as soon as the API starts;
the OCR worker and local model artifacts are only required when running OCR.
Development mode watches Python, HTML, JavaScript, and CSS files and reloads
the API automatically after changes. Refresh the browser to see UI changes;
no manual server restart is needed.

Open `http://localhost:8000` for the landing page. Use `/inference` to run OCR and `/fine-tuning` to submit training jobs. In development, the configured API key is filled automatically. This API-key identity boundary is for controlled development; production must replace it with approved enterprise identity before broader access.

After OCR completes, choose **Open Annotation Studio**. Annotators can correct text and regions, save immutable revisions, and submit them. A different reviewer identity uses the review queue to approve or reject the exact submitted revision.

Open `http://localhost:8000/datasets` as an `AI_ENGINEER` or `ADMINISTRATOR` to create detection, recognition, or combined datasets from approved OCR-transcription revisions. Validation checks source artifacts and labels, assigns deterministic document-grouped splits, and publication freezes a hashed lineage manifest plus PaddleOCR ZIP export.

Open `http://localhost:8000/training` to submit jobs from published dataset versions. Training executes only in the separate training worker. Install the pinned training dependency group and an approved official PaddleOCR checkout/checkpoint catalog first; see [TRAINING_GUIDE.md](TRAINING_GUIDE.md).

Open `http://localhost:8000/registry` to register immutable training candidates, queue held-out baseline comparisons, inspect persisted evidence, and make administrator decisions. Phase 5 approval does not activate production models. See [MODEL_REGISTRY_GUIDE.md](MODEL_REGISTRY_GUIDE.md).

## Tests

Operational probes are `/live` and `/ready`; Prometheus-format metrics are exposed at `/metrics`. Production mode requires authentication, a strong API key, and explicit trusted hosts. Review `OPERATIONS_RUNBOOK.md`, `THREAT_MODEL.md`, `SECURITY_SCAN_REPORT.md`, and `ROLLBACK_GUIDE.md` before production promotion.

```powershell
uv run pytest tests
```

Run the real local-model smoke test explicitly:

```powershell
$env:SERA_RUN_REAL_OCR='1'
$env:SERA_TEST_DETECTOR_PATH='C:\approved-models\PP-OCRv6_medium_det'
$env:SERA_TEST_RECOGNIZER_PATH='C:\approved-models\PP-OCRv6_medium_rec'
uv run pytest tests/test_regression.py::test_real_ppocrv6_smoke_is_opt_in
```

The original `main.py` hello-world and `test_ocr.py` experiment remain unchanged.

See [ARCHITECTURE.md](ARCHITECTURE.md), [API_DOCUMENTATION.md](API_DOCUMENTATION.md), [DEVELOPMENT_STATUS.md](DEVELOPMENT_STATUS.md), and [TEST_RESULTS.md](TEST_RESULTS.md).
