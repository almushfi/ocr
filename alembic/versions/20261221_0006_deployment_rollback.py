"""Phase 6 deployment and rollback schema."""
from alembic import op
import sqlalchemy as sa

revision = "20261221_0006"
down_revision = "20261221_0005"
branch_labels = None
depends_on = None

def _indices(table, columns):
    for column in columns:
        op.create_index(f"ix_{table}_{column}", table, [column])

def upgrade():
    op.create_table("pipeline_revisions", sa.Column("id",sa.String(36),primary_key=True), sa.Column("name",sa.String(160),nullable=False), sa.Column("version",sa.String(100),nullable=False), sa.Column("detection_version_id",sa.String(36),sa.ForeignKey("registry_versions.id"),nullable=False), sa.Column("recognition_version_id",sa.String(36),sa.ForeignKey("registry_versions.id"),nullable=False), sa.Column("model_pipeline_id",sa.String(36),sa.ForeignKey("model_pipelines.id"),unique=True), sa.Column("detector_path",sa.Text()), sa.Column("recognizer_path",sa.Text()), sa.Column("detector_sha256",sa.String(64),nullable=False), sa.Column("recognizer_sha256",sa.String(64),nullable=False), sa.Column("state",sa.String(32),nullable=False), sa.Column("failure_reason",sa.String(500)), sa.Column("created_by_id",sa.String(36),sa.ForeignKey("users.id"),nullable=False), sa.Column("created_at",sa.DateTime(timezone=True),nullable=False), sa.Column("updated_at",sa.DateTime(timezone=True),nullable=False), sa.UniqueConstraint("name","version"), sa.UniqueConstraint("detection_version_id","recognition_version_id"))
    _indices("pipeline_revisions",("detection_version_id","recognition_version_id","state","created_by_id"))
    op.create_table("deployment_targets", sa.Column("id",sa.String(36),primary_key=True), sa.Column("name",sa.String(100),nullable=False,unique=True), sa.Column("active_revision_id",sa.String(36),sa.ForeignKey("pipeline_revisions.id")), sa.Column("generation",sa.Integer(),nullable=False), sa.Column("created_at",sa.DateTime(timezone=True),nullable=False), sa.Column("updated_at",sa.DateTime(timezone=True),nullable=False))
    _indices("deployment_targets",("active_revision_id",))
    op.create_table("deployment_events", sa.Column("id",sa.String(36),primary_key=True), sa.Column("target_id",sa.String(36),sa.ForeignKey("deployment_targets.id"),nullable=False), sa.Column("revision_id",sa.String(36),sa.ForeignKey("pipeline_revisions.id"),nullable=False), sa.Column("previous_revision_id",sa.String(36),sa.ForeignKey("pipeline_revisions.id")), sa.Column("action",sa.String(20),nullable=False), sa.Column("status",sa.String(20),nullable=False), sa.Column("actor_id",sa.String(36),sa.ForeignKey("users.id"),nullable=False), sa.Column("reason",sa.String(500),nullable=False), sa.Column("evidence",sa.JSON(),nullable=False), sa.Column("error_message",sa.String(500)), sa.Column("created_at",sa.DateTime(timezone=True),nullable=False), sa.Column("completed_at",sa.DateTime(timezone=True)))
    _indices("deployment_events",("target_id","revision_id","previous_revision_id","action","status","actor_id"))
    op.create_table("worker_deployment_states", sa.Column("id",sa.String(36),primary_key=True), sa.Column("worker_id",sa.String(100),nullable=False), sa.Column("target_id",sa.String(36),sa.ForeignKey("deployment_targets.id"),nullable=False), sa.Column("observed_generation",sa.Integer(),nullable=False), sa.Column("loaded_revision_id",sa.String(36),sa.ForeignKey("pipeline_revisions.id")), sa.Column("status",sa.String(20),nullable=False), sa.Column("error_message",sa.String(500)), sa.Column("heartbeat_at",sa.DateTime(timezone=True),nullable=False), sa.Column("created_at",sa.DateTime(timezone=True),nullable=False), sa.Column("updated_at",sa.DateTime(timezone=True),nullable=False), sa.UniqueConstraint("worker_id","target_id"))
    _indices("worker_deployment_states",("target_id","loaded_revision_id"))
    op.create_table("review_candidates", sa.Column("id",sa.String(36),primary_key=True), sa.Column("result_id",sa.String(36),sa.ForeignKey("ocr_results.id"),nullable=False), sa.Column("policy",sa.String(50),nullable=False), sa.Column("status",sa.String(20),nullable=False), sa.Column("score",sa.Float()), sa.Column("evidence",sa.JSON(),nullable=False), sa.Column("selected_by_id",sa.String(36),sa.ForeignKey("users.id"),nullable=False), sa.Column("created_at",sa.DateTime(timezone=True),nullable=False), sa.UniqueConstraint("result_id","policy"))
    _indices("review_candidates",("result_id","policy","status","selected_by_id"))
    with op.batch_alter_table("ocr_jobs") as batch:
        batch.add_column(sa.Column("pipeline_revision_id",sa.String(36),nullable=True))
        batch.create_foreign_key("fk_ocr_jobs_pipeline_revision","pipeline_revisions",["pipeline_revision_id"],["id"])
        batch.create_index("ix_ocr_jobs_pipeline_revision_id",["pipeline_revision_id"])

def downgrade():
    with op.batch_alter_table("ocr_jobs") as batch:
        batch.drop_index("ix_ocr_jobs_pipeline_revision_id")
        batch.drop_constraint("fk_ocr_jobs_pipeline_revision",type_="foreignkey")
        batch.drop_column("pipeline_revision_id")
    for table in ("review_candidates","worker_deployment_states","deployment_events","deployment_targets","pipeline_revisions"):
        op.drop_table(table)
