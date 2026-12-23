from functools import lru_cache
from pathlib import Path
import json

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SERA_", env_file=".env", extra="ignore")

    app_name: str = "SERA OCR"
    environment: str = "development"
    database_url: str
    storage_root: Path = Path(".sera-data")
    storage_fsync: bool = True
    model_root: Path = Path("models")
    api_key: str = Field(default="", repr=False)
    require_auth: bool = True
    max_upload_bytes: int = 20 * 1024 * 1024
    max_pdf_pages: int = 50
    max_image_pixels: int = 40_000_000
    pdf_render_dpi: int = 120
    worker_poll_seconds: float = 0.1
    model_cache_size: int = 2
    ocr_devices: str = "cpu"
    role_assignments: str = "{}"
    training_runtime_root: Path = Path("training/PaddleOCR")
    training_assets: str = "{}"
    training_devices: str = "cpu"
    training_max_concurrency: int = 1
    training_lease_seconds: int = 120
    training_min_free_bytes: int = 1_073_741_824
    training_log_limit: int = 2000
    trusted_hosts: str = "localhost,127.0.0.1,testserver"
    graceful_shutdown_seconds: int = 30

    @field_validator("storage_root", "model_root", "training_runtime_root", mode="after")
    @classmethod
    def absolute_path(cls, value: Path) -> Path:
        return value.expanduser().resolve()

    def validate_runtime(self) -> None:
        if self.require_auth and not self.api_key:
            raise ValueError("SERA_API_KEY is required when SERA_REQUIRE_AUTH=true")
        if self.max_upload_bytes <= 0 or self.max_pdf_pages <= 0 or self.max_image_pixels <= 0:
            raise ValueError("upload limits must be positive")
        if not self.devices or not self.devices.issubset({"cpu", "gpu"}):
            raise ValueError("SERA_OCR_DEVICES must be a comma-separated subset of cpu,gpu")
        self.roles_for("__validation__")
        if self.training_max_concurrency < 1 or self.training_lease_seconds < 10 or self.training_log_limit < 100:
            raise ValueError("training concurrency, lease, and log limits are invalid")
        if self.graceful_shutdown_seconds < 1 or not self.hosts:
            raise ValueError("graceful shutdown and trusted hosts configuration is invalid")
        if self.environment.lower() == "production":
            if not self.require_auth or len(self.api_key) < 32 or self.api_key.lower() in {"change-me","changeme"}:
                raise ValueError("production requires authentication and a strong API key")
            if "*" in self.hosts:
                raise ValueError("wildcard trusted hosts are forbidden in production")

    @property
    def devices(self) -> set[str]:
        return {value.strip().lower() for value in self.ocr_devices.split(",") if value.strip()}

    def roles_for(self, subject: str) -> set[str]:
        from sera_ocr.domain.enums import Role

        try:
            assignments = json.loads(self.role_assignments)
        except json.JSONDecodeError as exc:
            raise ValueError("SERA_ROLE_ASSIGNMENTS must be valid JSON") from exc
        if not isinstance(assignments, dict):
            raise ValueError("SERA_ROLE_ASSIGNMENTS must be a JSON object")
        valid = {role.value for role in Role}
        for assigned_subject, assigned_roles in assignments.items():
            if not isinstance(assigned_subject, str) or not isinstance(assigned_roles, list) or not all(isinstance(item, str) for item in assigned_roles):
                raise ValueError("each role assignment must map a subject to a list of role names")
            if not {item.upper() for item in assigned_roles}.issubset(valid):
                raise ValueError("SERA_ROLE_ASSIGNMENTS contains an unknown role")
        raw = assignments.get(subject, assignments.get("*", [Role.VIEWER]))
        roles = {item.upper() for item in raw}
        return roles

    @property
    def enabled_training_devices(self) -> set[str]:
        return {value.strip().lower() for value in self.training_devices.split(",") if value.strip()}

    @property
    def hosts(self) -> list[str]:
        return [value.strip() for value in self.trusted_hosts.split(",") if value.strip()]

    def training_asset_catalog(self) -> dict:
        try:
            value = json.loads(self.training_assets)
        except json.JSONDecodeError as exc:
            raise ValueError("SERA_TRAINING_ASSETS must be valid JSON") from exc
        if not isinstance(value, dict):
            raise ValueError("SERA_TRAINING_ASSETS must be a JSON object")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
