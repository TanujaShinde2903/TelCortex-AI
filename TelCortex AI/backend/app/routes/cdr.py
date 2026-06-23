import io
import csv
import uuid
import time
import logging
from datetime import datetime
from flask import Blueprint, request, current_app
from app.extensions import db, limiter
from app.models.cdr import CDRRecord
from app.services.cdr_simulator import generate_demo_dataset, _ensure_towers
from app.services.stream_simulator import stream_simulator
from app.services.sim_service import seed_sims_from_cdrs
from app.tasks.agent_tasks import process_batch_async
from app.utils.helpers import api_response, paginate_query
from app.utils.auth_decorators import role_required
from app.utils.tenant import get_operator_id

logger = logging.getLogger(__name__)

cdr_bp = Blueprint("cdr", __name__)


@cdr_bp.route("/records", methods=["GET"])
def list_records():
    page = request.args.get("page", 1, type=int)
    per_page = request.args.get("per_page", 50, type=int)
    call_type = request.args.get("call_type")
    status = request.args.get("status")
    batch_id = request.args.get("batch_id")

    oid = get_operator_id()
    query = CDRRecord.query.order_by(CDRRecord.created_at.desc())

    if oid:
        query = query.filter_by(operator_id=oid)
    if call_type:
        query = query.filter_by(call_type=call_type)
    if status:
        query = query.filter_by(status=status)
    if batch_id:
        query = query.filter_by(batch_id=batch_id)

    result = paginate_query(query, page, per_page)
    return api_response(data=result)


@cdr_bp.route("/records/<int:record_id>", methods=["GET"])
def get_record(record_id):
    record = db.session.get(CDRRecord, record_id)
    if not record:
        return api_response(message="Record not found", status=404)
    return api_response(data=record.to_dict())


@cdr_bp.route("/upload", methods=["POST"])
@limiter.limit("20/minute")
@role_required("admin", "network_ops", "fraud_analyst")
def upload_csv():
    if "file" not in request.files:
        return api_response(message="No file provided", status=400)

    file = request.files["file"]
    if not file.filename or not file.filename.endswith(".csv"):
        return api_response(message="File must be a CSV", status=400)

    try:
        batch_id = f"upload-{uuid.uuid4().hex[:12]}"
        raw = file.stream.read()
        for encoding in ("utf-8", "utf-8-sig", "latin-1"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            return api_response(message="Cannot decode file — use UTF-8 or Latin-1 encoding", status=400)

        stream = io.StringIO(text)
        reader = csv.DictReader(stream)

        COLUMN_ALIASES = {
            "caller": "caller_number", "callee": "callee_number",
            "phone_a": "caller_number", "phone_b": "callee_number",
            "source_number": "caller_number", "dest_number": "callee_number",
            "duration": "duration_seconds", "call_duration": "duration_seconds",
            "tower": "cell_tower_id", "tower_id": "cell_tower_id",
            "signal": "signal_strength", "signal_dbm": "signal_strength",
            "quality": "call_quality_score", "quality_score": "call_quality_score",
            "billing": "billing_amount", "amount": "billing_amount", "charge": "billing_amount",
            "international": "is_international",
            "data_usage": "data_usage_mb", "data_mb": "data_usage_mb",
            "type": "call_type",
        }

        row_dicts = []
        skipped = 0
        for raw_row in reader:
            row = {}
            for k, v in raw_row.items():
                if k is None:
                    continue
                clean_key = k.strip().lower().replace(" ", "_")
                canonical = COLUMN_ALIASES.get(clean_key, clean_key)
                row[canonical] = v.strip() if v else ""

            caller = row.get("caller_number", "")
            callee = row.get("callee_number", "")
            if not caller and not callee:
                skipped += 1
                continue

            row_dicts.append({
                "caller_number": caller or "unknown",
                "callee_number": callee or "unknown",
                "call_type": _safe_str(row, "call_type", "voice"),
                "duration_seconds": _safe_int(row, "duration_seconds", 0),
                "start_time": _safe_datetime(row, "start_time"),
                "end_time": _safe_datetime(row, "end_time"),
                "cell_tower_id": _safe_str(row, "cell_tower_id", "TWR-000"),
                "signal_strength": _safe_float(row, "signal_strength", -65.0),
                "call_quality_score": _safe_float(row, "call_quality_score", 3.0),
                "data_usage_mb": _safe_float(row, "data_usage_mb", 0.0),
                "billing_amount": _safe_float(row, "billing_amount", 0.0),
                "is_international": row.get("is_international", "false").lower() in ("true", "1", "yes"),
                "status": _safe_str(row, "status", "completed"),
                "imsi": row.get("imsi") or None,
                "imei": row.get("imei") or None,
                "batch_id": batch_id,
            })

        if not row_dicts:
            return api_response(message=f"No valid records found in CSV ({skipped} rows skipped)", status=400)

        CHUNK = 500
        for start in range(0, len(row_dicts), CHUNK):
            db.session.execute(CDRRecord.__table__.insert(), row_dicts[start:start + CHUNK])
        db.session.commit()

        try:
            _ensure_towers()
        except Exception:
            logger.exception("Tower seeding skipped after CSV upload")

        try:
            seed_sims_from_cdrs(batch_id=batch_id)
        except Exception:
            logger.exception("SIM seeding skipped after CSV upload")

        process_batch_async(batch_id)

        msg = f"Uploaded {len(row_dicts)} records. Processing started."
        if skipped:
            msg += f" ({skipped} rows skipped — missing caller/callee)"
        logger.info("Uploaded %d CDR records (batch: %s, skipped: %d)", len(row_dicts), batch_id, skipped)
        return api_response(
            data={"batch_id": batch_id, "record_count": len(row_dicts), "skipped": skipped},
            message=msg,
        )

    except Exception as e:
        logger.exception("CSV upload failed")
        db.session.rollback()
        return api_response(message=f"Upload failed: {str(e)}", status=500)


@cdr_bp.route("/stream/start", methods=["POST"])
def stream_start():
    rate = 1.0
    if request.is_json and request.json:
        rate = request.json.get("rate", 1.0)
    try:
        rate = float(rate)
    except (TypeError, ValueError):
        rate = 1.0

    app = current_app._get_current_object()
    started = stream_simulator.start(app, rate=rate)
    if not started:
        return api_response(message="Stream is already running", data=stream_simulator.status())
    return api_response(message="Live stream started", data=stream_simulator.status())


@cdr_bp.route("/stream/stop", methods=["POST"])
def stream_stop():
    stopped = stream_simulator.stop()
    if not stopped:
        return api_response(message="Stream is not running", data=stream_simulator.status())
    return api_response(message="Live stream stopping", data=stream_simulator.status())


@cdr_bp.route("/stream/status", methods=["GET"])
def stream_status():
    return api_response(data=stream_simulator.status())


def _safe_str(row: dict, key: str, default: str) -> str:
    val = row.get(key, "").strip()
    return val if val else default


def _safe_int(row: dict, key: str, default: int) -> int:
    val = row.get(key, "").strip()
    if not val:
        return default
    try:
        return int(float(val))
    except (ValueError, TypeError):
        return default


def _safe_float(row: dict, key: str, default: float) -> float:
    val = row.get(key, "").strip()
    if not val:
        return default
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def _safe_datetime(row: dict, key: str):
    val = row.get(key, "").strip()
    if not val:
        return datetime.utcnow() if key == "start_time" else None
    try:
        return datetime.fromisoformat(val.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return datetime.utcnow() if key == "start_time" else None


@cdr_bp.route("/demo", methods=["POST"])
@limiter.limit("10/minute")
def generate_demo():
    num_records = request.json.get("num_records", 200) if request.is_json else 200
    num_records = min(1000, max(10, num_records))
    scenario = None
    if request.is_json and request.json:
        scenario = request.json.get("scenario")

    try:
        batch_id, count = generate_demo_dataset(num_records, scenario=scenario)

        try:
            seed_sims_from_cdrs(batch_id=batch_id)
        except Exception:
            logger.exception("SIM seeding skipped after demo generation")

        process_batch_async(batch_id)

        logger.info("Generated %d demo CDR records (batch: %s)", count, batch_id)
        return api_response(
            data={"batch_id": batch_id, "record_count": count},
            message=f"Generated {count} demo records. Processing started.",
        )
    except Exception as e:
        logger.exception("Demo generation failed")
        db.session.rollback()
        return api_response(message="Demo generation failed", error=str(e), status=500)


@cdr_bp.route("/reset", methods=["POST"])
@role_required("admin")
def reset_data():
    from app.models.agent_result import AgentResult
    from app.models.alert import Alert
    from app.models.network_metric import NetworkMetric
    from app.models.subscriber_profile import SubscriberProfile
    from app.models.ticket import Ticket
    from app.models.churn_ml_models import SubscriberChurnScore, ModelMetrics
    from app.services.churn_scoring_service import _set_cached_model

    stream_simulator.stop()

    last_err = None
    for attempt in range(1, 4):
        try:
            db.session.rollback()
            Ticket.query.delete()
            AgentResult.query.delete()
            Alert.query.delete()
            NetworkMetric.query.delete()
            SubscriberProfile.query.delete()
            CDRRecord.query.delete()
            SubscriberChurnScore.query.delete()
            ModelMetrics.query.delete()
            db.session.commit()
            _set_cached_model(None, None)
            logger.info("All data reset successfully (including churn model)")
            return api_response(message="All data cleared successfully")
        except Exception as e:
            last_err = e
            db.session.rollback()
            if attempt < 3:
                logger.warning("Reset attempt %d/3 failed (database locked?), retrying in 2s…", attempt)
                time.sleep(2)

    logger.exception("Reset failed after 3 attempts")
    return api_response(message="Reset failed", error=str(last_err), status=500)


@cdr_bp.route("/stats", methods=["GET"])
def cdr_stats():
    from sqlalchemy import func

    oid = get_operator_id()
    base_q = CDRRecord.query
    if oid:
        base_q = base_q.filter_by(operator_id=oid)

    total = base_q.count()
    by_type_q = db.session.query(CDRRecord.call_type, func.count(CDRRecord.id)).group_by(CDRRecord.call_type)
    by_status_q = db.session.query(CDRRecord.status, func.count(CDRRecord.id)).group_by(CDRRecord.status)
    intl_q = base_q.filter_by(is_international=True)
    avg_dur_q = db.session.query(func.avg(CDRRecord.duration_seconds))
    avg_qual_q = db.session.query(func.avg(CDRRecord.call_quality_score))
    if oid:
        by_type_q = by_type_q.filter(CDRRecord.operator_id == oid)
        by_status_q = by_status_q.filter(CDRRecord.operator_id == oid)
        avg_dur_q = avg_dur_q.filter(CDRRecord.operator_id == oid)
        avg_qual_q = avg_qual_q.filter(CDRRecord.operator_id == oid)

    by_type = dict(by_type_q.all())
    by_status = dict(by_status_q.all())
    intl_count = intl_q.count()
    avg_duration = avg_dur_q.scalar() or 0
    avg_quality = avg_qual_q.scalar() or 0

    return api_response(data={
        "total_records": total,
        "by_type": by_type,
        "by_status": by_status,
        "international_count": intl_count,
        "avg_duration_seconds": round(avg_duration, 1),
        "avg_quality_score": round(avg_quality, 2),
    })
