# Architecture

## Phase 1 runtime

SERA OCR is a modular monolith with two independently launched processes:

```text
Browser -> FastAPI/API services -> PostgreSQL
              |                     |
              +-> local storage     +-> persistent OCR queue
                                            |
                                     OCR worker -> explicit local PP-OCRv6 artifacts
```

- `api`: versioned REST endpoints, authentication boundary, schemas, and web playground.
- `application`: upload validation, transaction orchestration, history queries, and job processing.
- `ocr`: artifact validation, typed results, explicit-path PaddleOCR adapter, and bounded engine cache.
- `persistence`: SQLAlchemy models and session configuration.
- `storage`: contained, atomic local filesystem operations.
- `workers`: persistent job claiming and OCR execution outside request handlers.
- `web`: Jinja page shell with Vanilla JavaScript/CSS.

## Data guarantees

Source documents are content-hashed and stored outside PostgreSQL. PDF pages are rendered once into canonical page images; image dimensions and page-space polygons are persisted. Original `ocr_results` and `ocr_text_regions` have no mutation API and ORM update/delete guards. Later corrections must use separate annotation revisions.

Every OCR job references one immutable model pipeline record containing explicit detector/recognizer paths and checksums. The worker validates artifacts before constructing PaddleOCR. There is no runtime download fallback.

## Annotation architecture

An `annotations` row is a mutable workflow head. Each save creates an immutable revision and region snapshot; reviews reference the exact revision reviewed. An optimistic `version` rejects stale writes with HTTP 409.

Polygons use canonical rendered-page pixels. SVG `viewBox` rendering and tested transforms keep persistence independent from zoom, resizing, and 0/90/180/270-degree rotation. Server-side polygon crops have immutable storage keys and SHA-256 provenance.

OCR transcription and business-field annotations have explicit purposes. Only current `APPROVED` `OCR_TRANSCRIPTION` revisions are eligible for future datasets. Lifecycle transitions are `DRAFT -> SUBMITTED -> APPROVED|REJECTED`; rejected work may be revised, while editing approved work creates a new draft and marks the older head `SUPERSEDED`.

## Job execution

API requests create `QUEUED` rows and return HTTP 202. The worker claims the oldest queued row; PostgreSQL uses `FOR UPDATE SKIP LOCKED` to avoid duplicate claims across workers. Results for all pages commit together. A processing exception rolls back partial results, records a sanitized failure, and does not log OCR text.

Phase 1 does not implement leases because OCR worker restart recovery is not an acceptance item until the training orchestration phase. A worker terminated while a job is RUNNING currently requires an operator to inspect/requeue it; this is a documented limitation.

## Security boundary

Uploads are identified by signatures/decoding rather than client MIME type, bounded by bytes/pages/pixels, and stored under generated keys. Storage rejects absolute paths and traversal. API resources are scoped to their creating identity. OCR text is returned only to authorized callers and is not included in application logs.

Development authentication uses a constant-time checked bearer key plus `X-SERA-User-ID`. Persisted roles are synchronized from configuration and enforced in routes and services. It is not production identity because a holder of the shared key can assert another configured subject.

## Database

Migration `20261221_0001` adds the OCR foundation. Migration `20261221_0002` adds roles, annotation heads, revisions, regions, and reviews. Documents and generated crops remain in configured storage.
# Phase 3 dataset boundary

Dataset versions snapshot only current approved `OCR_TRANSCRIPTION` revisions. Detection samples retain canonical page images and JSON polygons; recognition samples retain immutable crop artifacts and visible labels. Each sample records revision, optional region, document/page lineage, hashes, kind, and split. Source-document grouping is the leakage boundary. Validation precedes publication, which writes deterministic PaddleOCR and manifest artifacts and freezes the version.

# Phase 4 training boundary

The API persists jobs but never trains in request processes. A separate worker atomically claims one job by default, owns an expiring lease, performs preflight, executes official PaddleOCR scripts using argument arrays with no shell, persists bounded redacted logs and checkpoints, and packages inference artifacts as immutable `UNEVALUATED` candidates. Expired workers produce `INTERRUPTED` jobs; resumption requires a compatibility-matched checkpoint. Candidate evaluation, approval, registry lifecycle, and deployment remain outside Phase 4.

# Phase 5 evaluation and registry boundary

Training candidates are copied into non-overwriting registry version directories with checksum and complete training/dataset lineage. Evaluation jobs use only the published held-out `TEST` split and run baseline/candidate under one persisted methodology, preprocessing configuration, and hardware identity. Immutable result evidence supports configurable gates and an administrator decision. Registry states stop at `APPROVED`, `REJECTED`, or `ARCHIVED`; Phase 5 provides no activation path and does not mutate `ModelPipeline`.

