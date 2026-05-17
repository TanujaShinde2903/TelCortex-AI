import time
import uuid
import random
import logging
import threading
from datetime import datetime

from app.extensions import db, socketio
from app.models.cdr import CDRRecord
from app.services.cdr_simulator import (
    generate_normal_cdr,
    generate_fraud_cdr,
    generate_anomaly_cdr,
    generate_revenue_leak_cdr,
)

logger = logging.getLogger(__name__)

_GENERATORS = [
    (generate_normal_cdr, 0.70),
    (generate_fraud_cdr, 0.10),
    (generate_anomaly_cdr, 0.10),
    (generate_revenue_leak_cdr, 0.10),
]
_GEN_FUNCS = [g[0] for g in _GENERATORS]
_GEN_WEIGHTS = [g[1] for g in _GENERATORS]


class CDRStreamSimulator:
    def __init__(self):
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._batch_id: str | None = None
        self._records_generated = 0
        self._started_at: float | None = None
        self._rate = 1.0

    def start(self, app, rate: float = 1.0):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return False

            self._stop_event.clear()
            self._rate = max(0.1, min(10.0, rate))
            self._batch_id = f"stream-{uuid.uuid4().hex[:12]}"
            self._records_generated = 0
            self._started_at = time.time()

            self._thread = threading.Thread(
                target=self._run,
                args=(app,),
                daemon=True,
            )
            self._thread.start()
            return True

    def stop(self):
        with self._lock:
            if not self._thread or not self._thread.is_alive():
                return False
            self._stop_event.set()
            return True

    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and not self._stop_event.is_set())

    def status(self) -> dict:
        running = self.is_running()
        elapsed = (time.time() - self._started_at) if self._started_at and running else 0
        return {
            "running": running,
            "batch_id": self._batch_id,
            "records_generated": self._records_generated,
            "elapsed_seconds": round(elapsed, 1),
            "rate": self._rate,
        }

    def _run(self, app):
        with app.app_context():
            logger.info("Stream started — batch %s, rate %.1f CDR/s", self._batch_id, self._rate)
            socketio.emit("stream_event", {
                "type": "stream_started",
                "batch_id": self._batch_id,
                "rate": self._rate,
                "timestamp": time.time(),
            })

            interval = 1.0 / self._rate
            base_time = datetime.utcnow()

            while not self._stop_event.is_set():
                try:
                    gen_fn = random.choices(_GEN_FUNCS, weights=_GEN_WEIGHTS, k=1)[0]
                    record: CDRRecord = gen_fn(base_time, self._batch_id, None)

                    db.session.add(record)
                    db.session.commit()

                    cdr_dict = record.to_dict()

                    from app.orchestrator.engine import process_cdr_record
                    process_cdr_record(record.id, self._batch_id)

                    self._records_generated += 1

                    socketio.emit("stream_event", {
                        "type": "cdr_generated",
                        "cdr": cdr_dict,
                        "batch_id": self._batch_id,
                        "seq": self._records_generated,
                        "timestamp": time.time(),
                    })

                except Exception:
                    logger.exception("Stream error generating CDR #%d", self._records_generated + 1)
                    db.session.rollback()

                self._stop_event.wait(timeout=interval)

            logger.info("Stream stopped — %d records generated", self._records_generated)
            socketio.emit("stream_event", {
                "type": "stream_stopped",
                "batch_id": self._batch_id,
                "records_generated": self._records_generated,
                "timestamp": time.time(),
            })


stream_simulator = CDRStreamSimulator()
