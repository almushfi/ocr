# Rollback guide

Model rollback is performed with `POST /api/v1/deployment-targets/{target_id}/rollback`. Supply the exact previously successful `revision_id`, current `expected_generation`, smoke page, and incident reason. The service reloads and smoke-tests the paired detector and recognizer before atomically changing the target. Failed rollback leaves the current revision active and records the failure.

After rollback, confirm target generation/history, worker observations, synthetic inference, job `pipeline_revision_id`, and latency/error metrics. Do not delete the superseded artifacts or retrain as part of rollback.

For an application image rollback, deploy the previous immutable image digest. Confirm its supported schema range first. Database downgrade is a separate, exceptional operation requiring a verified backup, maintenance window, and migration-specific review.
