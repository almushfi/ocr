"""Phase 1 OCR foundation schema."""
from alembic import op
import sqlalchemy as sa

revision = "20261221_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("users", sa.Column("id", sa.String(36), primary_key=True), sa.Column("subject", sa.String(255), nullable=False), sa.Column("display_name", sa.String(255)), sa.Column("is_active", sa.Boolean(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_users_subject", "users", ["subject"], unique=True)
    op.create_table("model_pipelines", sa.Column("id", sa.String(36), primary_key=True), sa.Column("name", sa.String(100), nullable=False), sa.Column("version", sa.String(100), nullable=False), sa.Column("detector_path", sa.Text(), nullable=False), sa.Column("recognizer_path", sa.Text(), nullable=False), sa.Column("detector_sha256", sa.String(64), nullable=False), sa.Column("recognizer_sha256", sa.String(64), nullable=False), sa.Column("is_available", sa.Boolean(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("name", "version", name="uq_model_pipelines_name"))
    op.create_table("documents", sa.Column("id", sa.String(36), primary_key=True), sa.Column("original_filename", sa.String(255), nullable=False), sa.Column("media_type", sa.String(100), nullable=False), sa.Column("storage_key", sa.Text(), nullable=False), sa.Column("sha256", sa.String(64), nullable=False), sa.Column("byte_size", sa.Integer(), nullable=False), sa.Column("page_count", sa.Integer(), nullable=False), sa.Column("status", sa.String(32), nullable=False), sa.Column("created_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("storage_key", name="uq_documents_storage_key"))
    op.create_index("ix_documents_sha256", "documents", ["sha256"])
    op.create_index("ix_documents_status", "documents", ["status"])
    op.create_index("ix_documents_created_by_id", "documents", ["created_by_id"])
    op.create_table("document_pages", sa.Column("id", sa.String(36), primary_key=True), sa.Column("document_id", sa.String(36), sa.ForeignKey("documents.id"), nullable=False), sa.Column("page_number", sa.Integer(), nullable=False), sa.Column("width", sa.Integer(), nullable=False), sa.Column("height", sa.Integer(), nullable=False), sa.Column("rotation", sa.Integer(), nullable=False), sa.Column("storage_key", sa.Text(), nullable=False), sa.Column("sha256", sa.String(64), nullable=False), sa.UniqueConstraint("document_id", "page_number", name="uq_document_pages_document_id"), sa.UniqueConstraint("storage_key", name="uq_document_pages_storage_key"))
    op.create_index("ix_document_pages_document_id", "document_pages", ["document_id"])
    op.create_table("ocr_jobs", sa.Column("id", sa.String(36), primary_key=True), sa.Column("document_id", sa.String(36), sa.ForeignKey("documents.id"), nullable=False), sa.Column("pipeline_id", sa.String(36), sa.ForeignKey("model_pipelines.id"), nullable=False), sa.Column("requested_by_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False), sa.Column("status", sa.String(32), nullable=False), sa.Column("device", sa.String(20), nullable=False), sa.Column("preprocessing", sa.JSON(), nullable=False), sa.Column("started_at", sa.DateTime(timezone=True)), sa.Column("completed_at", sa.DateTime(timezone=True)), sa.Column("error_code", sa.String(100)), sa.Column("error_message", sa.String(500)), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    for name, columns in (("document_id", ["document_id"]), ("pipeline_id", ["pipeline_id"]), ("requested_by_id", ["requested_by_id"]), ("status", ["status"]), ("queue", ["status", "created_at"])):
        op.create_index(f"ix_ocr_jobs_{name}", "ocr_jobs", columns)
    op.create_table("ocr_results", sa.Column("id", sa.String(36), primary_key=True), sa.Column("job_id", sa.String(36), sa.ForeignKey("ocr_jobs.id"), nullable=False), sa.Column("page_id", sa.String(36), sa.ForeignKey("document_pages.id"), nullable=False), sa.Column("raw_result", sa.JSON(), nullable=False), sa.Column("inference_ms", sa.Float(), nullable=False), sa.Column("average_confidence", sa.Float()), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("job_id", "page_id", name="uq_ocr_results_job_id"))
    op.create_index("ix_ocr_results_job_id", "ocr_results", ["job_id"])
    op.create_index("ix_ocr_results_page_id", "ocr_results", ["page_id"])
    op.create_table("ocr_text_regions", sa.Column("id", sa.String(36), primary_key=True), sa.Column("result_id", sa.String(36), sa.ForeignKey("ocr_results.id"), nullable=False), sa.Column("sequence", sa.Integer(), nullable=False), sa.Column("polygon", sa.JSON(), nullable=False), sa.Column("text", sa.Text(), nullable=False), sa.Column("confidence", sa.Float(), nullable=False), sa.UniqueConstraint("result_id", "sequence", name="uq_ocr_text_regions_result_id"))
    op.create_index("ix_ocr_text_regions_result_id", "ocr_text_regions", ["result_id"])
    op.create_table("audit_logs", sa.Column("id", sa.String(36), primary_key=True), sa.Column("actor_id", sa.String(36), sa.ForeignKey("users.id")), sa.Column("action", sa.String(100), nullable=False), sa.Column("resource_type", sa.String(100), nullable=False), sa.Column("resource_id", sa.String(36)), sa.Column("outcome", sa.String(20), nullable=False), sa.Column("detail", sa.JSON(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_audit_logs_actor_id", "audit_logs", ["actor_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_resource_id", "audit_logs", ["resource_id"])


def downgrade() -> None:
    for table in ("audit_logs", "ocr_text_regions", "ocr_results", "ocr_jobs", "document_pages", "documents", "model_pipelines", "users"):
        op.drop_table(table)
