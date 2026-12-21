# Operations runbook

## Release

1. Build by immutable commit, scan dependencies and image, and push an image digest. Never deploy a mutable tag.
2. Back up PostgreSQL and storage with `scripts/backup.ps1`; copy model artifacts and record checksums. Store backups encrypted outside the failure domain.
3. Apply `deploy/k8s/configmap.yaml` and externally provision `sera-ocr-secrets` from the approved secret store. Replace manifest image placeholders with a digest.
4. Run the versioned migration Job once and verify completion. Deploy API, verify `/live`, `/ready`, and `/metrics`, then deploy workers.
5. Run upload-to-result smoke, annotation access checks, and deployment/rollback smoke using approved synthetic data.

## Monitoring and incident response

Alert on readiness failure, HTTP 5xx rate, queue age/depth, failed jobs, worker heartbeat/revision failures, storage capacity, database saturation, and deployment failures. Metrics contain no OCR content. Correlate sanitized logs by `X-Request-ID`. On suspected disclosure, revoke credentials, isolate workloads, preserve audit evidence, and follow the organizational incident process.

## Backup and restore drill

Backups comprise a consistent PostgreSQL custom dump, storage archive, model directories, image digest, configuration version, and SHA-256 manifest. In an isolated environment: verify hashes; restore PostgreSQL with `pg_restore --clean --if-exists`; extract storage into an empty contained root; mount checksum-verified models read-only; run `alembic current`; start API without workers; verify counts and sampled hashes; then start workers and execute an approved synthetic OCR job. Never restore over a running production root.

Record RPO/RTO, backup IDs, operator, dates, row/object counts, sampled hashes, and smoke results. A real managed-PostgreSQL restore must be rehearsed in the target environment before go-live; local tests cannot certify infrastructure backup policy.

## Graceful shutdown and rollback

API termination uses Uvicorn's graceful shutdown. Workers stop polling on SIGTERM and finish the current unit of work; Kubernetes grants 40 seconds before termination. Application rollback uses the exact persisted pipeline revision and administrator reason described in `ROLLBACK_GUIDE.md`. Release rollback redeploys the prior image digest only after checking database compatibility; use Alembic downgrade only when its data-loss impact has been reviewed and a verified backup exists.
