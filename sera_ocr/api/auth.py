import secrets
from dataclasses import dataclass

from fastapi import Header, HTTPException, status

from sera_ocr.config import Settings


@dataclass(frozen=True)
class Identity:
    subject: str


def authenticate(settings: Settings, authorization: str | None, user_id: str | None) -> Identity:
    if not settings.require_auth:
        return Identity(user_id or "development-user")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail={"code": "UNAUTHORIZED", "message": "Bearer token required"})
    token = authorization.removeprefix("Bearer ")
    if not secrets.compare_digest(token, settings.api_key):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail={"code": "UNAUTHORIZED", "message": "Invalid bearer token"})
    if not user_id or len(user_id) > 255 or any(ord(char) < 32 for char in user_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail={"code": "INVALID_USER", "message": "X-SERA-User-ID is required"})
    return Identity(user_id)
