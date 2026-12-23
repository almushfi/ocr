import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, text
from starlette.middleware.trustedhost import TrustedHostMiddleware

from sera_ocr.api.routes import router
from sera_ocr.api.annotation_routes import router as annotation_router
from sera_ocr.api.dataset_routes import router as dataset_router
from sera_ocr.api.training_routes import router as training_router
from sera_ocr.api.evaluation_routes import router as evaluation_router
from sera_ocr.api.deployment_routes import router as deployment_router
from sera_ocr.config import Settings, get_settings
from sera_ocr.persistence.database import create_session_factory
from sera_ocr.persistence.models import ModelPipeline
from sera_ocr.storage.local import LocalStorage
from sera_ocr.operations.observability import Metrics, OperationsMiddleware

logger = logging.getLogger(__name__)
WEB_ROOT = Path(__file__).resolve().parent.parent / "web"
DEFAULT_DOCUMENT = WEB_ROOT.parent.parent / "document.jpg"


def create_app(settings: Settings | None = None) -> FastAPI:
    configured = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configured.validate_runtime()
        yield

    app = FastAPI(title=configured.app_name, version="0.1.0", lifespan=lifespan)
    app.state.settings = configured
    app.state.session_factory = create_session_factory(configured)
    app.state.storage = LocalStorage(configured.storage_root, fsync=configured.storage_fsync)
    app.state.metrics = Metrics()
    app.add_middleware(OperationsMiddleware,metrics=app.state.metrics)
    app.add_middleware(TrustedHostMiddleware,allowed_hosts=configured.hosts)
    app.include_router(router)
    app.include_router(annotation_router)
    app.include_router(dataset_router)
    app.include_router(training_router)
    app.include_router(evaluation_router)
    app.include_router(deployment_router)
    # Resolve web assets from the installed package instead of the caller's
    # working directory. This keeps the UI available when the command is run
    # outside the repository root or from a service manager/container.
    app.mount("/static", StaticFiles(directory=WEB_ROOT / "static"), name="static")
    templates = Jinja2Templates(directory=WEB_ROOT / "templates")

    def ui_context(**values):
        # Development convenience only. Never expose a production API key in
        # HTML, even if a template accidentally renders this value.
        values["app_name"] = configured.app_name
        values["api_key"] = configured.api_key if configured.environment.lower() == "development" else ""
        values["asset_version"] = max(path.stat().st_mtime_ns for path in (WEB_ROOT / "static").iterdir() if path.is_file())
        return values

    if configured.environment.lower() == "development":
        @app.middleware("http")
        async def disable_development_asset_cache(request: Request, call_next):
            response = await call_next(request)
            if request.url.path.startswith("/static/"):
                response.headers["Cache-Control"] = "no-store, max-age=0"
            return response

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/sample-document", include_in_schema=False, response_class=FileResponse)
    def sample_document():
        return FileResponse(DEFAULT_DOCUMENT, media_type="image/jpeg", filename="document.jpg")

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
    def landing(request: Request):
        return templates.TemplateResponse(request, "landing.html", ui_context())

    @app.get("/inference")
    def playground(request: Request):
        with app.state.session_factory() as session:
            pipelines = list(session.scalars(select(ModelPipeline).where(ModelPipeline.is_available.is_(True)).order_by(ModelPipeline.name, ModelPipeline.version)))
        return templates.TemplateResponse(request, "inference.html", ui_context(devices=sorted(configured.devices), pipelines=pipelines))

    @app.get("/annotation-studio")
    def annotation_studio(request: Request):
        return templates.TemplateResponse(request, "annotation_studio.html", ui_context())

    @app.get("/datasets")
    def datasets(request: Request):
        return templates.TemplateResponse(request, "datasets.html", ui_context())

    @app.get("/training")
    def training(request: Request):
        return templates.TemplateResponse(request, "training.html", ui_context())

    @app.get("/fine-tuning")
    def fine_tuning(request: Request):
        return templates.TemplateResponse(request, "training.html", ui_context())

    @app.get("/registry")
    def registry(request: Request):
        return templates.TemplateResponse(request, "registry.html", ui_context())

    @app.get("/deployments")
    def deployments(request: Request):
        return templates.TemplateResponse(request, "deployments.html", ui_context())

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        details = jsonable_encoder(exc.errors(), custom_encoder={Exception: str})
        return JSONResponse(status_code=422, content={"error": {"code": "VALIDATION_ERROR", "message": "Request validation failed", "details": details}})

    return app
