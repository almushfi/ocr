import logging
import time

from sera_ocr.application.services import claim_job, process_job
from sera_ocr.config import Settings
from sera_ocr.ocr.paddle_adapter import EngineCache
from sera_ocr.persistence.database import create_session_factory
from sera_ocr.storage.local import LocalStorage

logger = logging.getLogger(__name__)


def run(settings: Settings, *, once: bool = False) -> None:
    settings.validate_runtime()
    sessions = create_session_factory(settings)
    storage = LocalStorage(settings.storage_root)
    engines = EngineCache(settings.model_cache_size)
    while True:
        with sessions() as session:
            job = claim_job(session)
            job_id = job.id if job else None
        if job_id:
            with sessions() as session:
                process_job(session, storage, engines, job_id)
        elif once:
            return
        else:
            time.sleep(settings.worker_poll_seconds)
        if once:
            return
