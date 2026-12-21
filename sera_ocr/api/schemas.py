from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody


class PipelineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    version: str
    is_available: bool


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    document_id: str
    pipeline_id: str
    pipeline_revision_id: str | None
    status: str
    device: str
    preprocessing: dict[str, Any]
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    error_code: str | None
    error_message: str | None


class ExistingDocumentJobRequest(BaseModel):
    pipeline_id: str
    device: str = "cpu"
    preprocessing: dict[str, Any] = Field(default_factory=dict)


class RegionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    sequence: int
    polygon: list[list[float]]
    text: str
    confidence: float


class PageResultResponse(BaseModel):
    id: str
    page_id: str
    page_number: int
    width: int
    height: int
    inference_ms: float
    average_confidence: float | None
    regions: list[RegionResponse]


class JobResultsResponse(BaseModel):
    job_id: str
    document_id: str
    pipeline_id: str
    status: str
    pages: list[PageResultResponse]


class DocumentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    original_filename: str
    media_type: str
    sha256: str
    byte_size: int
    page_count: int
    status: str
    created_at: datetime


class DocumentListResponse(BaseModel):
    items: list[DocumentSummary]
    page: int
    page_size: int
    total: int


class DocumentDetail(DocumentSummary):
    jobs: list[JobResponse] = Field(default_factory=list)
