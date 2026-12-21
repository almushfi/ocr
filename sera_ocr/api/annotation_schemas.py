from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from sera_ocr.domain.enums import AnnotationPurpose, AnnotationRegionStatus, ReviewDecision


class AnnotationRegionInput(BaseModel):
    source_region_id: str | None = None
    polygon: list[list[float]]
    transcription: str = Field(max_length=10_000)
    status: AnnotationRegionStatus = AnnotationRegionStatus.NORMAL


class AnnotationCreateRequest(BaseModel):
    source_result_id: str
    purpose: AnnotationPurpose = AnnotationPurpose.OCR_TRANSCRIPTION


class AnnotationUpdateRequest(BaseModel):
    expected_version: int = Field(ge=1)
    regions: list[AnnotationRegionInput] = Field(max_length=10_000)
    note: str | None = Field(default=None, max_length=500)


class AnnotationTransitionRequest(BaseModel):
    expected_version: int = Field(ge=1)


class AnnotationReviewRequest(AnnotationTransitionRequest):
    decision: ReviewDecision
    reason: str | None = Field(default=None, max_length=500)


class AnnotationRejectRequest(AnnotationTransitionRequest):
    reason: str = Field(min_length=1, max_length=500)


class AnnotationRegionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    source_region_id: str | None
    sequence: int
    polygon: list[list[float]]
    transcription: str
    status: str
    crop_sha256: str | None
    source_confidence: float | None = None
    crop_url: str | None = None


class AnnotationRevisionResponse(BaseModel):
    id: str
    revision_number: int
    parent_revision_id: str | None
    author_id: str
    purpose: str
    note: str | None
    created_at: datetime
    regions: list[AnnotationRegionResponse]


class AnnotationReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    revision_id: str
    reviewer_id: str
    decision: str
    reason: str | None
    created_at: datetime


class AnnotationResponse(BaseModel):
    id: str
    source_result_id: str
    document_id: str
    page_id: str
    page_number: int
    page_width: int
    page_height: int
    page_rotation: int
    state: str
    purpose: str
    version: int
    current_revision_id: str | None
    created_by_id: str
    supersedes_id: str | None
    created_at: datetime
    updated_at: datetime
    current_revision: AnnotationRevisionResponse | None
    revision_history: list[AnnotationRevisionResponse]
    reviews: list[AnnotationReviewResponse]
