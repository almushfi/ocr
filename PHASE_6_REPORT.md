# Phase 6 — Deployment & Rollback report

## Outcome

Phase 6 is implemented behind explicit administrator controls. Exact detector/recognizer pipeline revisions, deployment targets, generation-guarded activation, persisted history, safe worker reload, restart-safe rollback, inference lineage, review sampling, and persisted-data dashboards are available. Phase 7 was not started.

## Changes

- Added Alembic revision `20261221_0006` and ORM records for pipeline revisions, targets, deployment attempts, worker observations, review candidates, and OCR job revision lineage.
- Added archive hash verification, safe extraction, required-file validation, compatibility and evaluation-gate checks before a paired revision becomes available.
- Added load-before-smoke-before-atomic-activation with optimistic target generations. Failures are recorded and cannot replace the current revision.
- Added rollback eligibility based on successful target history, with required actor/reason and exact paired-revision restoration.
- Added generation-aware worker engine management; old objects remain valid for in-flight calls and only the current engine is retained by the manager.
- Added target-pinned OCR submission while preserving existing explicit pipeline submission.
- Added auditable review-candidate policies and an operational dashboard based only on persisted records. No correction automatically triggers dataset publication, training, approval, or deployment.
- Added administrator APIs, deployment console, guide, and focused tests.

## Verification

- Focused Phase 6 tests: 3 passed.
- Full regression suite: 48 passed, 1 skipped. The skip is the existing opt-in real OCR integration (`SERA_RUN_REAL_OCR=1`).
- Migration: clean SQLite upgrade through Phase 6, downgrade to Phase 5, and re-upgrade passed.
- Warnings were limited to the existing Starlette deprecation and Paddle `ccache` advisory.

## Operational boundary

No production target was activated during implementation. Real Paddle model loading and smoke inference require approved registry artifacts and an operator-selected smoke page in the deployment environment. Those are intentional activation-time gates, not bypassed test fixtures.

## Approval gate

Phase 6 is complete and stopped for approval. Phase 7 production hardening has not begun.
