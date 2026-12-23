from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class DatasetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = None
    dataset_type: str


class DatasetUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = None


class DatasetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str; name: str; description: str | None; dataset_type: str; created_by_id: str; created_at: datetime; updated_at: datetime


class VersionCreate(BaseModel):
    annotation_revision_ids: list[str] = []
    random_seed: int = 42
    train_ratio: float = .8
    validation_ratio: float = .1
    test_ratio: float = .1


class RevisionsAdd(BaseModel): annotation_revision_ids: list[str] = Field(min_length=1)


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str; dataset_id: str; version_number: int; state: str; random_seed: int; train_ratio: float; validation_ratio: float; test_ratio: float
    validation_summary: dict[str, Any] | None; manifest_storage_key: str | None; manifest_sha256: str | None; export_storage_key: str | None; export_sha256: str | None
    created_by_id: str; published_by_id: str | None; published_at: datetime | None; created_at: datetime; updated_at: datetime


class SampleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str; annotation_revision_id: str; annotation_region_id: str | None; document_id: str; page_id: str; sample_kind: str; image_storage_key: str; image_sha256: str; label_text: str; label_sha256: str; split: str | None


class TrainingDataCandidate(BaseModel):
    revision_id: str
    annotation_id: str
    document_id: str
    filename: str
    region_count: int
    approved_at: datetime


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str; version_id: str | None; actor_id: str; action: str; detail: dict[str, Any]; created_at: datetime
