import argparse
import logging
import signal
import threading
from pathlib import Path

import uvicorn

from sera_ocr.config import get_settings
from sera_ocr.model_setup import install_pipeline
from sera_ocr.persistence.database import create_session_factory
from sera_ocr.workers.ocr_worker import run
from sera_ocr.training.worker import run as run_training
from sera_ocr.evaluation.worker import run as run_evaluation

def _shutdown_event():
    event=threading.Event()
    def stop(_signum,_frame):
        logging.getLogger(__name__).info("shutdown requested")
        event.set()
    signal.signal(signal.SIGINT,stop);signal.signal(signal.SIGTERM,stop)
    return event


def api() -> None:
    settings = get_settings()
    development = settings.environment.lower() == "development"
    project_root = Path(__file__).resolve().parent.parent
    uvicorn.run(
        "sera_ocr.api.app:create_app",
        factory=True,
        host="0.0.0.0",
        port=8000,
        reload=development,
        reload_dirs=[str(project_root)] if development else None,
        reload_includes=["*.py", "*.html", "*.js", "*.css"] if development else None,
    )


def worker() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    run(get_settings(), once=args.once,stop_event=_shutdown_event())


def training_worker() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    run_training(get_settings(), once=args.once,stop_event=_shutdown_event())


def evaluation_worker() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    run_evaluation(get_settings(), once=args.once,stop_event=_shutdown_event())


def models() -> None:
    parser = argparse.ArgumentParser(description="Install approved local PaddleOCR inference artifacts")
    parser.add_argument("name")
    parser.add_argument("version")
    parser.add_argument("--detector-source", type=Path, required=True)
    parser.add_argument("--recognizer-source", type=Path, required=True)
    args = parser.parse_args()
    settings = get_settings()
    settings.validate_runtime()
    sessions = create_session_factory(settings)
    with sessions() as session:
        pipeline = install_pipeline(session, settings.model_root, args.name, args.version, args.detector_source, args.recognizer_source)
    print(f"Installed model pipeline {pipeline.name} {pipeline.version} ({pipeline.id})")
