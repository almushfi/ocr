# Training Center Guide

## Runtime preparation

Training is intentionally disabled until an administrator installs a pinned official PaddleOCR training checkout and approved PP-OCRv6 assets. Install dependencies with `uv sync --group training --group dev`. Set `SERA_TRAINING_RUNTIME_ROOT` to the official checkout containing `tools/train.py` and `tools/export_model.py`.

Configure `SERA_TRAINING_ASSETS` as JSON. Each key is an approved logical asset name with `training_type` (`DETECTION` or `RECOGNITION`), `architecture`, and paths plus SHA-256 values for `config`, `checkpoint`, and `dictionary`. Relative paths resolve under the configured runtime root. Users never supply filesystem paths or commands.

Example shape:

```json
{"ppocrv6-medium-rec":{"training_type":"RECOGNITION","architecture":"PP-OCRv6","config":"configs/rec/official.yml","config_sha256":"...","checkpoint":"pretrained/base.pdparams","checkpoint_sha256":"...","dictionary":"ppocr/utils/ppocr_keys_v1.txt","dictionary_sha256":"..."}}
```

Use only configs and checkpoints acquired through the approved internal process. The platform verifies hashes and does not download or deserialize user uploads.

## Operation

Run migrations, API, OCR worker, and training worker separately:

```powershell
uv run alembic upgrade head
uv run sera-ocr-api
uv run sera-ocr-training-worker
```

Publish a compatible dataset in Phase 3, then submit through `/training` or `POST /api/v1/training/jobs` with an `Idempotency-Key`. Recognition, detection, and coordinated combined requests are supported. Default concurrency is one. Increase it only after resource benchmarking.

Jobs progress through `QUEUED`, `VALIDATING`, `RUNNING`, and a terminal state. Cancellation moves active work through `CANCEL_REQUESTED`; the worker terminates the child process safely. Worker lease expiry marks active jobs `INTERRUPTED`. Resume requires a checkpoint whose training type, base asset, and dataset version match the original job.

Training weights (`.pdparams`, optional optimizer state) remain distinct from exported inference artifacts. Completed exports are immutable `UNEVALUATED` candidates. They cannot affect production until future evaluation and approval phases.

## Preflight and troubleshooting

Preflight verifies the published dataset hash, official scripts, config/checkpoint/dictionary hashes, requested device, Paddle CUDA capability for GPU, free disk, and output permissions. Failures persist as `FAILED` with `PREFLIGHT_FAILED`. Poll `/logs` for sanitized evidence; secrets matching common key/token/password patterns are redacted and lines are bounded.

The real training smoke test must use approved small data, configs, checkpoint, and compatible hardware. If any are unavailable, report the integration gate as blocked rather than substituting a mock result.
