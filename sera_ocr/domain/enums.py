from enum import StrEnum


class DocumentStatus(StrEnum):
    ACCEPTED = "ACCEPTED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class OcrJobStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class Role(StrEnum):
    ADMINISTRATOR = "ADMINISTRATOR"
    AI_ENGINEER = "AI_ENGINEER"
    ANNOTATOR = "ANNOTATOR"
    REVIEWER = "REVIEWER"
    VIEWER = "VIEWER"


class AnnotationState(StrEnum):
    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    SUPERSEDED = "SUPERSEDED"


class AnnotationPurpose(StrEnum):
    OCR_TRANSCRIPTION = "OCR_TRANSCRIPTION"
    BUSINESS_FIELD = "BUSINESS_FIELD"


class AnnotationRegionStatus(StrEnum):
    NORMAL = "NORMAL"
    ILLEGIBLE = "ILLEGIBLE"
    IGNORED = "IGNORED"


class ReviewDecision(StrEnum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class DatasetType(StrEnum):
    DETECTION = "DETECTION"
    RECOGNITION = "RECOGNITION"
    COMBINED = "COMBINED"


class DatasetVersionState(StrEnum):
    DRAFT = "DRAFT"
    VALIDATED = "VALIDATED"
    PUBLISHED = "PUBLISHED"


class DatasetSplit(StrEnum):
    TRAIN = "TRAIN"
    VALIDATION = "VALIDATION"
    TEST = "TEST"


class TrainingType(StrEnum):
    DETECTION = "DETECTION"
    RECOGNITION = "RECOGNITION"


class TrainingJobState(StrEnum):
    QUEUED = "QUEUED"
    VALIDATING = "VALIDATING"
    RUNNING = "RUNNING"
    CANCEL_REQUESTED = "CANCEL_REQUESTED"
    CANCELLED = "CANCELLED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    INTERRUPTED = "INTERRUPTED"


class EvaluationState(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class RegistryVersionState(StrEnum):
    REGISTERED = "REGISTERED"
    EVALUATING = "EVALUATING"
    EVALUATED = "EVALUATED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    ACTIVE = "ACTIVE"
    ARCHIVED = "ARCHIVED"


class PipelineRevisionState(StrEnum):
    PREPARING = "PREPARING"
    AVAILABLE = "AVAILABLE"
    FAILED = "FAILED"


class DeploymentAction(StrEnum):
    ACTIVATE = "ACTIVATE"
    ROLLBACK = "ROLLBACK"


class DeploymentStatus(StrEnum):
    PENDING = "PENDING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class ReviewCandidateStatus(StrEnum):
    QUEUED = "QUEUED"
    RESOLVED = "RESOLVED"
