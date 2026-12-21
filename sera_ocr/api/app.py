import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import text
from starlette.middleware.trustedhost import TrustedHostMiddleware

from sera_ocr.api.routes import router
from sera_ocr.api.annotation_routes import router as annotation_router
from sera_ocr.api.dataset_routes import router as dataset_router
from sera_ocr.api.training_routes import router as training_router
from sera_ocr.api.evaluation_routes import router as evaluation_router
from sera_ocr.api.deployment_routes import router as deployment_router
from sera_ocr.config import Settings, get_settings
from sera_ocr.persistence.database import create_session_factory
from sera_ocr.storage.local import LocalStorage
from sera_ocr.operations.observability import Metrics, OperationsMiddleware

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    configured = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configured.validate_runtime()
        yield

    app = FastAPI(title=configured.app_name, version="0.1.0", lifespan=lifespan)
    app.state.settings = configured
    app.state.session_factory = create_session_factory(configured)
    app.state.storage = LocalStorage(configured.storage_root)
    app.state.metrics = Metrics()
    app.add_middleware(OperationsMiddleware,metrics=app.state.metrics)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=configured.hosts)
    app.include_router(router)
    app.include_router(annotation_router)
    app.include_router(dataset_router)
    app.include_router(training_router)
    app.include_router(evaluation_router)
    app.include_router(deployment_router)
    app.mount("/static", StaticFiles(directory="sera_ocr/web/static"), name="static")
    templates = Jinja2Templates(directory="sera_ocr/web/templates")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/live",include_in_schema=False)
    def live():return {"status":"ok"}

    @app.get("/ready",include_in_schema=False)
    def ready():
        checks={"database":False,"storage":False}
        try:
            with app.state.session_factory() as session:session.execute(text("SELECT 1"));checks["database"]=True
            probe=configured.storage_root/".readiness";probe.write_bytes(b"ok");probe.unlink();checks["storage"]=True
        except Exception as exc:
            logger.warning("readiness check failed",extra={"error_type":type(exc).__name__})
        code=200 if all(checks.values()) else 503
        return JSONResponse(status_code=code,content={"status":"ready" if code==200 else "not_ready","checks":checks})

    @app.get("/metrics",include_in_schema=False,response_class=PlainTextResponse)
    def metrics():return PlainTextResponse(app.state.metrics.render(),media_type="text/plain; version=0.0.4")

    @app.get("/")
    def playground(request: Request):
        return templates.TemplateResponse(request, "playground.html", {"app_name": configured.app_name, "devices": sorted(configured.devices)})

    @app.get("/annotation-studio")
    def annotation_studio(request: Request):
        return templates.TemplateResponse(request, "annotation_studio.html", {"app_name": configured.app_name})

    @app.get("/datasets")
    def datasets(request: Request):
        return templates.TemplateResponse(request, "datasets.html", {"app_name": configured.app_name})

    @app.get("/training")
    def training(request: Request):
        return templates.TemplateResponse(request, "training.html", {"app_name": configured.app_name})

    @app.get("/registry")
    def registry(request: Request):
        return templates.TemplateResponse(request, "registry.html", {"app_name": configured.app_name})

    @app.get("/deployments")
    def deployments(request: Request):
        return templates.TemplateResponse(request, "deployments.html", {"app_name": configured.app_name})

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        return JSONResponse(status_code=422, content={"error": {"code": "VALIDATION_ERROR", "message": "Request validation failed", "details": exc.errors()}})

    return app
