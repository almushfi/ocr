from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

class RevisionRequest(BaseModel):
    name: str = Field(min_length=1,max_length=160)
    version: str = Field(min_length=1,max_length=100)
    detection_version_id: str
    recognition_version_id: str

class RevisionOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id:str; name:str; version:str; detection_version_id:str; recognition_version_id:str
    model_pipeline_id:str|None; state:str; failure_reason:str|None

class TargetRequest(BaseModel): name:str=Field(min_length=1,max_length=100,pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
class TargetOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id:str; name:str; active_revision_id:str|None; generation:int

class DeployRequest(BaseModel):
    revision_id:str
    expected_generation:int=Field(ge=0)
    smoke_page_id:str
    reason:str=Field(min_length=1,max_length=500)

class EventOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id:str; target_id:str; revision_id:str; previous_revision_id:str|None; action:str; status:str
    actor_id:str; reason:str; evidence:dict; error_message:str|None; created_at:datetime; completed_at:datetime|None

class ReviewPolicyRequest(BaseModel):
    confidence_threshold:float=Field(default=.75,ge=0,le=1)
    random_rate:float=Field(default=.02,ge=0,le=1)
    seed:int=0
    validation_failed_result_ids:list[str]=Field(default_factory=list)

class TargetOcrRequest(BaseModel):
    device:str="cpu"
    preprocessing:dict=Field(default_factory=dict)
