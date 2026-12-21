from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class TrainingConfiguration(BaseModel):
    epochs:int=Field(ge=1,le=10000);batch_size:int=Field(ge=1,le=4096);learning_rate:float=Field(gt=0,le=1);warmup_epochs:int=Field(default=0,ge=0,le=1000)
    optimizer:str="Adam";device:str="cpu";gpu_device:int=Field(default=0,ge=0,le=63);evaluation_interval:int=Field(default=1,ge=1);checkpoint_interval:int=Field(default=1,ge=1);data_loader_workers:int=Field(default=0,ge=0,le=128);random_seed:int=Field(default=42,ge=0);early_stopping_patience:int|None=Field(default=None,ge=1,le=1000)


class TrainingCreate(BaseModel):
    dataset_version_id:str;training_type:str;base_assets:dict[str,str];configuration:TrainingConfiguration


class TrainingResume(BaseModel):checkpoint_id:str|None=None


class JobOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id:str;group_id:str|None;dataset_version_id:str;training_type:str;base_asset:str;state:str;configuration:dict[str,Any];environment:dict[str,Any]|None;requested_by_id:str;worker_id:str|None;heartbeat_at:datetime|None;lease_expires_at:datetime|None;started_at:datetime|None;completed_at:datetime|None;current_epoch:int|None;training_loss:float|None;validation_accuracy:float|None;progress:float|None;resume_checkpoint_id:str|None;error_code:str|None;error_message:str|None;created_at:datetime;updated_at:datetime


class EventOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id:str;event_type:str;state:str;message:str|None;data:dict[str,Any];created_at:datetime


class CheckpointOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id:str;epoch:int;weights_sha256:str;optimizer_sha256:str|None;compatibility:dict[str,Any];created_at:datetime


class CandidateOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id:str;job_id:str;training_type:str;status:str;artifact_sha256:str;metadata_sha256:str;created_at:datetime
