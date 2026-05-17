"""One-time / optional demo CDRs per row in ``operators`` (no hardcoded operator ids)."""
import logging
import os

from app.extensions import db
from app.models.cdr import CDRRecord
from app.models.operator import Operator
from app.services.cdr_simulator import generate_demo_dataset, SCENARIO_MIX
from app.services.sim_service import seed_sims_from_cdrs
from app.tasks.agent_tasks import process_batch_async

logger = logging.getLogger(__name__)

_SCENARIO_KEYS_SORTED = sorted(SCENARIO_MIX.keys())


def seed_operator_demo_data() -> dict:
    """Generate a small demo dataset for each operator and queue batch processing.

    Control with env ``SEED_OPERATOR_DEMO``:
    - ``0`` / ``false`` / ``no``: skip entirely
    - ``1`` / ``true`` / ``yes``: run even if tenant-scoped CDRs already exist (still idempotent on SIM ICCID)
    - unset: run only when no CDR with ``operator_id != 'default'`` exists yet

    ``DEMO_RECORDS_PER_OPERATOR`` (default 80, clamped 10..500) sets batch size per operator.
    """
    flag = os.environ.get("SEED_OPERATOR_DEMO", "").strip().lower()
    if flag in ("0", "false", "no"):
        return {"skipped": True, "reason": "SEED_OPERATOR_DEMO disabled"}

    force = flag in ("1", "true", "yes")
    if not force and db.session.query(CDRRecord.id).filter(CDRRecord.operator_id != "default").first():
        return {"skipped": True, "reason": "tenant-scoped CDRs already exist"}

    operators = Operator.query.order_by(Operator.id).all()
    if not operators:
        return {"skipped": True, "reason": "no operators in DB"}

    n_per = int(os.environ.get("DEMO_RECORDS_PER_OPERATOR", "80"))
    n_per = max(10, min(500, n_per))

    batches: list[dict] = []
    for i, op in enumerate(operators):
        scenario = _SCENARIO_KEYS_SORTED[i % len(_SCENARIO_KEYS_SORTED)]
        batch_id, count = generate_demo_dataset(n_per, scenario=scenario, operator_id=op.id)
        try:
            seed_sims_from_cdrs(batch_id=batch_id)
        except Exception:
            logger.exception("SIM seed skipped for batch %s", batch_id)
        process_batch_async(batch_id)
        batches.append({
            "operator_id": op.id,
            "batch_id": batch_id,
            "records": count,
            "scenario": scenario,
        })
        logger.info("Queued demo batch %s for operator %s (%d records)", batch_id, op.id, count)

    return {"skipped": False, "batches": batches, "operators": len(operators)}
