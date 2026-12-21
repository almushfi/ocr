# SERA_OCR Architecture Analysis

## Current architecture

The current architecture is a single procedural experiment. `test_ocr.py` constructs PaddleOCR, processes a fixed image, and directly prints and writes library-specific result objects. `main.py` is unrelated hello-world code. No stable application boundary or persistence boundary exists.

This creates the following coupling:

- Library construction, model discovery, inference, presentation, and file output occur in one script.
- Input and output locations are fixed relative paths.
- The PaddleOCR result structure is implicitly the public data model.
- Model identity is an OCR version selector rather than an immutable registered artifact revision.
- Execution depends on per-user cache state that is not captured in `pyproject.toml` or `uv.lock`.

## Target modular monolith

Use one codebase with separately launchable API and worker processes. Modules should communicate through typed application services and persisted identifiers, not imports of route handlers or mutable global state.

```text
Browser (HTML/CSS/JS)
        |
FastAPI routes + WebSocket status
        |
Application services and authorization policies
   |        |         |          |          |
 OCR   Annotation   Dataset   Training   Evaluation/Registry/Deployment
   |        |         |          |          |
OCR adapter      Storage service |     Model loader/activation service
   |                    PostgreSQL       |
Local immutable model artifacts   Local/configurable object storage
                          |
                Separate training/evaluation worker
```

Suggested package boundaries for Phase 1 onward (names may be adjusted before implementation):

- `sera_ocr/api`: versioned routes, web routes, request/response schemas, error mapping.
- `sera_ocr/application`: use cases and transaction orchestration.
- `sera_ocr/domain`: lifecycle enums, transition policies, domain validation.
- `sera_ocr/ocr`: PaddleOCR adapter, artifact validation, preprocessing, typed results.
- `sera_ocr/persistence`: SQLAlchemy mappings, repositories, unit of work.
- `sera_ocr/storage`: safe document, crop, export, checkpoint, and model artifact access.
- `sera_ocr/workers`: persistent job claiming, leases, heartbeats, controlled subprocess execution.
- `sera_ocr/web`: Jinja templates and static Vanilla JavaScript/CSS if confirmed.
- `alembic`: additive database revisions.
- `tests`: unit, integration, regression, security, and optional real-runtime smoke markers.

## Core design decisions proposed for approval

1. **PostgreSQL is the source of workflow truth.** Large binaries remain in configured storage; the database stores stable URIs, hashes, sizes, and metadata.
2. **Predictions are immutable.** An OCR result and its regions are append-only records tied to the exact pipeline revision. Corrections live in versioned annotation revisions.
3. **Coordinates are canonical.** Store page-space polygons against immutable source dimensions and rotation metadata. Browser transforms never alter stored coordinates implicitly.
4. **Artifacts are content-verified and versioned.** Dataset exports and model versions use immutable directories plus SHA-256 manifests. Published versions are never updated in place.
5. **Jobs are persistent state machines.** Training and evaluation run outside API request processes. PostgreSQL row locking, ownership, lease expiry, heartbeat, attempt identity, and idempotency constraints prevent duplicate execution.
6. **Activation is persisted and atomic.** A deployment revision points to an exact detection/recognition pipeline. Load and smoke-test first; then atomically update the active target. API workers observe a persisted revision and swap only a fully loaded engine.
7. **Permissions are enforced in services as well as routes.** Proposed capabilities separate view, annotate, review, dataset publish, train, evaluate, approve, deploy, and rollback.
8. **Offline is explicit.** Runtime inference accepts only configured local/internal artifact locations. Downloads are a separate administrative setup operation and never an inference fallback.

## Proposed database changes

There is no existing database, so Phase 1 should introduce an initial additive Alembic schema rather than a migration/replacement. Exact names remain subject to implementation review.

### Identity and audit

- `users`: external/stable subject identifier, display metadata, active flag, timestamps. Avoid locally storing credentials if an enterprise identity provider will be used.
- `roles`, `permissions`, `user_roles`, `role_permissions`: capability-based RBAC; seeded safely and idempotently.
- `audit_logs`: actor, action, resource type/id, request correlation id, timestamp, outcome, and non-sensitive structured metadata.

### Documents and OCR

- `documents`: immutable source hash, safe storage URI, media type, byte/page count, status, retention metadata, creator, timestamps.
- `document_pages`: document/page uniqueness, source dimensions, canonical rotation, rendered artifact URI/hash.
- `ocr_jobs`: lifecycle state, requested pipeline/device/preprocessing, timing, error code, creator.
- `ocr_results`: job/page/pipeline identity, immutable raw normalized result JSON, timing and aggregate confidence.
- `ocr_text_regions`: result-local order, polygon JSON/geometry representation, recognized text, confidence, ignored flags. Text is not used in ordinary logs.

### Annotation

- `annotations`: stable workspace per page/result with current lifecycle state and current revision reference.
- `annotation_revisions`: immutable revision number, parent revision, author, transcription-purpose marker, timestamps.
- `annotation_regions`: revision-owned polygons, transcription, source region reference, operation/type, illegible/ignored markers.
- `annotation_reviews`: decision, reviewer, reason, timestamp, reviewed revision. Unique constraints prevent duplicate final decisions for the same review action.

Only an APPROVED transcription revision is dataset-eligible. Business-field corrections require separate entities or an explicit label-purpose discriminator and must never silently become OCR ground truth.

### Dataset

- `datasets`: stable catalog identity and type (detection, recognition, combined).
- `dataset_versions`: monotonically unique version, lifecycle, split ratios/seed, manifest URI/hash, creator/publisher, timestamps.
- `dataset_samples`: version plus approved annotation revision/region, source-group key, image/label hashes and storage URIs.
- `dataset_split_members`: sample-to-split membership; unique membership per version. Split assignment is grouped by source document or stronger lineage group.
- `dataset_events`: append-only activity history.

Publication freezes the version transactionally. Uniqueness on `(dataset_id, version)` and content hashes supports immutability and duplicate detection.

### Training and evaluation

- `training_jobs`: validated config JSON, state, dataset/base model references, device request, idempotency key, owner/lease/heartbeat, attempts, timing, error metadata.
- `training_job_events`: ordered state/progress/log metadata with redaction and bounded payloads.
- `training_checkpoints`: immutable URI/hash, compatibility metadata, epoch/step, job reference.
- `evaluation_jobs`: candidate/baseline, held-out dataset version, preprocessing/hardware/method identity, state and leases.
- `evaluation_results`: scoped metric name/value/unit/aggregation plus detailed artifact URI; uniqueness prevents ambiguous duplicates.

State transitions should be centralized domain policies and guarded with optimistic locking or conditional updates.

### Registry and deployment

- `model_versions`: immutable semantic/version identity, type/architecture/base lineage, training job and dataset references, lifecycle, creator/approver.
- `model_artifacts`: version, artifact role, URI, size, SHA-256, format, required/runtime metadata.
- `model_evaluation_links` or explicit foreign keys: evidence used for approval and gate decision.
- `deployment_revisions`: deployment target, exact detector/recognizer/pipeline versions, action, status, actor, reason, smoke result, previous revision.
- `active_deployments`: one row per target with a unique target key and active revision foreign key.

The approval and activation transactions must enforce evaluated/approved states. Database constraints handle uniqueness and referential integrity; service rules handle valid lifecycle transitions.

### Cross-cutting schema rules

- UUID primary keys (or a consistently selected alternative), timezone-aware UTC timestamps, foreign keys, indexes for queues/history/search, and explicit unique constraints.
- `created_at` on immutable records; `updated_at` only on mutable workflow heads.
- No destructive migration or implicit table replacement. Every revision includes upgrade review and a practical rollback/data-backup note.
- PostgreSQL integration tests exercise constraints and concurrent job/deployment behavior; SQLite is not an adequate substitute for those tests.

## API compatibility strategy

There are no current HTTP contracts to preserve. New endpoints can begin under `/api/v1`, while the standalone experiment remains available until the Phase 1 adapter has parity. Use stable DTOs rather than returning PaddleOCR/PaddleX objects. Add pagination envelopes and machine-readable error codes from the first endpoint.

## Storage architecture

Define a storage interface with safe relative object keys and atomic writes. Initial local filesystem storage is acceptable when rooted at configured document, dataset, job, and model directories. Every resolved path must remain under its root. The same interface may later support approved internal object storage without changing application services.

Recommended separation:

- mutable workspace: uploads being validated, temporary renders, in-progress jobs;
- immutable content: accepted source documents, published dataset versions, registered model artifacts, deployment manifests;
- disposable derived content: previews and caches that can be rebuilt.

## Deployment topology

The modular monolith should produce at least two process commands from the same versioned image: API and worker. PostgreSQL is shared state; artifacts use persistent volumes or approved object storage. Default training concurrency is one. AKS readiness later requires health/readiness endpoints, graceful shutdown, non-root containers, secrets injection, persistent storage contracts, resource limits, and revision-aware model reload; Kubernetes operators are unnecessary.

## Principal architecture risks

- PaddleOCR/PaddlePaddle compatibility and official PP-OCRv6 training configuration availability must be validated against pinned packages before adapter/training implementation.
- CPU-only runtime cannot validate GPU checks, memory behavior, or realistic training throughput.
- OCR model loading is expensive; unbounded per-request or per-comparison instances can exhaust memory.
- Annotation coordinate transforms are regression-prone across render resolution, rotation, zoom, and PDF page boxes.
- Dataset leakage can occur through crops, duplicates, augmented variants, or related pages unless source-group lineage is mandatory.
- Multiple API replicas can serve different models unless deployment revision observation and safe reload are designed and tested.
- The repository lacks a committed baseline, making change attribution and rollback unreliable until the owner establishes one.
