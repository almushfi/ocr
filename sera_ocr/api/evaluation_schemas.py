from datetime import datetime
from typing import Any
from pydantic import BaseModel,ConfigDict,Field

class RegisterRequest(BaseModel):candidate_id:str;model_name:str=Field(min_length=1,max_length=160);version:str=Field(min_length=1,max_length=100)
class EvaluationRequest(BaseModel):registry_version_id:str;baseline_pipeline_id:str;gate_policy:dict[str,Any];preprocessing:dict[str,Any]={}
class DecisionRequest(BaseModel):approve:bool;reason:str|None=None
class RegistryModelOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id:str;name:str;model_type:str;architecture:str;created_by_id:str;created_at:datetime;updated_at:datetime
class RegistryVersionOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id:str;model_id:str;version:str;candidate_id:str;training_job_id:str;dataset_version_id:str;base_model_version:str;state:str;artifact_sha256:str;training_configuration:dict[str,Any];software_environment:dict[str,Any];evaluation_metrics:dict[str,Any]|None;gate_status:str|None;created_by_id:str;approved_by_id:str|None;approved_at:datetime|None;rejection_reason:str|None;created_at:datetime;updated_at:datetime
class EvaluationOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id:str;registry_version_id:str;baseline_pipeline_id:str;dataset_version_id:str;state:str;methodology:dict[str,Any];gate_policy:dict[str,Any];hardware_identity:dict[str,Any]|None;requested_by_id:str;started_at:datetime|None;completed_at:datetime|None;error_code:str|None;error_message:str|None;created_at:datetime;updated_at:datetime
