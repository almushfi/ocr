"""Phase 4 training center schema."""
from alembic import op
import sqlalchemy as sa

revision = "20261221_0004"
down_revision = "20261221_0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("training_jobs", sa.Column("id",sa.String(36),primary_key=True),sa.Column("group_id",sa.String(36)),sa.Column("dataset_version_id",sa.String(36),sa.ForeignKey("dataset_versions.id"),nullable=False),sa.Column("training_type",sa.String(32),nullable=False),sa.Column("base_asset",sa.String(100),nullable=False),sa.Column("state",sa.String(32),nullable=False),sa.Column("configuration",sa.JSON(),nullable=False),sa.Column("environment",sa.JSON()),sa.Column("idempotency_key",sa.String(100),nullable=False,unique=True),sa.Column("requested_by_id",sa.String(36),sa.ForeignKey("users.id"),nullable=False),sa.Column("worker_id",sa.String(100)),sa.Column("lease_expires_at",sa.DateTime(timezone=True)),sa.Column("heartbeat_at",sa.DateTime(timezone=True)),sa.Column("started_at",sa.DateTime(timezone=True)),sa.Column("completed_at",sa.DateTime(timezone=True)),sa.Column("current_epoch",sa.Integer()),sa.Column("training_loss",sa.Float()),sa.Column("validation_accuracy",sa.Float()),sa.Column("progress",sa.Float()),sa.Column("resume_checkpoint_id",sa.String(36)),sa.Column("error_code",sa.String(100)),sa.Column("error_message",sa.String(500)),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False),sa.Column("updated_at",sa.DateTime(timezone=True),nullable=False))
    for c in ("group_id","dataset_version_id","training_type","state","requested_by_id","worker_id","lease_expires_at","resume_checkpoint_id"): op.create_index(f"ix_training_jobs_{c}","training_jobs",[c])
    op.create_index("ix_training_jobs_queue","training_jobs",["state","created_at"])
    op.create_table("training_job_events",sa.Column("id",sa.String(36),primary_key=True),sa.Column("job_id",sa.String(36),sa.ForeignKey("training_jobs.id"),nullable=False),sa.Column("event_type",sa.String(80),nullable=False),sa.Column("state",sa.String(32),nullable=False),sa.Column("message",sa.String(1000)),sa.Column("data",sa.JSON(),nullable=False),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False))
    op.create_index("ix_training_job_events_job_id","training_job_events",["job_id"]); op.create_index("ix_training_job_events_event_type","training_job_events",["event_type"])
    op.create_table("training_checkpoints",sa.Column("id",sa.String(36),primary_key=True),sa.Column("job_id",sa.String(36),sa.ForeignKey("training_jobs.id"),nullable=False),sa.Column("epoch",sa.Integer(),nullable=False),sa.Column("weights_storage_key",sa.Text(),nullable=False,unique=True),sa.Column("weights_sha256",sa.String(64),nullable=False),sa.Column("optimizer_storage_key",sa.Text()),sa.Column("optimizer_sha256",sa.String(64)),sa.Column("compatibility",sa.JSON(),nullable=False),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False),sa.UniqueConstraint("job_id","epoch"))
    op.create_index("ix_training_checkpoints_job_id","training_checkpoints",["job_id"])
    op.create_table("training_candidates",sa.Column("id",sa.String(36),primary_key=True),sa.Column("job_id",sa.String(36),sa.ForeignKey("training_jobs.id"),nullable=False,unique=True),sa.Column("training_type",sa.String(32),nullable=False),sa.Column("status",sa.String(32),nullable=False),sa.Column("artifact_storage_key",sa.Text(),nullable=False,unique=True),sa.Column("artifact_sha256",sa.String(64),nullable=False),sa.Column("metadata_storage_key",sa.Text(),nullable=False,unique=True),sa.Column("metadata_sha256",sa.String(64),nullable=False),sa.Column("created_at",sa.DateTime(timezone=True),nullable=False))


def downgrade():
    op.drop_table("training_candidates")
    op.drop_table("training_checkpoints")
    op.drop_table("training_job_events")
    op.drop_table("training_jobs")
