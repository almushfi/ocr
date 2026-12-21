"""Phase 2 annotation studio schema."""
from alembic import op
import sqlalchemy as sa

revision = "20261221_0002"
down_revision = "20261221_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("user_roles", sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True), sa.Column("role", sa.String(40), primary_key=True), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("annotations", sa.Column("id", sa.String(36), primary_key=True), sa.Column("source_result_id", sa.String(36), sa.ForeignKey("ocr_results.id"), nullable=False), sa.Column("state", sa.String(32), nullable=False), sa.Column("purpose", sa.String(40), nullable=False), sa.Column("version", sa.Integer(), nullable=False), sa.Column("current_revision_id", sa.String(36)), sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False), sa.Column("supersedes_id", sa.String(36), sa.ForeignKey("annotations.id")), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    for name in ("source_result_id", "state", "current_revision_id", "created_by_id", "supersedes_id"):
        op.create_index(f"ix_annotations_{name}", "annotations", [name])
    op.create_table("annotation_revisions", sa.Column("id", sa.String(36), primary_key=True), sa.Column("annotation_id", sa.String(36), sa.ForeignKey("annotations.id"), nullable=False), sa.Column("revision_number", sa.Integer(), nullable=False), sa.Column("parent_revision_id", sa.String(36), sa.ForeignKey("annotation_revisions.id")), sa.Column("author_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False), sa.Column("purpose", sa.String(40), nullable=False), sa.Column("note", sa.String(500)), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("annotation_id", "revision_number", name="uq_annotation_revisions_annotation_id"))
    op.create_index("ix_annotation_revisions_annotation_id", "annotation_revisions", ["annotation_id"])
    op.create_index("ix_annotation_revisions_parent_revision_id", "annotation_revisions", ["parent_revision_id"])
    op.create_index("ix_annotation_revisions_author_id", "annotation_revisions", ["author_id"])
    op.create_table("annotation_regions", sa.Column("id", sa.String(36), primary_key=True), sa.Column("revision_id", sa.String(36), sa.ForeignKey("annotation_revisions.id"), nullable=False), sa.Column("source_region_id", sa.String(36), sa.ForeignKey("ocr_text_regions.id")), sa.Column("sequence", sa.Integer(), nullable=False), sa.Column("polygon", sa.JSON(), nullable=False), sa.Column("transcription", sa.Text(), nullable=False), sa.Column("status", sa.String(32), nullable=False), sa.Column("crop_storage_key", sa.Text()), sa.Column("crop_sha256", sa.String(64)), sa.UniqueConstraint("revision_id", "sequence", name="uq_annotation_regions_revision_id"))
    op.create_index("ix_annotation_regions_revision_id", "annotation_regions", ["revision_id"])
    op.create_index("ix_annotation_regions_source_region_id", "annotation_regions", ["source_region_id"])
    op.create_table("annotation_reviews", sa.Column("id", sa.String(36), primary_key=True), sa.Column("annotation_id", sa.String(36), sa.ForeignKey("annotations.id"), nullable=False), sa.Column("revision_id", sa.String(36), sa.ForeignKey("annotation_revisions.id"), nullable=False), sa.Column("reviewer_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False), sa.Column("decision", sa.String(20), nullable=False), sa.Column("reason", sa.String(500)), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("annotation_id", "revision_id", "reviewer_id", name="uq_annotation_reviews_annotation_id"))
    op.create_index("ix_annotation_reviews_annotation_id", "annotation_reviews", ["annotation_id"])
    op.create_index("ix_annotation_reviews_revision_id", "annotation_reviews", ["revision_id"])
    op.create_index("ix_annotation_reviews_reviewer_id", "annotation_reviews", ["reviewer_id"])


def downgrade() -> None:
    op.drop_table("annotation_reviews")
    op.drop_table("annotation_regions")
    op.drop_table("annotation_revisions")
    op.drop_table("annotations")
    op.drop_table("user_roles")
