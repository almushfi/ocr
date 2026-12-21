# SERA_OCR Incremental Implementation Plan

## Planning principles

- Complete and validate one phase at a time; do not start the next phase without approval.
- Preserve the working PP-OCRv6 experiment until an adapter-backed replacement has verified parity.
- Prefer additive schema and API evolution. There are no existing HTTP/database contracts, but stable versioned contracts should begin immediately.
- Separate inference runtime dependencies from optional training dependencies where practical.
- Treat privacy, provenance, immutability, reproducibility, and auditability as data-model concerns, not late hardening tasks.
- Never activate a model as a side effect of training or registration.

## Phase 0 — Audit and planning (this delivery)

Deliverables:

- `CURRENT_STATE_AUDIT.md`: inventory, runtime, feature gaps, security findings.
- `ARCHITECTURE_ANALYSIS.md`: current/target design and proposed additive database model.
- `IMPLEMENTATION_PLAN.md`: gated implementation sequence and acceptance strategy.
- `REGRESSION_BASELINE.md`: executed checks, existing failures, and Phase 1 regression contract.

No production code or dependencies are changed. Approval gate: confirm target architecture, identity integration direction, local/object storage choice for initial deployment, and permission to establish the initial committed/reproducible baseline.

## Phase 1 — OCR foundation and document history

### Work packages

1. Pin verified inference and development dependencies in `pyproject.toml`/`uv.lock`; document CPU/GPU variants and Paddle compatibility.
2. Introduce configuration with environment-driven PostgreSQL and storage/model roots; validate at startup without exposing secrets.
3. Create FastAPI/application/domain/persistence/storage package boundaries and additive Alembic migrations for users (or identity subjects), documents/pages, OCR jobs/results/regions, model pipeline identity, and audit records.
4. Implement a typed PaddleOCR adapter using explicit local detector/recognizer paths, artifact checks, bounded engine caching, and no download fallback.
5. Add safe image/PDF validation and page rendering with configurable limits.
6. Implement asynchronous/persistent OCR job handling appropriate to expected workload; do not hold request handlers open for heavy processing.
7. Add `/api/v1` OCR/document endpoints, document history, immutable original results, and a Vanilla JS/Jinja playground using real data.
8. Add an explicit administrative model setup command separate from inference.
9. Add unit/integration/security tests and the opt-in real PP-OCRv6 smoke test.

### Gate

Existing smoke behavior remains available; clean setup is reproducible; offline inference works with explicit artifacts; originals are immutable; document history persists; upload/path tests pass; PostgreSQL migrations are verified up/down against disposable test data; no sensitive OCR text enters logs.

## Phase 2 — Human-in-the-loop annotation

### Work packages

- Add annotation heads, immutable revisions/regions, reviews, transition policies, and audit events.
- Build canonical page-coordinate conversion utilities with property/unit tests for zoom, resize, rotation, and page rendering transforms.
- Implement Annotation Studio selection synchronization, region create/edit/delete, transcription edits, ignore/illegible flags, low-confidence highlighting, and client-side undo/redo of unsaved changes.
- Add optimistic concurrency to prevent silent reviewer/annotator overwrite.
- Enforce DRAFT -> SUBMITTED -> APPROVED/REJECTED and SUPERSEDED behavior with separate permissions.
- Generate crops through validated server-side canonical coordinates and record hashes/provenance.

### Gate

Original predictions remain unchanged; correction history and reviewer identity are traceable; only approved transcription revisions are eligible downstream; coordinate/crop tests pass across supported transforms; RBAC and unauthorized-access tests pass.

## Phase 3 — Dataset management

### Work packages

- Add dataset/version/sample/split/event entities and catalog UI/API.
- Select only approved transcription revisions; enforce type compatibility.
- Validate image/label integrity, hashes, polygon bounds, encodings, character distribution, and duplicate/near-duplicate policy.
- Implement grouped deterministic splitting using source lineage and configurable seed/ratios.
- Export official-version-verified PaddleOCR detection/recognition formats with actual tab delimiters.
- Produce signed/hashed manifests with all required lineage; freeze publication transactionally.

### Gate

Re-running a version build with the same inputs/seed is reproducible; related samples do not cross splits; formats pass parsers from the pinned official training implementation; published records/artifacts are immutable; corruption and duplicate tests pass.

## Phase 4 — Fine-tuning and Training Center

### Work packages

- Pin a separate compatible training dependency group and vendor/reference official PP-OCRv6 configs without inventing architectures.
- Implement preflight validation for runtime, checkpoint, dataset, dictionary/architecture, disk, permissions, and requested device resources.
- Add persistent training jobs/events/checkpoints with strict state transitions, idempotency, lease/heartbeat/recovery, default concurrency one, and redacted bounded logs.
- Implement a separate worker and controlled argument-list subprocess execution; no user-authored shell strings.
- Add safe cancel, compatible resume, monitoring, and exact environment/config capture.
- Export and validate inference artifacts; register immutable candidate versions only.

### Gate

State, lease, duplicate-execution, cancellation, restart recovery, and failure tests pass. A real small training/export/load smoke test succeeds on supported hardware. If suitable hardware/runtime is unavailable, the integration gate remains explicitly blocked rather than mocked away.

## Phase 5 — Evaluation and model registry

### Work packages

- Implement evaluation jobs using identical immutable held-out data, preprocessing, hardware identity, and methodology for baseline/candidate.
- Add CER, WER, exact match, normalized edit distance, character analysis, detection metrics, and measured operational metrics with documented aggregation.
- Add optional document/field metrics only where verified labels exist.
- Implement configurable gates and persist decisions/evidence.
- Add immutable model version/artifact registry, checksums, lineage, lifecycle, approval/rejection permissions, and UI/API.

### Gate

Metric tests use independently checked fixtures; repeated evaluation is reproducible within documented runtime tolerances; no confidence-as-accuracy reporting; unevaluated/rejected models cannot be approved or activated; artifacts cannot be overwritten.

## Phase 6 — Deployment, rollback, and continuous improvement

### Work packages

- Add exact combined pipeline revisions, deployment targets/history, approval evidence, artifact verification, load/smoke/atomic activation, and failure recording.
- Implement per-worker revision observation and safe engine swap only after successful load; bound old-engine lifetime and memory.
- Implement restart-safe rollback to an approved available revision with actor/reason and exact detector/recognizer restoration.
- Persist the exact deployment/model pipeline on every inference job.
- Add review candidate policies for low confidence, missing regions, repeated correction, validation failure, disagreement, and random high-confidence sampling.
- Build dashboards solely from persisted operational/evaluation data.

### Gate

Concurrency and multi-worker activation tests show a failed candidate never replaces production; in-flight requests remain safe; rollback survives restart; review sampling is auditable; no training or activation occurs automatically from individual corrections.

## Phase 7 — Hardening and deployment readiness

### Work packages

- Threat modeling, dependency/container scanning, authorization and file/path fuzzing, privacy/log review.
- Performance/load/model-cache tests and training resource benchmarks.
- Migration rehearsal, PostgreSQL backup/restore, storage backup, disaster recovery, and deployment/model rollback drills.
- Multi-stage non-root Docker image(s), local Compose where useful, and AKS-compatible manifests/configuration without operators.
- Health/readiness/metrics, graceful shutdown, operational runbooks, and full documentation set.

### Gate

End-to-end upload-to-rollback succeeds using real components; offline startup/inference is verified; restore and rollback drills are documented; no known critical security issue remains; full regression suite passes or pre-existing exceptions are explicitly approved.

## Cross-phase test strategy

- Unit: domain transitions, validation, coordinate math, metrics, manifests, gates.
- Integration: PostgreSQL constraints/transactions, storage, Paddle adapter, workers, migrations.
- API/security: schema contracts, authentication/RBAC, upload abuse, path traversal, unauthorized object access.
- Browser: key annotation transforms and sensitive confirmation flows with minimal tooling selected during the relevant phase.
- Real-runtime smoke: local PP-OCRv6 inference every compatible release; small training/export/load when training runtime/hardware permits.
- Regression: preserve the Phase 0 sample contract while avoiding assertions on unstable incidental floats/pixels.

## Documentation delivery by phase

Phase 1 establishes `README.md`, `ARCHITECTURE.md`, `DEVELOPMENT_STATUS.md`, `API_DOCUMENTATION.md`, `TEST_RESULTS.md`, and `CHANGELOG.md`. Later phases add/update `DATASET_FORMAT.md`, `TRAINING_GUIDE.md`, `MODEL_REGISTRY_GUIDE.md`, `DEPLOYMENT_GUIDE.md`, and `ROLLBACK_GUIDE.md` when their corresponding real functionality exists.

## Decisions needed before Phase 1

1. Identity source: existing enterprise OIDC/proxy identity, or a temporary local identity implementation for development. No identity mechanism currently exists to reuse.
2. Initial artifact storage: local persistent filesystem only, or an already approved internal object store interface/implementation.
3. PostgreSQL availability and supported version for local development/test/production targets.
4. Whether the KTP-like sample is authorized as a development fixture; otherwise replace it with approved synthetic data before committing.
5. Approved location and acquisition process for PP-OCRv6 Tiny/Small/Medium inference and training artifacts.

No Phase 1 work should begin until this Phase 0 plan is reviewed and approved.
