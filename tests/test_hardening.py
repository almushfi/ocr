import asyncio
import json
import threading
from pathlib import Path

import pytest
from fastapi.exceptions import RequestValidationError

from sera_ocr.api.auth import authenticate
from sera_ocr.config import Settings
from sera_ocr.ocr import paddle_adapter
from sera_ocr.ocr.paddle_adapter import EngineCache
from sera_ocr.storage.local import LocalStorage,StorageError


def test_operational_endpoints_headers_and_metrics(client,auth_headers):
    live=client.get("/live");assert live.status_code==200 and live.headers["x-content-type-options"]=="nosniff"
    assert live.headers["x-frame-options"]=="DENY" and live.headers["content-security-policy"].startswith("default-src 'self'")
    assert "img-src 'self' data: blob:" in live.headers["content-security-policy"]
    ready=client.get("/ready");assert ready.status_code==200 and ready.json()["checks"]=={"database":True,"storage":True}
    response=client.get("/health",headers={**auth_headers,"X-Request-ID":"trace-123"});assert response.headers["x-request-id"]=="trace-123"
    metrics=client.get("/metrics");assert "sera_http_requests_total" in metrics.text and 'status="200"' in metrics.text


def test_untrusted_host_is_rejected(client):
    assert client.get("/health",headers={"host":"attacker.invalid"}).status_code==400


def test_validation_error_exception_context_is_json_serializable(app):
    error = RequestValidationError([{
        "type": "value_error",
        "loc": ("body", "value"),
        "msg": "Value error, invalid value",
        "input": "invalid",
        "ctx": {"error": ValueError("invalid value")},
    }])
    handler = app.exception_handlers[RequestValidationError]

    response = asyncio.run(handler(None, error))
    body = json.loads(response.body)

    assert response.status_code == 422
    assert body["error"]["details"][0]["ctx"]["error"] == "invalid value"


@pytest.mark.parametrize("user_id",["", "x"*256, "bad\nvalue", "bad\x00value"])
def test_identity_header_fuzz_is_rejected(settings,user_id):
    with pytest.raises(Exception) as caught:authenticate(settings,"Bearer test-secret",user_id)
    assert caught.value.status_code==400


@pytest.mark.parametrize("key",["../secret","/absolute","a/../../b","C:/windows/system32"])
def test_storage_path_fuzz_cannot_escape(tmp_path,key):
    storage=LocalStorage(tmp_path/"storage")
    with pytest.raises((StorageError,ValueError)):storage.write_bytes(key,b"x")


def test_production_configuration_rejects_weak_auth(tmp_path):
    settings=Settings(database_url="sqlite://",storage_root=tmp_path/"s",model_root=tmp_path/"m",environment="production",api_key="short",require_auth=True)
    with pytest.raises(ValueError,match="strong API key"):settings.validate_runtime()


def test_engine_cache_is_bounded_and_thread_safe(monkeypatch,tmp_path):
    created=[]
    class Fake:
        def __init__(self,detector,recognizer,device="cpu"):created.append((detector,recognizer,device))
    monkeypatch.setattr(paddle_adapter,"PaddleOcrAdapter",Fake);cache=EngineCache(2)
    paths=[]
    for index in range(3):
        detector=tmp_path/f"d{index}";recognizer=tmp_path/f"r{index}";detector.mkdir();recognizer.mkdir();paths.append((detector,recognizer))
    threads=[threading.Thread(target=cache.get,args=(*paths[index%3],"cpu")) for index in range(30)]
    for thread in threads:thread.start()
    for thread in threads:thread.join()
    assert len(cache._items)<=2
