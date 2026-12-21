# API Documentation — Phases 1–3

Base path: `/api/v1`

Protected endpoints require:

```http
Authorization: Bearer <SERA_API_KEY>
X-SERA-User-ID: <stable-development-subject>
```

The user ID is an asserted development identity. Use TLS and an enterprise identity provider before production exposure.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/models` | List available registered pipelines |
| POST | `/ocr/jobs` | Upload an image/PDF and queue OCR; multipart fields: `file`, `pipeline_id`, `device`, `preprocessing` JSON |
| POST | `/documents/{id}/ocr-jobs` | Queue another registered model against the identical stored document |
| GET | `/ocr/jobs/{id}` | Read persistent job status and sanitized failure details |
| GET | `/ocr/jobs/{id}/results` | Read normalized per-page regions and metrics as JSON |
| GET | `/ocr/jobs/{id}/results.txt` | Download recognized text |
| GET | `/documents` | Search/filter/sort/page the caller's history |
| GET | `/documents/{id}` | Read document metadata and jobs |
| GET | `/documents/{id}/pages/{number}/preview` | Read an authorized canonical page image |
| GET | `/documents/{id}/annotations` | List the owner's annotation history |
| GET | `/ocr-results/{id}/annotation` | Read the active OCR transcription annotation |
| POST | `/annotations` | Create a draft from immutable OCR regions |
| GET/PATCH | `/annotations/{id}` | Read or save an immutable revision snapshot |
| GET | `/annotations/review-queue` | List submitted work for reviewers |
| POST | `/annotations/{id}/submit` | Submit the expected draft version |
| POST | `/annotations/{id}/approve` | Approve the expected submitted version |
| POST | `/annotations/{id}/reject` | Reject with a required reason |
| POST | `/annotations/{id}/review` | Decision-based review endpoint |
| GET | `/annotations/{id}/revisions/{revision}/regions/{region}/crop` | Read an authorized crop |
| POST/GET | `/datasets` | Create or search/filter/page the dataset catalog |
| PATCH | `/datasets/{id}` | Edit dataset metadata |
| POST/GET | `/datasets/{id}/versions` | Create or list dataset versions |
| POST | `/dataset-versions/{id}/annotations` | Add approved OCR-transcription revisions to a draft |
| POST | `/dataset-versions/{id}/validate` | Validate integrity/duplicates and assign grouped splits |
| GET | `/dataset-versions/{id}/samples` | Preview/filter/page samples |
| POST | `/dataset-versions/{id}/publish` | Freeze manifest and PaddleOCR export |
| GET | `/dataset-versions/{id}/export` | Download the published export |
| GET | `/datasets/{id}/events` | Read activity history |
| POST/GET | `/training/jobs` | Idempotently submit or list training jobs |
| GET | `/training/jobs/{id}` | Read persistent state, progress, metrics, lease, and errors |
| POST | `/training/jobs/{id}/cancel` | Request safe cancellation |
| POST | `/training/jobs/{id}/resume` | Resume a terminal job from a compatible checkpoint |
| GET | `/training/jobs/{id}/logs` | Poll bounded, redacted persistent events/logs |
| GET | `/training/jobs/{id}/checkpoints` | List immutable training checkpoints |
| GET | `/training/jobs/{id}/candidate` | Read the immutable unevaluated inference candidate |
| POST | `/registry/versions` | Copy an unevaluated candidate into an immutable registry version |
| GET | `/registry/models` | List registry model identities |
| GET | `/registry/models/{id}/versions` | List immutable versions and lifecycle state |
| GET | `/registry/versions/{id}` | Read lineage, metrics, gates, and approval evidence |
| POST | `/evaluations` | Queue a baseline/candidate held-out comparison |
| GET | `/evaluations/{id}` | Read evaluation state, metrics, hashes, and decision |
| GET | `/evaluations/{id}/comparison` | Read the same persisted comparison evidence |
| POST | `/registry/versions/{id}/decision` | Administrator approve/reject after evaluation |
| POST | `/registry/versions/{id}/archive` | Administrator archive a decided version |

`GET /health` is unauthenticated and reports process liveness only. It does not assert database or model readiness.

Document query parameters are `search`, `status`, `sort` (`created_at`, `-created_at`, `filename`, `-filename`), `page`, and `page_size` (maximum 100).

Job creation returns 202 and never performs OCR synchronously. Supported preprocessing keys are detection side length/type/threshold/box threshold/unclip ratio, recognition score threshold, and word boxes. Unknown or out-of-range values are rejected before queueing and never become arbitrary library arguments.

Errors use machine-readable codes under `detail` for explicit application errors and under `error` for request-schema validation. This minor inconsistency is retained as a known Phase 1 issue to normalize without altering successful contracts.

Annotation writes require `expected_version`; stale clients receive 409. A region contains optional `source_region_id`, canonical `polygon`, visible `transcription`, and `NORMAL`, `ILLEGIBLE`, or `IGNORED` status. Omitting an old source region deletes the false positive; null source identifies a newly created missing region. Normal regions require non-empty visible text.

`ANNOTATOR` is required to create, revise, and submit. `REVIEWER` is required to approve or reject. `ADMINISTRATOR` may perform either and may self-review; ordinary annotators may not review their own work.

Dataset mutation requires `AI_ENGINEER` or `ADMINISTRATOR`. Only current approved `OCR_TRANSCRIPTION` revisions are accepted. Splits are grouped by source document and seeded reproducibly. Published versions reject further mutation and expose SHA-256-addressed manifest and export artifacts.

Training endpoints require `AI_ENGINEER` or `ADMINISTRATOR`. Submission requires `Idempotency-Key`, a published compatible dataset, an approved base-asset catalog entry, and bounded configuration. `COMBINED` creates coordinated detection and recognition jobs. Candidate status is always `UNEVALUATED`; Phase 4 does not approve, deploy, or alter production models.

Evaluation compares baseline and candidate on the identical immutable `TEST` split, preprocessing, methodology, and captured hardware identity. Gate policy is mandatory and persisted; no default business threshold is invented. Registry approval requires completed evidence and `PASSED` gates and is administrator-only. `ACTIVE` cannot be entered through Phase 5 APIs.

## Operations

- `GET /live`: process liveness without downstream dependencies.
- `GET /ready`: database and writable-storage readiness; returns 503 when unavailable.
- `GET /metrics`: Prometheus text metrics for HTTP count, cumulative duration, and in-flight requests.

Responses carry a bounded printable `X-Request-ID` and defensive browser headers. Access logs contain method, path, status, duration, and request ID—never bodies, query strings, tokens, or OCR text.
