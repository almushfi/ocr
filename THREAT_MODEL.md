# Threat model

## Assets and trust boundaries

Protected assets are uploaded documents, OCR text, annotations, datasets, model artifacts, credentials, identities, audit history, and deployment state. Untrusted boundaries include HTTP clients, uploaded files, archive contents, identity headers, model/dataset paths, and training process output. PostgreSQL, configured persistent storage, and approved model storage are trusted only after infrastructure authentication and access controls.

## Principal threats and controls

- Spoofing: constant-time bearer verification, required bounded identity header, configured roles, object-owner filters, and administrator-only approval/deployment. Production requires authentication and a non-placeholder API key. Enterprise OIDC remains the recommended replacement for the shared-key development boundary.
- Tampering/path traversal: contained storage keys, safe ZIP extraction, upload decoding and size/page/pixel limits, immutable hashes and lineage, non-overwriting artifacts, and deployment generation checks.
- Repudiation: immutable audit, review, dataset, evaluation, and deployment evidence includes actor and timestamps. Request IDs correlate operational logs without logging document content.
- Information disclosure: no request bodies, query strings, OCR text, tokens, or secrets enter access logs; browser security headers and secret-by-environment configuration are enforced. Backups must be encrypted and access controlled by infrastructure.
- Denial of service: upload limits, bounded engine cache, persistent queues, worker concurrency limits, readiness probes, container resource limits, and training log bounds. Edge rate limiting remains an ingress responsibility.
- Elevation of privilege: role checks, non-root containers, read-only root filesystems, dropped Linux capabilities, no shell-authored training commands, and separate migration/deployment operations.

## Residual risks

The shared API key is not sufficient for broad multi-tenant production use; deploy behind approved enterprise identity and TLS termination. Paddle/model parsers process complex third-party formats and must remain isolated and scanned. Kubernetes NetworkPolicy, ingress TLS/WAF/rate limits, managed PostgreSQL encryption, Key Vault integration, and image signing are infrastructure-specific controls to apply before go-live.
