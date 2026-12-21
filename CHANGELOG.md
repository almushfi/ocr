# Changelog

## Phase 7 — Production Hardening (2026-12-21)

- Added probes, metrics, request correlation, sanitized logs, security headers, trusted hosts, graceful shutdown, and security fuzz/cache tests.
- Remediated audited dependency vulnerabilities and regenerated the lockfile.
- Added non-root container/Compose/AKS manifests, backup tooling, threat model, security report, and operations/rollback runbooks.

## 0.5.0 — Phase 5 Evaluation & Registry (2026-12-21)

### Added

- Persistent held-out evaluation jobs, immutable result evidence and gate decisions.
- CER, WER, exact match, recognition accuracy, normalized edit distance, character errors, polygon IoU, precision, recall, Hmean, latency percentiles, throughput, resource fields, and artifact size.
- Mandatory configurable gates and baseline/candidate methodology/hardware/preprocessing capture.
- Immutable registry models/versions, non-overwriting artifact copies, checksums, complete lineage, constrained lifecycle, administrator approval/rejection, and archival.
- Evaluation worker, APIs, registry UI, migration, metric fixtures, orchestration tests, and registry guide.

### Preserved

- Approved versions are not active; production pipelines remain unchanged until Phase 6.

## 0.4.0 — Phase 4 Training Center (2026-12-21)

### Added

- Persistent training jobs, immutable events/checkpoints/candidates, and Phase 4 migration.
- Approved official-asset catalog, published-dataset preflight, environment capture, device/disk/runtime/hash checks, and pinned training dependency group.
- Strict states, idempotent coordinated submission, concurrency one, leases, heartbeats, interruption recovery, safe cancellation, and compatible resume.
- Separate worker with `shell=False` argument-list execution, bounded redacted logs, progress metrics, inference export validation, and unevaluated candidate packaging.
- Training APIs, Training Center UI, tests, and operational guide.

### Preserved

- Production model selection is unchanged; candidates cannot be approved or deployed in Phase 4.

## 0.3.0 — Phase 3 Dataset Management (2026-12-21)

### Added

- Detection, recognition, and combined catalog with append-only version samples and activity history.
- Approved OCR-transcription eligibility, artifact/hash/encoding/polygon validation, duplicate reports, and character statistics.
- Seeded document-grouped splits, deterministic PaddleOCR exports with actual tabs, hashed lineage manifests, and publication immutability.
- Dataset APIs, management UI, Alembic migration, and regression tests.

### Preserved

- Phase 1 OCR and Phase 2 annotation contracts, workflows, and immutable source records.

## 0.2.0 — Phase 2 Annotation Studio (2026-12-21)

### Added

- Canonical-coordinate Annotation Studio with synchronized SVG/text editing, zoom, navigation, region creation/resizing/deletion, statuses, low-confidence display, and undo/redo.
- Immutable revision snapshots, protected crop hashes, review records, lifecycle transitions, optimistic concurrency, and audit events.
- Persisted annotator/reviewer roles with self-review prevention.
- Annotation, review queue, crop, submit, approve, and reject APIs.
- Coordinate, crop, lifecycle, permission, provenance, and immutability tests.

### Preserved

- Phase 1 APIs, OCR worker, document history, local model loading, and original scripts.

## 0.1.0 — Phase 1 OCR Foundation (2026-12-21)

### Added

- FastAPI application, versioned OCR/document APIs, and enterprise-style playground shell.
- SQLAlchemy persistence model and additive Alembic migration.
- Persistent OCR worker queue and normalized immutable results.
- Explicit offline PP-OCRv6 adapter, artifact validation, engine cache, and local model installation command.
- Safe image/PDF validation, canonical rendering, contained local storage, authentication, ownership checks, and audit records.
- Document history, page previews, result downloads, and same-document model comparison.
- Automated regression, integration, and security-focused tests.

### Preserved

- Existing `main.py`, `test_ocr.py`, sample document, and existing generated outputs.

### Security

- Added bounded uploads, content decoding, path traversal protection, constant-time API-key comparison, owner-scoped records, and sanitized worker errors/logs.
# Phase 6 — 2026-12-21

- Added immutable combined pipeline revisions, deployment targets, audited activation and restart-safe rollback.
- Added load/smoke/integrity gates, optimistic concurrency, safe worker revision observation, and exact inference lineage.
- Added review sampling, persisted operational dashboard, deployment API/console, migration, tests, and operator guide.

