import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, event, inspect
from sqlalchemy.orm import Mapped, mapped_column, relationship, object_session

from sera_ocr.domain.enums import AnnotationState, DocumentStatus, OcrJobStatus
from sera_ocr.persistence.base import Base, TimestampMixin


def new_id() -> str:
    return str(uuid.uuid4())


class User(TimestampMixin, Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    subject: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    display_name: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    roles: Mapped[list["UserRole"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class UserRole(Base):
    __tablename__ = "user_roles"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(40), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    user: Mapped[User] = relationship(back_populates="roles")


class ModelPipeline(TimestampMixin, Base):
    __tablename__ = "model_pipelines"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    version: Mapped[str] = mapped_column(String(100), nullable=False)
    detector_path: Mapped[str] = mapped_column(Text, nullable=False)
    recognizer_path: Mapped[str] = mapped_column(Text, nullable=False)
    detector_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    recognizer_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    __table_args__ = (UniqueConstraint("name", "version"),)


class Document(TimestampMixin, Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    media_type: Mapped[str] = mapped_column(String(100), nullable=False)
    storage_key: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    byte_size: Mapped[int] = mapped_column(Integer, nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default=DocumentStatus.ACCEPTED, index=True)
    created_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    pages: Mapped[list["DocumentPage"]] = relationship(back_populates="document", cascade="all, delete-orphan")
    jobs: Mapped[list["OcrJob"]] = relationship(back_populates="document")


class DocumentPage(Base):
    __tablename__ = "document_pages"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), nullable=False, index=True)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    rotation: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    storage_key: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    document: Mapped[Document] = relationship(back_populates="pages")
    __table_args__ = (UniqueConstraint("document_id", "page_number"),)


class OcrJob(TimestampMixin, Base):
    __tablename__ = "ocr_jobs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), nullable=False, index=True)
    pipeline_id: Mapped[str] = mapped_column(ForeignKey("model_pipelines.id"), nullable=False, index=True)
    pipeline_revision_id: Mapped[str | None] = mapped_column(ForeignKey("pipeline_revisions.id"), index=True)
    requested_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default=OcrJobStatus.QUEUED, index=True)
    device: Mapped[str] = mapped_column(String(20), default="cpu", nullable=False)
    preprocessing: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(100))
    error_message: Mapped[str | None] = mapped_column(String(500))
    document: Mapped[Document] = relationship(back_populates="jobs")
    results: Mapped[list["OcrResult"]] = relationship(back_populates="job")
    __table_args__ = (Index("ix_ocr_jobs_queue", "status", "created_at"),)


class OcrResult(Base):
    __tablename__ = "ocr_results"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    job_id: Mapped[str] = mapped_column(ForeignKey("ocr_jobs.id"), nullable=False, index=True)
    page_id: Mapped[str] = mapped_column(ForeignKey("document_pages.id"), nullable=False, index=True)
    raw_result: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    inference_ms: Mapped[float] = mapped_column(Float, nullable=False)
    average_confidence: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    job: Mapped[OcrJob] = relationship(back_populates="results")
    regions: Mapped[list["OcrTextRegion"]] = relationship(back_populates="result", cascade="all, delete-orphan")
    __table_args__ = (UniqueConstraint("job_id", "page_id"),)


class OcrTextRegion(Base):
    __tablename__ = "ocr_text_regions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    result_id: Mapped[str] = mapped_column(ForeignKey("ocr_results.id"), nullable=False, index=True)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    polygon: Mapped[list[list[float]]] = mapped_column(JSON, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    result: Mapped[OcrResult] = relationship(back_populates="regions")
    __table_args__ = (UniqueConstraint("result_id", "sequence"),)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(100), index=True)
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(36), index=True)
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Annotation(TimestampMixin, Base):
    __tablename__ = "annotations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    source_result_id: Mapped[str] = mapped_column(ForeignKey("ocr_results.id"), nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(32), default=AnnotationState.DRAFT, nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(40), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    current_revision_id: Mapped[str | None] = mapped_column(String(36), index=True)
    created_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    supersedes_id: Mapped[str | None] = mapped_column(ForeignKey("annotations.id"), index=True)
    revisions: Mapped[list["AnnotationRevision"]] = relationship(back_populates="annotation", cascade="all, delete-orphan", foreign_keys="AnnotationRevision.annotation_id")
    reviews: Mapped[list["AnnotationReview"]] = relationship(back_populates="annotation", cascade="all, delete-orphan")


class AnnotationRevision(Base):
    __tablename__ = "annotation_revisions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    annotation_id: Mapped[str] = mapped_column(ForeignKey("annotations.id"), nullable=False, index=True)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    parent_revision_id: Mapped[str | None] = mapped_column(ForeignKey("annotation_revisions.id"), index=True)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(40), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    annotation: Mapped[Annotation] = relationship(back_populates="revisions", foreign_keys=[annotation_id])
    regions: Mapped[list["AnnotationRegion"]] = relationship(back_populates="revision", cascade="all, delete-orphan")
    __table_args__ = (UniqueConstraint("annotation_id", "revision_number"),)


class AnnotationRegion(Base):
    __tablename__ = "annotation_regions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    revision_id: Mapped[str] = mapped_column(ForeignKey("annotation_revisions.id"), nullable=False, index=True)
    source_region_id: Mapped[str | None] = mapped_column(ForeignKey("ocr_text_regions.id"), index=True)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    polygon: Mapped[list[list[float]]] = mapped_column(JSON, nullable=False)
    transcription: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    crop_storage_key: Mapped[str | None] = mapped_column(Text)
    crop_sha256: Mapped[str | None] = mapped_column(String(64))
    revision: Mapped[AnnotationRevision] = relationship(back_populates="regions")
    __table_args__ = (UniqueConstraint("revision_id", "sequence"),)


class AnnotationReview(Base):
    __tablename__ = "annotation_reviews"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    annotation_id: Mapped[str] = mapped_column(ForeignKey("annotations.id"), nullable=False, index=True)
    revision_id: Mapped[str] = mapped_column(ForeignKey("annotation_revisions.id"), nullable=False, index=True)
    reviewer_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    annotation: Mapped[Annotation] = relationship(back_populates="reviews")
    __table_args__ = (UniqueConstraint("annotation_id", "revision_id", "reviewer_id"),)


class Dataset(TimestampMixin, Base):
    __tablename__ = "datasets"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text)
    dataset_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    created_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    versions: Mapped[list["DatasetVersion"]] = relationship(back_populates="dataset", cascade="all, delete-orphan")


class DatasetVersion(TimestampMixin, Base):
    __tablename__ = "dataset_versions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    random_seed: Mapped[int] = mapped_column(Integer, nullable=False)
    train_ratio: Mapped[float] = mapped_column(Float, nullable=False)
    validation_ratio: Mapped[float] = mapped_column(Float, nullable=False)
    test_ratio: Mapped[float] = mapped_column(Float, nullable=False)
    validation_summary: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    manifest_storage_key: Mapped[str | None] = mapped_column(Text)
    manifest_sha256: Mapped[str | None] = mapped_column(String(64))
    export_storage_key: Mapped[str | None] = mapped_column(Text)
    export_sha256: Mapped[str | None] = mapped_column(String(64))
    created_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    published_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dataset: Mapped[Dataset] = relationship(back_populates="versions")
    samples: Mapped[list["DatasetSample"]] = relationship(back_populates="version", cascade="all, delete-orphan")
    __table_args__ = (UniqueConstraint("dataset_id", "version_number"),)


class DatasetSample(Base):
    __tablename__ = "dataset_samples"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    version_id: Mapped[str] = mapped_column(ForeignKey("dataset_versions.id"), nullable=False, index=True)
    annotation_revision_id: Mapped[str] = mapped_column(ForeignKey("annotation_revisions.id"), nullable=False, index=True)
    annotation_region_id: Mapped[str | None] = mapped_column(ForeignKey("annotation_regions.id"), index=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), nullable=False, index=True)
    page_id: Mapped[str] = mapped_column(ForeignKey("document_pages.id"), nullable=False, index=True)
    source_group_key: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    sample_kind: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    image_storage_key: Mapped[str] = mapped_column(Text, nullable=False)
    image_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    label_text: Mapped[str] = mapped_column(Text, nullable=False)
    label_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    split: Mapped[str | None] = mapped_column(String(20), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    version: Mapped[DatasetVersion] = relationship(back_populates="samples")
    __table_args__ = (UniqueConstraint("version_id", "annotation_revision_id", "annotation_region_id", "sample_kind"),)


class DatasetEvent(Base):
    __tablename__ = "dataset_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    dataset_id: Mapped[str] = mapped_column(ForeignKey("datasets.id"), nullable=False, index=True)
    version_id: Mapped[str | None] = mapped_column(ForeignKey("dataset_versions.id"), index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TrainingJob(TimestampMixin, Base):
    __tablename__ = "training_jobs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    group_id: Mapped[str | None] = mapped_column(String(36), index=True)
    dataset_version_id: Mapped[str] = mapped_column(ForeignKey("dataset_versions.id"), nullable=False, index=True)
    training_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    base_asset: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    configuration: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    environment: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    requested_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    worker_id: Mapped[str | None] = mapped_column(String(100), index=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    current_epoch: Mapped[int | None] = mapped_column(Integer)
    training_loss: Mapped[float | None] = mapped_column(Float)
    validation_accuracy: Mapped[float | None] = mapped_column(Float)
    progress: Mapped[float | None] = mapped_column(Float)
    resume_checkpoint_id: Mapped[str | None] = mapped_column(String(36), index=True)
    error_code: Mapped[str | None] = mapped_column(String(100))
    error_message: Mapped[str | None] = mapped_column(String(500))
    __table_args__ = (Index("ix_training_jobs_queue", "state", "created_at"),)


class TrainingJobEvent(Base):
    __tablename__ = "training_job_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    job_id: Mapped[str] = mapped_column(ForeignKey("training_jobs.id"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(32), nullable=False)
    message: Mapped[str | None] = mapped_column(String(1000))
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class TrainingCheckpoint(Base):
    __tablename__ = "training_checkpoints"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    job_id: Mapped[str] = mapped_column(ForeignKey("training_jobs.id"), nullable=False, index=True)
    epoch: Mapped[int] = mapped_column(Integer, nullable=False)
    weights_storage_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    weights_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    optimizer_storage_key: Mapped[str | None] = mapped_column(Text)
    optimizer_sha256: Mapped[str | None] = mapped_column(String(64))
    compatibility: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    __table_args__ = (UniqueConstraint("job_id", "epoch"),)


class TrainingCandidate(Base):
    __tablename__ = "training_candidates"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    job_id: Mapped[str] = mapped_column(ForeignKey("training_jobs.id"), nullable=False, unique=True)
    training_type: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="UNEVALUATED")
    artifact_storage_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    artifact_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    metadata_storage_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    metadata_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class RegistryModel(TimestampMixin, Base):
    __tablename__ = "registry_models"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    model_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    architecture: Mapped[str] = mapped_column(String(100), nullable=False)
    created_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)


class RegistryVersion(TimestampMixin, Base):
    __tablename__ = "registry_versions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    model_id: Mapped[str] = mapped_column(ForeignKey("registry_models.id"), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(100), nullable=False)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("training_candidates.id"), nullable=False, unique=True)
    training_job_id: Mapped[str] = mapped_column(ForeignKey("training_jobs.id"), nullable=False, index=True)
    dataset_version_id: Mapped[str] = mapped_column(ForeignKey("dataset_versions.id"), nullable=False, index=True)
    base_model_version: Mapped[str] = mapped_column(String(100), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    artifact_storage_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    artifact_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    training_configuration: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    software_environment: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    evaluation_metrics: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    gate_status: Mapped[str | None] = mapped_column(String(20))
    created_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    approved_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(String(500))
    __table_args__ = (UniqueConstraint("model_id", "version"),)


class EvaluationJob(TimestampMixin, Base):
    __tablename__ = "evaluation_jobs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    registry_version_id: Mapped[str] = mapped_column(ForeignKey("registry_versions.id"), nullable=False, index=True)
    baseline_pipeline_id: Mapped[str] = mapped_column(ForeignKey("model_pipelines.id"), nullable=False, index=True)
    dataset_version_id: Mapped[str] = mapped_column(ForeignKey("dataset_versions.id"), nullable=False, index=True)
    state: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    methodology: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    gate_policy: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    hardware_identity: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    requested_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_code: Mapped[str | None] = mapped_column(String(100))
    error_message: Mapped[str | None] = mapped_column(String(500))


class EvaluationResult(Base):
    __tablename__ = "evaluation_results"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    job_id: Mapped[str] = mapped_column(ForeignKey("evaluation_jobs.id"), nullable=False, index=True)
    model_role: Mapped[str] = mapped_column(String(20), nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    evidence_storage_key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    evidence_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    __table_args__ = (UniqueConstraint("job_id", "model_role"),)


class EvaluationDecision(Base):
    __tablename__ = "evaluation_decisions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    job_id: Mapped[str] = mapped_column(ForeignKey("evaluation_jobs.id"), nullable=False, unique=True)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PipelineRevision(TimestampMixin, Base):
    __tablename__ = "pipeline_revisions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    version: Mapped[str] = mapped_column(String(100), nullable=False)
    detection_version_id: Mapped[str] = mapped_column(ForeignKey("registry_versions.id"), nullable=False, index=True)
    recognition_version_id: Mapped[str] = mapped_column(ForeignKey("registry_versions.id"), nullable=False, index=True)
    model_pipeline_id: Mapped[str | None] = mapped_column(ForeignKey("model_pipelines.id"), unique=True)
    detector_path: Mapped[str | None] = mapped_column(Text)
    recognizer_path: Mapped[str | None] = mapped_column(Text)
    detector_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    recognizer_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    failure_reason: Mapped[str | None] = mapped_column(String(500))
    created_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    __table_args__ = (UniqueConstraint("name", "version"), UniqueConstraint("detection_version_id", "recognition_version_id"))


class DeploymentTarget(TimestampMixin, Base):
    __tablename__ = "deployment_targets"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    active_revision_id: Mapped[str | None] = mapped_column(ForeignKey("pipeline_revisions.id"), index=True)
    generation: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class DeploymentEvent(Base):
    __tablename__ = "deployment_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    target_id: Mapped[str] = mapped_column(ForeignKey("deployment_targets.id"), nullable=False, index=True)
    revision_id: Mapped[str] = mapped_column(ForeignKey("pipeline_revisions.id"), nullable=False, index=True)
    previous_revision_id: Mapped[str | None] = mapped_column(ForeignKey("pipeline_revisions.id"), index=True)
    action: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    actor_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    error_message: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class WorkerDeploymentState(TimestampMixin, Base):
    __tablename__ = "worker_deployment_states"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    worker_id: Mapped[str] = mapped_column(String(100), nullable=False)
    target_id: Mapped[str] = mapped_column(ForeignKey("deployment_targets.id"), nullable=False, index=True)
    observed_generation: Mapped[int] = mapped_column(Integer, nullable=False)
    loaded_revision_id: Mapped[str | None] = mapped_column(ForeignKey("pipeline_revisions.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    error_message: Mapped[str | None] = mapped_column(String(500))
    heartbeat_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    __table_args__ = (UniqueConstraint("worker_id", "target_id"),)


class ReviewCandidate(Base):
    __tablename__ = "review_candidates"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    result_id: Mapped[str] = mapped_column(ForeignKey("ocr_results.id"), nullable=False, index=True)
    policy: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    score: Mapped[float | None] = mapped_column(Float)
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    selected_by_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    __table_args__ = (UniqueConstraint("result_id", "policy"),)


def _prevent_immutable_update(_mapper, _connection, target):
    session = object_session(target)
    if session is not None and not session.is_modified(target, include_collections=False):
        return
    raise ValueError("immutable record cannot be modified")


def _prevent_immutable_delete(*_args, **_kwargs):
    raise ValueError("immutable record cannot be deleted")


def _prevent_published_version_update(_mapper, _connection, target):
    history = inspect(target).attrs.state.history
    if (history.deleted and history.deleted[0] == "PUBLISHED") or (not history.has_changes() and target.state == "PUBLISHED"):
        raise ValueError("published dataset version is immutable")


def _prevent_published_sample_change(_mapper, _connection, target):
    session = object_session(target)
    version = session.get(DatasetVersion, target.version_id) if session else None
    if version is not None and version.state == "PUBLISHED":
        raise ValueError("published dataset sample is immutable")


def _prevent_published_version_delete(_mapper, _connection, target):
    if target.state == "PUBLISHED":
        raise ValueError("published dataset version is immutable")


def _validate_training_transition(_mapper, _connection, target):
    history = inspect(target).attrs.state.history
    if not history.has_changes() or not history.deleted:
        return
    allowed = {
        "QUEUED": {"VALIDATING", "CANCELLED"},
        "VALIDATING": {"RUNNING", "FAILED", "CANCEL_REQUESTED", "INTERRUPTED"},
        "RUNNING": {"CANCEL_REQUESTED", "COMPLETED", "FAILED", "INTERRUPTED"},
        "CANCEL_REQUESTED": {"CANCELLED", "FAILED"},
        "CANCELLED": {"QUEUED"}, "FAILED": {"QUEUED"}, "INTERRUPTED": {"QUEUED"},
    }
    if target.state not in allowed.get(history.deleted[0], set()):
        raise ValueError(f"invalid training transition {history.deleted[0]} -> {target.state}")


def _validate_registry_version_update(_mapper, _connection, target):
    inspected=inspect(target)
    immutable=("model_id","version","candidate_id","training_job_id","dataset_version_id","base_model_version","artifact_storage_key","artifact_sha256","training_configuration","software_environment","created_by_id")
    if any(inspected.attrs[name].history.has_changes() for name in immutable):raise ValueError("registry version lineage and artifacts are immutable")
    history=inspected.attrs.state.history
    if history.has_changes() and history.deleted:
        allowed={"REGISTERED":{"EVALUATING"},"EVALUATING":{"EVALUATED","REGISTERED"},"EVALUATED":{"APPROVED","REJECTED"},"APPROVED":{"ARCHIVED"},"REJECTED":{"ARCHIVED"}}
        if target.state not in allowed.get(history.deleted[0],set()):raise ValueError(f"invalid registry transition {history.deleted[0]} -> {target.state}")


for immutable_type in (OcrResult, OcrTextRegion, AnnotationRevision, AnnotationRegion, AnnotationReview, DatasetEvent, TrainingJobEvent, TrainingCheckpoint, TrainingCandidate, EvaluationResult, EvaluationDecision, ReviewCandidate):
    event.listen(immutable_type, "before_update", _prevent_immutable_update)
    event.listen(immutable_type, "before_delete", _prevent_immutable_delete)
event.listen(DatasetVersion, "before_update", _prevent_published_version_update)
event.listen(DatasetVersion, "before_delete", _prevent_published_version_delete)
event.listen(DatasetSample, "before_update", _prevent_published_sample_change)
event.listen(DatasetSample, "before_delete", _prevent_published_sample_change)
event.listen(TrainingJob, "before_update", _validate_training_transition)
event.listen(RegistryVersion, "before_update", _validate_registry_version_update)
