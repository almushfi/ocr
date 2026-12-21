# Deployment and rollback guide

Phase 6 deploys an immutable pair of approved detection and recognition registry versions. It never activates a single component independently.

## Workflow

1. Create a pipeline revision with `POST /api/v1/pipeline-revisions`. Both components must be approved, have passed evaluation gates, match their detection/recognition roles, and retain valid artifact hashes. The service safely extracts and validates all required inference files into an immutable revision directory.
2. An administrator creates a named target with `POST /api/v1/deployment-targets`.
3. Activate with `POST /api/v1/deployment-targets/{id}/activate`, supplying the revision, the target's current generation, an existing smoke page, and a reason. Load and smoke inference finish before the database pointer changes.
4. Inspect immutable history with `GET /api/v1/deployment-targets/{id}/history` and worker observations in the database.
5. Roll back with the same evidence fields at `POST /api/v1/deployment-targets/{id}/rollback`. Only a revision previously deployed successfully to that target is eligible.

Failed load, smoke, or optimistic-generation checks leave the active revision unchanged. Every attempt retains actor, reason, previous revision, evidence, timestamps, and error. Target state and history are persisted, so rollback survives API and worker restarts.

Workers use `DeploymentEngineManager`: it observes a target generation, loads the new engine first, rechecks the active revision, and only then swaps its local reference. In-flight callers keep their old engine reference. OCR submitted through the target endpoint stores both the exact `pipeline_id` and `pipeline_revision_id`; legacy explicit-pipeline jobs remain unchanged.

## Review sampling and dashboards

`POST /api/v1/review-candidates/select` creates auditable candidates for validation failure, repeated correction, model disagreement, missing regions, low confidence, and seeded random high-confidence sampling. This operation does not create datasets, start training, approve models, or activate deployments. The operations dashboard is computed only from persisted database records.
