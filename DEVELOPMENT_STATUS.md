# Development Status

Phase 7 production-hardening code and documentation are implemented. Full regression passes; image scanning, real PostgreSQL restore, real PP-OCRv6 upload-to-rollback, and training benchmarks remain release-environment gates documented in `PHASE_7_REPORT.md`.

## Completed

- Phase 0 repository audit and approved plan.
- Phase 1 inference dependency lock and modular package structure.
- Explicit local PP-OCRv6 detector/recognizer validation and bounded caching.
- Safe image and multi-page PDF ingestion with canonical page rendering.
- PostgreSQL-oriented schema and Alembic migration.
- Persistent OCR job queue with separate worker execution.
- Immutable original OCR results and regions.
- Authenticated, owner-scoped document history and previews.
- OCR playground with model/device/preprocessing selection, boxes, confidence, latency, page navigation, JSON/TXT download, and same-document model comparison.
- Automated unit/API/security tests and real local-model smoke test.
- Phase 2 Annotation Studio, immutable revisions, correction and review history, crop provenance, and audit events.
- Canonical-coordinate region/text editing, missing/deleted/resized regions, low-confidence highlighting, zoom, navigation, and undo/redo.
- DRAFT/SUBMITTED/APPROVED/REJECTED/SUPERSEDED lifecycle with optimistic concurrency and self-review prevention.
- Persisted annotator/reviewer roles and explicit OCR-transcription versus business-field purposes.
- Phase 3 dataset catalog, approved-revision snapshots, integrity checks, statistics, activity history, seeded source-document-grouped splits, deterministic PaddleOCR exports, hashed lineage manifests, and immutable publication.
- Phase 4 persistent Training Center with approved-asset preflight, strict job states, idempotency, leases/heartbeats, restart recovery, default concurrency one, cancellation, compatible resume, metrics/log monitoring, immutable checkpoints, inference export, and unevaluated candidates.
- Phase 5 held-out evaluation with CER/WER/exact/NED/character analysis, polygon IoU precision/recall/Hmean, measured operational summaries, mandatory configurable gates, immutable evidence, and administrator decisions.
- Immutable model registry versions with artifact checksums, training/dataset lineage, software environment, lifecycle enforcement, and no production activation path.

## Known limitations

- Development bearer-key identity and configured role mapping must be replaced before production use.
- PostgreSQL migration execution was not validated locally because neither PostgreSQL nor the Docker daemon was available. Upgrade/downgrade passed on a disposable SQL database and offline PostgreSQL DDL generation passed.
- A worker terminated mid-job leaves the job RUNNING; generic training/job lease recovery is planned for Phase 4.
- GPU execution was not validated because installed PaddlePaddle is CPU-only.
- The playground comparison is side-by-side text/metric output, not a geometric diff visualization.
- The current administrative setup command installs approved local artifacts but does not contact an external repository. An approved internal artifact source/checksum catalog is required before implementing download.
- Full roles, retention execution, antivirus scanning, and object storage are not part of Phase 1.
- Role administration, assignment queues, workload balancing, and enterprise directory synchronization are not implemented.
- The browser currently creates and resizes rectangles; APIs and storage accept arbitrary polygons, but vertex dragging is not exposed.
- A failed transaction can leave unreferenced crop objects for a future storage cleanup job.
- Near-duplicate detection is limited to exact hashes; object-storage replication, signing keys, and retention enforcement remain deployment work.
- Real PP-OCRv6 training/export/load validation is blocked because this environment has no Paddle runtime, official PaddleOCR training checkout, approved training configs/checkpoints, or supported training hardware.
- Real baseline/candidate evaluation remains blocked by the same absent Paddle runtime and real candidate artifacts; routine evaluation orchestration uses controlled test doubles while metric fixtures are independently checked.

Phase 5 is implemented and awaiting review. Phase 6 has not started.
