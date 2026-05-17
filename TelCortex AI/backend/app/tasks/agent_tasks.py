import logging
import threading
from flask import current_app

logger = logging.getLogger(__name__)


def process_batch_async(batch_id: str):
    """Run batch processing in a background thread with Flask app context."""
    app = current_app._get_current_object()

    def _run():
        with app.app_context():
            from app.orchestrator.engine import process_batch
            try:
                logger.info("Background processing batch %s", batch_id)
                result = process_batch(batch_id)
                logger.info("Batch %s complete: %s", batch_id, result)
            except Exception:
                logger.exception("Batch %s failed", batch_id)

    thread = threading.Thread(target=_run, daemon=True)
    thread.start()
    return thread
