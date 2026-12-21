"""Phase 3 dataset management schema."""
from alembic import op
import sqlalchemy as sa

revision = "20261221_0003"
down_revision = "20261221_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("datasets", sa.Column("id", sa.String(36), primary_key=True), sa.Column("name", sa.String(160), nullable=False), sa.Column("description", sa.Text()), sa.Column("dataset_type", sa.String(32), nullable=False), sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    for c in ("name", "dataset_type", "created_by_id"): op.create_index(f"ix_datasets_{c}", "datasets", [c])
    op.create_table("dataset_versions", sa.Column("id", sa.String(36), primary_key=True), sa.Column("dataset_id", sa.String(36), sa.ForeignKey("datasets.id"), nullable=False), sa.Column("version_number", sa.Integer(), nullable=False), sa.Column("state", sa.String(32), nullable=False), sa.Column("random_seed", sa.Integer(), nullable=False), sa.Column("train_ratio", sa.Float(), nullable=False), sa.Column("validation_ratio", sa.Float(), nullable=False), sa.Column("test_ratio", sa.Float(), nullable=False), sa.Column("validation_summary", sa.JSON()), sa.Column("manifest_storage_key", sa.Text()), sa.Column("manifest_sha256", sa.String(64)), sa.Column("export_storage_key", sa.Text()), sa.Column("export_sha256", sa.String(64)), sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False), sa.Column("published_by_id", sa.String(36), sa.ForeignKey("users.id")), sa.Column("published_at", sa.DateTime(timezone=True)), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("dataset_id", "version_number"))
    for c in ("dataset_id", "state", "created_by_id", "published_by_id"): op.create_index(f"ix_dataset_versions_{c}", "dataset_versions", [c])
    op.create_table("dataset_samples", sa.Column("id", sa.String(36), primary_key=True), sa.Column("version_id", sa.String(36), sa.ForeignKey("dataset_versions.id"), nullable=False), sa.Column("annotation_revision_id", sa.String(36), sa.ForeignKey("annotation_revisions.id"), nullable=False), sa.Column("annotation_region_id", sa.String(36), sa.ForeignKey("annotation_regions.id")), sa.Column("document_id", sa.String(36), sa.ForeignKey("documents.id"), nullable=False), sa.Column("page_id", sa.String(36), sa.ForeignKey("document_pages.id"), nullable=False), sa.Column("source_group_key", sa.String(100), nullable=False), sa.Column("sample_kind", sa.String(32), nullable=False), sa.Column("image_storage_key", sa.Text(), nullable=False), sa.Column("image_sha256", sa.String(64), nullable=False), sa.Column("label_text", sa.Text(), nullable=False), sa.Column("label_sha256", sa.String(64), nullable=False), sa.Column("split", sa.String(20)), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("version_id", "annotation_revision_id", "annotation_region_id", "sample_kind"))
    for c in ("version_id", "annotation_revision_id", "annotation_region_id", "document_id", "page_id", "source_group_key", "sample_kind", "image_sha256", "split"): op.create_index(f"ix_dataset_samples_{c}", "dataset_samples", [c])
    op.create_table("dataset_events", sa.Column("id", sa.String(36), primary_key=True), sa.Column("dataset_id", sa.String(36), sa.ForeignKey("datasets.id"), nullable=False), sa.Column("version_id", sa.String(36), sa.ForeignKey("dataset_versions.id")), sa.Column("actor_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False), sa.Column("action", sa.String(80), nullable=False), sa.Column("detail", sa.JSON(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    for c in ("dataset_id", "version_id", "actor_id", "action"): op.create_index(f"ix_dataset_events_{c}", "dataset_events", [c])


def downgrade() -> None:
    op.drop_table("dataset_events")
    op.drop_table("dataset_samples")
    op.drop_table("dataset_versions")
    op.drop_table("datasets")
