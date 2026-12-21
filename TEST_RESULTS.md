# Test Results

## Phase 7

- Full suite: 60 passed, 1 skipped (approved local PP-OCRv6 artifacts not configured).
- Focused hardening/security suite: 25 passed.
- Dependency audit after remediation: no known vulnerabilities found.
- SQLite migration rehearsal, Compose validation, Kubernetes structural validation, and backup script syntax validation passed.
- Docker image scan and real infrastructure drills are environment-blocked; see `PHASE_7_REPORT.md`.

Execution date: 2026-12-21 (Asia/Jakarta)

## Phase 5

Final routine verification: 45 passed, 1 opt-in real OCR test skipped (25 passed in preserved group A, 15 passed plus 1 skipped in preserved group B, and 5 passed in Phase 5). Focused tests independently check edit distance, CER/WER/exact/NED aggregation, character substitutions, convex polygon IoU, detection matching, operational aggregation, immutable candidate registration, fair evaluation evidence, configurable gate pass/fail, role denial, and approval blocking.

Alembic upgrade through `20261221_0005`, zero metadata drift, downgrade to base, and PostgreSQL offline DDL generation passed. Real candidate evaluation is blocked because the active environment still lacks Paddle/PaddleOCR and approved real training outputs; no accuracy or operational result is fabricated.

## Phase 4

Final routine run: 40 passed, 1 opt-in real OCR test skipped. Three new tests cover role denial, published-dataset and approved-asset submission, idempotency, atomic claim, persisted metrics/logs/checkpoints, deterministic candidate export, queued cancellation, incompatible/compatible resume, expired-lease recovery, and persisted preflight failure.

Alembic upgrade through `20261221_0004`, metadata drift check, downgrade to base, and PostgreSQL offline DDL generation passed. The real small-training/export/load gate is blocked: Paddle and PaddleOCR are not installed in the active interpreter, `training/PaddleOCR` is absent, and no approved training asset catalog/checkpoint exists. No training result was fabricated.

## Phase 3

Final routine run: 37 passed, 1 opt-in real OCR test skipped. New coverage verifies role enforcement, approved revision snapshots, combined detection/recognition samples, deterministic document-grouped splitting without leakage, actual-tab PaddleOCR labels, manifest/export publication, and post-publication mutation rejection. Focused Phase 2/3 run: 6 passed.

Alembic upgrade through `20261221_0003`, metadata drift check, downgrade to base, and PostgreSQL offline DDL generation passed. Live PostgreSQL remains unavailable locally.

## Phase 2

Final routine run: 35 passed, 1 opt-in real OCR test skipped. New tests cover canonical/display round trips for four rotations and multiple sizes, polygon bounds, crop geometry/hashes, creation/revision, missing/removed regions, stale conflicts, submission, self-review denial, independent reviewer approval, rejection/revision, superseding, owner and role denial, audit records, immutable OCR/revision updates, protected crops, and business-field exclusion from training eligibility.

Alembic upgrade through `20261221_0002`, metadata drift check, and downgrade to base passed on a disposable database. Live PostgreSQL remains unavailable locally.

## Automated suite

Final routine run: 21 passed, 1 skipped (real OCR opt-in). Covered:

- bearer authentication and user ownership isolation;
- safe upload validation, byte/pixel limits, corrupt input, filename containment;
- multi-page PDF rendering;
- storage traversal and overwrite protection;
- model artifact integrity checks;
- immutable model installation and checksum verification;
- preprocessing validation and disabled-device rejection;
- explicit model paths and Paddle result normalization;
- persistent upload/job/history/preview workflow using a controlled fake engine;
- same-document comparison job submission;
- original-result immutability policy registration;
- preservation of the original entry point.

The opt-in real PP-OCRv6 Medium test was then run separately with existing explicit local detector/recognizer paths: 1 passed in 57.79 seconds and recognized at least 20 regions.

## Migration checks

- Alembic upgrade to `20261221_0001`: passed on disposable SQLite.
- Alembic downgrade to base: passed on disposable SQLite.
- PostgreSQL execution: blocked because Docker Desktop/PostgreSQL was not running.
- PostgreSQL offline SQL generation: passed using the PostgreSQL dialect with transactional DDL.
- Alembic metadata drift check: passed with no new upgrade operations detected.

## Regression

- `python main.py`: preserved by test and final command verification.
- Original `test_ocr.py`: source unchanged; Phase 0 real inference behavior is covered by the new explicit-path adapter smoke test.
- No production OCR text appeared in application test logs.

Warnings are limited to a Starlette/AnyIO deprecation, a FastAPI 422 constant deprecation, and Paddle's missing optional ccache notice.
