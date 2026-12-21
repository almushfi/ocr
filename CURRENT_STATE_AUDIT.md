# SERA_OCR Current State Audit

Audit date: 2026-12-21 (Asia/Jakarta)  
Scope: Phase 0 only; no production implementation was added.

## Executive summary

SERA_OCR is currently an uncommitted proof of concept rather than an application. It can execute PP-OCRv6 Medium detection and recognition against one local image on CPU, but it has no FastAPI service, persistence, frontend, authentication, background jobs, dataset workflow, training workflow, evaluation, model registry, deployment controls, migrations, or automated test suite.

The repository should be evolved incrementally. The existing `test_ocr.py` experiment and its output establish useful PaddleOCR API and result-shape evidence, but they should not become the production boundary directly.

## Audit scope and method

All repository files were inventoried and all readable source, configuration, documentation, lock, test, and generated JSON files were inspected. There are no `AGENTS.md`, architecture documents, migrations, Docker files, CI configuration, templates, static assets, or additional README files. Git has no commits and every visible project file is untracked.

Commands used included `rg --files`, `git status --short`, `git log`, direct file inspection, runtime version checks, `main.py`, pytest discovery, and the standalone OCR script. No external services were contacted intentionally. The OCR script used already cached PaddleX model files.

## Repository inventory

| Path | Purpose | Assessment |
|---|---|---|
| `.gitignore` | Ignores Python build products and `.venv` | Minimal; generated OCR outputs, local data, secrets, and model artifacts are not covered |
| `.python-version` | Selects Python 3.12 | Matches requested runtime |
| `README.md` | Project documentation | Empty |
| `pyproject.toml` | Project metadata | Declares Python >=3.12 but no dependencies |
| `uv.lock` | Dependency lock | Contains only the local project; it does not reproduce the working OCR environment |
| `main.py` | Console entry point | Prints a hello-world message only |
| `test_ocr.py` | Standalone OCR experiment | Executes at import time; not an automated test; fixed input/output paths; permits PaddleX cache behavior |
| `document.jpg` | OCR sample | KTP-like image containing personal-data-shaped content; unsuitable for logs or an unrestricted fixture set |
| `output/document_res.json` | Generated OCR result | 28 detected/recognized regions with polygons, text, and confidence scores |
| `output/document_ocr_res_img.jpg` | Generated visualization | Bounding-box visualization from the smoke script |

## Existing feature inventory

### Working capability

- CPU inference through `PaddleOCR(ocr_version="PP-OCRv6")`.
- PP-OCRv6 Medium detection and recognition artifacts are present in the current user's PaddleX cache.
- Orientation classification, document unwarping, and text-line orientation are disabled in the experiment.
- A single image can be processed and results can be printed and saved as JSON and an annotated image.
- Current output includes canonical-looking pixel polygons, recognized text, per-region confidence, and model settings.

### Not present

- HTTP/API layer, schemas, error handling, pagination, or WebSocket support.
- Application services or an OCR adapter abstraction.
- PDF or multi-page handling, upload validation, previews, model selection, comparisons, or downloads.
- PostgreSQL, SQLAlchemy, Alembic, database configuration, schemas, or persistence.
- Document history, immutable predictions, annotations, reviews, or audit logs.
- Dataset creation, validation, versioning, splitting, lineage, publication, or export.
- Training worker, persistent jobs, leases, cancellation, checkpoints, or recovery.
- Evaluation metrics, registry, approvals, deployment, activation, or rollback.
- Dashboard, Jinja templates, HTML/CSS/JavaScript, or accessibility behavior.
- Authentication, authorization, RBAC, retention, or governance controls.
- Docker/Compose, AKS manifests, observability, CI, backup, or recovery procedures.
- Automated unit, integration, security, or regression tests.

## Runtime and dependency assessment

Observed from `.venv`:

| Component | Observed | Assessment |
|---|---:|---|
| Python | 3.12.12 | Compatible with requested Python 3.12 |
| uv | 0.9.22 | Available, but the lock file does not describe the installed environment |
| PaddleOCR | 3.8.0 | Newer than requested 3.7; supports the exercised PP-OCRv6 API |
| PaddleX | 3.8.0 | Present and supplies model orchestration/cache behavior |
| PaddlePaddle | 3.2.0 | CPU build; PP-OCRv6 smoke inference succeeds |
| Pydantic | 2.14.4 | Installed transitively; not declared |
| Pillow | 13.0.0 | Installed; not declared |
| FastAPI / SQLAlchemy / Alembic / psycopg | Not installed | Required before application and persistence work |
| pytest | Not installed | No automated baseline can be collected yet |
| Jinja2 | Not installed | Needed only if the selected frontend pattern uses it |
| PyMuPDF | Not installed | Needed for planned PDF support |
| OpenCV package metadata | Not found | Paddle packages may expose related functionality, but an explicit supported dependency must be selected and verified |

The `.venv` has no `pip` module. Package inspection therefore used Python package metadata. `uv pip list` was blocked by access to the user-level uv cache; this is an environment constraint, not an application test failure.

The current PP-OCRv6 artifacts live under a user cache outside the repository (`.paddlex/official_models`). That proves local cached inference, not controlled offline model management. The script does not provide explicit local detection/recognition model directories and may download models when the cache is absent. Phase 1 must replace this ambiguity with configured, validated model paths and an explicit setup command.

## Existing integration and data-flow map

`document.jpg` -> `test_ocr.py` -> PaddleOCR/PaddleX -> cached PP-OCRv6 Medium detection and recognition -> console + `output/*.json|jpg`

There are no service, database, user, or external API integrations. There is no separation between experiment orchestration and inference logic.

## Security and governance findings

- The sample and result contain KTP-like identity data. OCR text is printed to the console, which would violate the requested logging policy in production.
- There is no upload/content validation, size/page/resolution limit, path containment, authorization, or retention policy.
- Generated results and source documents are untracked but not ignored, increasing accidental-commit risk.
- No secrets are present in inspected files, and there are no configured external AI calls.
- Model provenance, checksums, allowed formats, and trust policy are absent.

## Immediate gaps and priorities

1. Establish reproducible dependencies and automated tests without changing OCR behavior.
2. Define configuration, storage boundaries, and explicit offline model paths.
3. Add the modular application skeleton and persistence through additive migrations.
4. Preserve original predictions separately from human annotation revisions from the first schema version.
5. Add authentication/RBAC before approval, publication, training, or deployment operations become reachable.
6. Keep training in a separately launchable worker process with PostgreSQL-backed jobs.

## Phase 0 conclusion

PostgreSQL, authentication, an application OCR service, and controlled local model management do not exist. A PP-OCRv6 CPU experiment does exist and passed on the audit machine. The proposed platform is feasible as an incremental modular monolith, but the present repository provides almost none of the required production foundations.
