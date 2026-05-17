import hashlib
import logging
from datetime import datetime, timedelta

from sqlalchemy import or_

from app.extensions import db, socketio
from app.models.sim_card import SIMCard

logger = logging.getLogger(__name__)


def provision_sim(data: dict) -> tuple:
    iccid = data.get("iccid", "").strip()
    if not iccid:
        return None, "iccid is required"

    existing = SIMCard.query.filter_by(iccid=iccid).first()
    if existing:
        return None, f"SIM with ICCID {iccid} already exists"

    sim = SIMCard(
        iccid=iccid,
        imsi=data.get("imsi"),
        msisdn=data.get("msisdn"),
        sim_type=data.get("sim_type", "physical"),
        status="inactive",
        subscriber_id=data.get("subscriber_id"),
        operator_id=data.get("operator_id") or "default",
    )
    db.session.add(sim)
    db.session.commit()

    socketio.emit("sim_event", {"type": "sim_provisioned", "sim": sim.to_dict()})
    logger.info("Provisioned SIM %s (type=%s)", iccid, sim.sim_type)
    return sim, None


def activate_sim(iccid: str) -> tuple:
    sim = SIMCard.query.filter_by(iccid=iccid).first()
    if not sim:
        return None, "SIM not found"
    if sim.status == "blocked":
        return None, "Cannot activate a blocked SIM"

    sim.status = "active"
    sim.activated_at = datetime.utcnow()
    db.session.commit()

    socketio.emit("sim_event", {"type": "sim_activated", "sim": sim.to_dict()})
    logger.info("Activated SIM %s", iccid)
    return sim, None


def suspend_sim(iccid: str, reason: str = "") -> tuple:
    sim = SIMCard.query.filter_by(iccid=iccid).first()
    if not sim:
        return None, "SIM not found"

    sim.status = "suspended"
    sim.suspended_at = datetime.utcnow()
    if reason:
        sim.blocked_reason = reason
    db.session.commit()

    socketio.emit("sim_event", {"type": "sim_suspended", "sim": sim.to_dict()})
    logger.info("Suspended SIM %s: %s", iccid, reason)
    return sim, None


def block_sim(iccid: str, reason: str = "") -> tuple:
    sim = SIMCard.query.filter_by(iccid=iccid).first()
    if not sim:
        return None, "SIM not found"

    sim.status = "blocked"
    sim.blocked_at = datetime.utcnow()
    sim.blocked_reason = reason or "Blocked by system"
    db.session.commit()

    socketio.emit("sim_event", {"type": "sim_blocked", "sim": sim.to_dict()})
    logger.info("Blocked SIM %s: %s", iccid, reason)
    return sim, None


def deactivate_sim(iccid: str) -> tuple:
    sim = SIMCard.query.filter_by(iccid=iccid).first()
    if not sim:
        return None, "SIM not found"

    sim.status = "deactivated"
    db.session.commit()

    socketio.emit("sim_event", {"type": "sim_deactivated", "sim": sim.to_dict()})
    logger.info("Deactivated SIM %s", iccid)
    return sim, None


def get_sim_status(identifier: str) -> dict | None:
    sim = SIMCard.query.filter(
        or_(SIMCard.iccid == identifier, SIMCard.msisdn == identifier, SIMCard.imsi == identifier)
    ).first()
    return sim.to_dict() if sim else None


def get_sims(page=1, per_page=50, status=None, sim_type=None, search=None, operator_id=None):
    query = SIMCard.query.order_by(SIMCard.created_at.desc())

    if operator_id and operator_id != "default":
        query = query.filter(SIMCard.operator_id == operator_id)
    if status:
        query = query.filter(SIMCard.status == status)
    if sim_type:
        query = query.filter(SIMCard.sim_type == sim_type)
    if search:
        like = f"%{search}%"
        query = query.filter(
            or_(SIMCard.iccid.ilike(like), SIMCard.msisdn.ilike(like), SIMCard.imsi.ilike(like))
        )

    page = max(1, page)
    per_page = min(100, max(1, per_page))
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)

    return {
        "items": [s.to_dict() for s in pagination.items],
        "total": pagination.total,
        "page": pagination.page,
        "per_page": pagination.per_page,
        "pages": pagination.pages,
        "has_next": pagination.has_next,
        "has_prev": pagination.has_prev,
    }


def get_sim_stats() -> dict:
    from sqlalchemy import func
    by_status = dict(
        db.session.query(SIMCard.status, func.count(SIMCard.id))
        .group_by(SIMCard.status).all()
    )
    by_type = dict(
        db.session.query(SIMCard.sim_type, func.count(SIMCard.id))
        .group_by(SIMCard.sim_type).all()
    )
    total = SIMCard.query.count()
    return {"total": total, "by_status": by_status, "by_type": by_type}


def block_sim_for_action(action) -> None:
    """Called from action_engine when a block_sim action is executed."""
    details = action.details or {}
    description = details.get("description", "")

    from app.models.cdr import CDRRecord
    if action.alert and action.alert.cdr_id:
        cdr = db.session.get(CDRRecord, action.alert.cdr_id)
        if cdr:
            imsi = getattr(cdr, "imsi", None)
            if imsi:
                sim = SIMCard.query.filter_by(imsi=imsi).first()
                if sim:
                    block_sim(sim.iccid, reason=f"Auto-blocked: {description}")
                    return

    logger.info("No matching SIM found for block_sim action %d", action.id)


# ── SIM seeding from CDR data ───────────────────────────────────────────

def _iccid_for(imsi: str | None, imei: str | None, msisdn: str | None) -> str:
    """Build a deterministic 19-digit ICCID with the India ITU-T prefix 8991xx.

    Real ICCIDs follow ITU-T E.118: 89 (telecom) + country code (91 for India)
    + issuer identifier + subscriber number + Luhn check digit. We approximate
    by deriving 14 stable hex-decimal digits from the IMSI/IMEI/MSISDN.
    """
    seed = f"{imsi or ''}|{imei or ''}|{msisdn or ''}".encode()
    digest = hashlib.sha256(seed).hexdigest()
    digits = "".join(ch for ch in digest if ch.isdigit())
    while len(digits) < 14:
        digits += "0"
    return f"89910{digits[:14]}"


def _sim_status_bucket(seed: str) -> str:
    """Deterministic 92/5/3 split between active/suspended/blocked."""
    bucket = int(hashlib.sha256(f"status|{seed}".encode()).hexdigest()[:4], 16) % 100
    if bucket < 92:
        return "active"
    if bucket < 97:
        return "suspended"
    return "blocked"


def _sim_type_bucket(seed: str) -> str:
    bucket = int(hashlib.sha256(f"type|{seed}".encode()).hexdigest()[:4], 16) % 100
    return "esim" if bucket < 20 else "physical"


def seed_sims_from_cdrs(batch_id: str | None = None) -> dict:
    """Provision a SIM card for every distinct subscriber seen in CDR data.

    Idempotent: skips ICCIDs and IMSIs that already exist. If ``batch_id`` is
    provided, only that batch's CDRs are scanned; otherwise all CDRs are scanned.

    Returns a summary dict suitable for an API response.
    """
    from app.models.cdr import CDRRecord

    query = db.session.query(
        CDRRecord.caller_number,
        CDRRecord.imsi,
        CDRRecord.imei,
        CDRRecord.operator_id,
    ).filter(CDRRecord.caller_number.isnot(None))
    if batch_id:
        query = query.filter(CDRRecord.batch_id == batch_id)

    seen: dict[tuple[str, str], tuple[str | None, str | None]] = {}
    for caller, imsi, imei, op_id in query.distinct().all():
        if not caller or caller == "unknown":
            continue
        oid = op_id or "default"
        key = (caller, oid)
        if key not in seen:
            seen[key] = (imsi, imei)

    if not seen:
        return {"created": 0, "skipped": 0, "total_subscribers": 0}

    msisdns = list({k[0] for k in seen})
    existing_pairs = {
        (s.msisdn, s.operator_id)
        for s in SIMCard.query.filter(SIMCard.msisdn.in_(msisdns)).all()
        if s.msisdn
    }
    existing_iccids = {s.iccid for s in SIMCard.query.with_entities(SIMCard.iccid).all()}

    new_sims: list[SIMCard] = []
    skipped = 0
    now = datetime.utcnow()

    for (msisdn, oid), (imsi, imei) in seen.items():
        if (msisdn, oid) in existing_pairs:
            skipped += 1
            continue

        iccid = _iccid_for(imsi, imei, msisdn)
        if iccid in existing_iccids:
            skipped += 1
            continue
        existing_iccids.add(iccid)

        status = _sim_status_bucket(msisdn)
        sim_type = _sim_type_bucket(msisdn)

        sim = SIMCard(
            iccid=iccid,
            imsi=imsi,
            msisdn=msisdn,
            sim_type=sim_type,
            status=status,
            subscriber_id=msisdn,
            operator_id=oid,
            activated_at=now - timedelta(days=int(hashlib.sha256(msisdn.encode()).hexdigest()[:4], 16) % 720),
            suspended_at=now if status == "suspended" else None,
            blocked_at=now if status == "blocked" else None,
            blocked_reason=(
                "Suspended for non-payment" if status == "suspended"
                else "Blocked due to fraud risk" if status == "blocked"
                else None
            ),
        )
        new_sims.append(sim)

    if new_sims:
        db.session.add_all(new_sims)
        db.session.commit()
        try:
            socketio.emit("sim_event", {
                "type": "sims_seeded",
                "count": len(new_sims),
                "batch_id": batch_id,
            })
        except Exception:
            logger.debug("socket emit failed for sims_seeded", exc_info=True)
        logger.info(
            "Seeded %d SIMs from CDRs (batch=%s, skipped=%d existing)",
            len(new_sims), batch_id, skipped,
        )

    return {
        "created": len(new_sims),
        "skipped": skipped,
        "total_subscribers": len(seen),
    }
