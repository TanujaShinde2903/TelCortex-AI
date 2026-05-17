import hashlib
import random
import uuid
from datetime import datetime, timedelta
from app.extensions import db
from app.models.cdr import CDRRecord
from app.models.network_metric import NetworkMetric
from app.models.tower import Tower


TOWER_IDS = [f"TWR-{str(i).zfill(3)}" for i in range(1, 21)]

TOWER_GEO = {
    "TWR-001": {"name": "Mumbai BKC",                  "lat": 19.0596, "lng": 72.8656, "region": "Mumbai"},
    "TWR-002": {"name": "Mumbai Andheri East",         "lat": 19.1136, "lng": 72.8697, "region": "Mumbai"},
    "TWR-003": {"name": "Delhi Connaught Place",       "lat": 28.6315, "lng": 77.2167, "region": "Delhi"},
    "TWR-004": {"name": "Delhi Saket",                 "lat": 28.5245, "lng": 77.2066, "region": "Delhi"},
    "TWR-005": {"name": "Bangalore Whitefield",        "lat": 12.9698, "lng": 77.7500, "region": "Bangalore"},
    "TWR-006": {"name": "Bangalore Koramangala",       "lat": 12.9352, "lng": 77.6245, "region": "Bangalore"},
    "TWR-007": {"name": "Hyderabad HITEC City",        "lat": 17.4435, "lng": 78.3772, "region": "Hyderabad"},
    "TWR-008": {"name": "Hyderabad Gachibowli",        "lat": 17.4401, "lng": 78.3489, "region": "Hyderabad"},
    "TWR-009": {"name": "Chennai T-Nagar",             "lat": 13.0418, "lng": 80.2341, "region": "Chennai"},
    "TWR-010": {"name": "Chennai OMR",                 "lat": 12.8956, "lng": 80.2267, "region": "Chennai"},
    "TWR-011": {"name": "Kolkata Salt Lake",           "lat": 22.5857, "lng": 88.4172, "region": "Kolkata"},
    "TWR-012": {"name": "Pune Hinjewadi",              "lat": 18.5912, "lng": 73.7389, "region": "Pune"},
    "TWR-013": {"name": "Pune Kharadi",                "lat": 18.5515, "lng": 73.9377, "region": "Pune"},
    "TWR-014": {"name": "Ahmedabad SG Highway",        "lat": 23.0301, "lng": 72.5097, "region": "Ahmedabad"},
    "TWR-015": {"name": "Jaipur MI Road",              "lat": 26.9183, "lng": 75.8073, "region": "Jaipur"},
    "TWR-016": {"name": "Lucknow Hazratganj",          "lat": 26.8540, "lng": 80.9489, "region": "Lucknow"},
    "TWR-017": {"name": "Gurugram Cyber City",         "lat": 28.4951, "lng": 77.0890, "region": "Gurugram"},
    "TWR-018": {"name": "Noida Sector-62",             "lat": 28.6271, "lng": 77.3717, "region": "Noida"},
    "TWR-019": {"name": "Goa Panaji",                  "lat": 15.4909, "lng": 73.8278, "region": "Goa"},
    "TWR-020": {"name": "Kochi Infopark",              "lat": 10.0103, "lng": 76.3618, "region": "Kochi"},
}
AREA_CODES = ["22", "11", "80", "40", "44", "33", "20", "79", "141", "522"]
INTL_PREFIXES = ["+44", "+1", "+971", "+65", "+966", "+61", "+49", "+81", "+86", "+60"]

FRAUD_PATTERNS = {
    "rapid_sequential": {"min_calls": 15, "window_minutes": 10},
    "premium_rate": {"prefixes": ["+900", "+976", "+809"]},
    "sim_box": {"tower_switches": 5, "window_minutes": 3},
}


def _random_phone(international=False):
    if international:
        prefix = random.choice(INTL_PREFIXES)
        return f"{prefix}{random.randint(1000000000, 9999999999)}"
    mobile_first = random.choice([6, 7, 8, 9])
    return f"+91{mobile_first}{random.randint(100000000, 999999999)}"


def _domestic_caller_for_operator(operator_id: str) -> str:
    """Map each operator_id to a disjoint +91 mobile sub-range via SHA-256 (no literal ids)."""
    h = int(hashlib.sha256(operator_id.encode()).hexdigest()[:12], 16)
    slot = h % 3_000_000
    tail = random.randint(0, 999)
    national = 6_000_000_000 + slot * 1000 + tail
    if national > 9_999_999_999:
        national = 6_000_000_000 + (national % 4_000_000_000)
    return f"+91{str(national)[:10]}"


def _domestic_caller(operator_id: str | None) -> str:
    if not operator_id or operator_id == "default":
        return _random_phone(international=False)
    return _domestic_caller_for_operator(operator_id)


def _random_imsi():
    mcc = random.choice(["404", "405"])
    mnc = random.choice(["857", "867", "870", "840", "845", "10", "66", "70", "71", "74"])
    return f"{mcc}{mnc.zfill(3)}{random.randint(1000000000, 9999999999)}"


def _random_imei():
    return f"{random.randint(10000000, 99999999)}{random.randint(100000, 999999)}{random.randint(0, 9)}"


def _op(operator_id: str | None) -> str:
    return operator_id if operator_id else "default"


def generate_normal_cdr(base_time, batch_id, operator_id: str | None = None):
    call_type = random.choices(["voice", "sms", "data"], weights=[0.5, 0.2, 0.3])[0]
    duration = random.randint(10, 1800) if call_type == "voice" else (0 if call_type == "sms" else random.randint(30, 3600))
    is_intl = random.random() < 0.08
    tower = random.choice(TOWER_IDS)
    signal = round(random.uniform(-95, -45), 1)
    quality = round(random.uniform(3.0, 5.0), 2)
    status = random.choices(["completed", "dropped", "failed"], weights=[0.92, 0.05, 0.03])[0]
    start = base_time + timedelta(seconds=random.randint(0, 3600))
    end = start + timedelta(seconds=duration) if call_type != "sms" else start
    data_usage = round(random.uniform(0.1, 500.0), 2) if call_type == "data" else 0.0
    billing = round(duration * 0.02 + (5.0 if is_intl else 0) + data_usage * 0.01, 2)

    return CDRRecord(
        caller_number=_domestic_caller(operator_id),
        callee_number=_random_phone(international=is_intl),
        call_type=call_type,
        duration_seconds=duration,
        start_time=start,
        end_time=end,
        cell_tower_id=tower,
        signal_strength=signal,
        call_quality_score=quality,
        data_usage_mb=data_usage,
        billing_amount=billing,
        is_international=is_intl,
        status=status,
        imsi=_random_imsi(),
        imei=_random_imei(),
        batch_id=batch_id,
        operator_id=_op(operator_id),
    )


def generate_fraud_cdr(base_time, batch_id, operator_id: str | None = None):
    fraud_type = random.choice(["rapid_sequential", "premium_rate", "sim_box", "abnormal_duration"])
    caller = _domestic_caller(operator_id)
    tower = random.choice(TOWER_IDS)
    start = base_time + timedelta(seconds=random.randint(0, 1800))

    if fraud_type == "rapid_sequential":
        duration = random.randint(5, 15)
        billing = round(duration * 0.02, 2)
        signal = round(random.uniform(-90, -60), 1)
        quality = round(random.uniform(1.0, 2.5), 2)
    elif fraud_type == "premium_rate":
        prefix = random.choice(FRAUD_PATTERNS["premium_rate"]["prefixes"])
        callee = f"{prefix}{random.randint(100000, 999999)}"
        duration = random.randint(300, 7200)
        billing = round(duration * 0.15, 2)
        signal = round(random.uniform(-80, -50), 1)
        quality = round(random.uniform(2.0, 4.0), 2)
        return CDRRecord(
            caller_number=caller, callee_number=callee, call_type="voice",
            duration_seconds=duration, start_time=start, end_time=start + timedelta(seconds=duration),
            cell_tower_id=tower, signal_strength=signal, call_quality_score=quality,
            data_usage_mb=0.0, billing_amount=billing, is_international=True,
            status="completed", imsi=_random_imsi(), imei=_random_imei(), batch_id=batch_id,
            operator_id=_op(operator_id),
        )
    elif fraud_type == "sim_box":
        duration = random.randint(60, 600)
        billing = round(duration * 0.005, 2)
        signal = round(random.uniform(-100, -85), 1)
        quality = round(random.uniform(1.0, 2.0), 2)
    else:
        duration = random.randint(7200, 43200)
        billing = round(duration * 0.02, 2)
        signal = round(random.uniform(-70, -50), 1)
        quality = round(random.uniform(3.5, 5.0), 2)

    return CDRRecord(
        caller_number=caller,
        callee_number=_random_phone(international=random.random() < 0.3),
        call_type="voice",
        duration_seconds=duration,
        start_time=start,
        end_time=start + timedelta(seconds=duration),
        cell_tower_id=tower,
        signal_strength=signal,
        call_quality_score=quality,
        data_usage_mb=0.0,
        billing_amount=billing,
        is_international=random.random() < 0.4,
        status="completed",
        imsi=_random_imsi(),
        imei=_random_imei(),
        batch_id=batch_id,
        operator_id=_op(operator_id),
    )


def generate_anomaly_cdr(base_time, batch_id, operator_id: str | None = None):
    tower = random.choice(TOWER_IDS[:5])
    start = base_time + timedelta(seconds=random.randint(0, 3600))
    duration = random.randint(5, 120)
    signal = round(random.uniform(-110, -95), 1)
    quality = round(random.uniform(0.5, 1.5), 2)

    return CDRRecord(
        caller_number=_domestic_caller(operator_id),
        callee_number=_random_phone(),
        call_type=random.choice(["voice", "data"]),
        duration_seconds=duration,
        start_time=start,
        end_time=start + timedelta(seconds=duration),
        cell_tower_id=tower,
        signal_strength=signal,
        call_quality_score=quality,
        data_usage_mb=round(random.uniform(0, 50), 2),
        billing_amount=round(duration * 0.02, 2),
        is_international=False,
        status=random.choices(["dropped", "failed", "completed"], weights=[0.5, 0.3, 0.2])[0],
        imsi=_random_imsi(),
        imei=_random_imei(),
        batch_id=batch_id,
        operator_id=_op(operator_id),
    )


def generate_revenue_leak_cdr(base_time, batch_id, operator_id: str | None = None):
    start = base_time + timedelta(seconds=random.randint(0, 3600))
    duration = random.randint(60, 3600)
    call_type = random.choice(["voice", "data"])
    data_usage = round(random.uniform(100, 2000), 2) if call_type == "data" else 0.0
    billing = round(random.uniform(0.0, 0.5), 2)

    return CDRRecord(
        caller_number=_domestic_caller(operator_id),
        callee_number=_random_phone(international=True),
        call_type=call_type,
        duration_seconds=duration,
        start_time=start,
        end_time=start + timedelta(seconds=duration),
        cell_tower_id=random.choice(TOWER_IDS),
        signal_strength=round(random.uniform(-80, -50), 1),
        call_quality_score=round(random.uniform(3.0, 5.0), 2),
        data_usage_mb=data_usage,
        billing_amount=billing,
        is_international=True,
        status="completed",
        imsi=_random_imsi(),
        imei=_random_imei(),
        batch_id=batch_id,
        operator_id=_op(operator_id),
    )


SCENARIO_MIX = {
    "default": (0.70, 0.10, 0.10, 0.10),
    "congestion": (0.52, 0.08, 0.30, 0.10),
    "sla_breach": (0.55, 0.07, 0.28, 0.10),
    "churn_amplification": (0.45, 0.08, 0.22, 0.25),
    "fraud_escalation": (0.50, 0.28, 0.12, 0.10),
    "multi_agent": (0.48, 0.15, 0.17, 0.20),
}


def generate_demo_dataset(num_records=200, scenario=None, operator_id: str | None = None):
    oid = _op(operator_id)
    if operator_id:
        safe = "".join(c if c.isalnum() or c in "-_" else "-" for c in operator_id)[:24]
        batch_id = f"demo-{safe}-{uuid.uuid4().hex[:10]}"
    else:
        batch_id = f"demo-{uuid.uuid4().hex[:12]}"
    base_time = datetime.utcnow() - timedelta(hours=2)
    records = []

    key = (scenario or "default").strip().lower().replace(" ", "_")
    if key not in SCENARIO_MIX:
        key = "default"
    n_norm, n_fraud, n_anom, n_rev = SCENARIO_MIX[key]

    normal_count = int(num_records * n_norm)
    fraud_count = int(num_records * n_fraud)
    anomaly_count = int(num_records * n_anom)
    revenue_count = max(0, num_records - normal_count - fraud_count - anomaly_count)

    for _ in range(normal_count):
        records.append(generate_normal_cdr(base_time, batch_id, operator_id))
    for _ in range(fraud_count):
        records.append(generate_fraud_cdr(base_time, batch_id, operator_id))
    for _ in range(anomaly_count):
        records.append(generate_anomaly_cdr(base_time, batch_id, operator_id))
    for _ in range(revenue_count):
        records.append(generate_revenue_leak_cdr(base_time, batch_id, operator_id))

    random.shuffle(records)

    db.session.add_all(records)
    db.session.commit()

    _ensure_towers()
    _generate_network_metrics(batch_id, base_time, stress_profile=key, operator_id=operator_id)

    return batch_id, len(records)


def _ensure_towers() -> dict:
    """Upsert Tower records from TOWER_GEO.

    Existing rows are updated with the correct Indian lat/lng/name/region so
    stale US coordinates from old runs are overwritten. New rows are inserted.
    Returns a summary dict with ``updated`` and ``created`` counts.
    """
    existing_map = {t.tower_id: t for t in Tower.query.all()}
    new_towers = []
    updated = 0
    for tid, geo in TOWER_GEO.items():
        if tid in existing_map:
            t = existing_map[tid]
            t.name = geo["name"]
            t.latitude = geo["lat"]
            t.longitude = geo["lng"]
            t.region = geo["region"]
            updated += 1
        else:
            new_towers.append(Tower(
                tower_id=tid,
                name=geo["name"],
                latitude=geo["lat"],
                longitude=geo["lng"],
                region=geo["region"],
                status="active",
            ))
    if new_towers:
        db.session.add_all(new_towers)
    db.session.commit()
    return {"updated": updated, "created": len(new_towers)}


def _degraded_towers_for_profile(stress_profile: str) -> set:
    if stress_profile == "congestion":
        return set(TOWER_IDS[:6])
    if stress_profile == "sla_breach":
        return set(TOWER_IDS[:8])
    if stress_profile == "churn_amplification":
        return set(TOWER_IDS[:5])
    if stress_profile == "fraud_escalation":
        return set(TOWER_IDS[:4])
    if stress_profile == "multi_agent":
        return set(TOWER_IDS[:7])
    return set(TOWER_IDS[:3])


def _generate_network_metrics(batch_id, base_time, stress_profile="default", operator_id: str | None = None):
    degraded_set = _degraded_towers_for_profile(stress_profile)
    early_slide = 4 if stress_profile in ("sla_breach", "multi_agent") else 6
    metrics = []
    op = _op(operator_id)
    for tower_id in TOWER_IDS[:10]:
        for i in range(12):
            ts = base_time + timedelta(minutes=i * 10)
            is_degraded = tower_id in degraded_set and i > early_slide

            metrics.append(NetworkMetric(
                cell_tower_id=tower_id,
                timestamp=ts,
                avg_signal_strength=round(random.uniform(-108, -92) if is_degraded else random.uniform(-80, -50), 1),
                dropped_call_rate=round(random.uniform(0.10, 0.28) if is_degraded else random.uniform(0.01, 0.05), 4),
                avg_latency_ms=round(random.uniform(95, 240) if is_degraded else random.uniform(15, 50), 1),
                active_connections=random.randint(5, 35) if is_degraded else random.randint(50, 300),
                data_throughput_mbps=round(random.uniform(2, 18) if is_degraded else random.uniform(30, 150), 1),
                call_success_rate=round(random.uniform(0.68, 0.86) if is_degraded else random.uniform(0.95, 0.99), 4),
                avg_call_quality=round(random.uniform(1.2, 2.4) if is_degraded else random.uniform(3.5, 5.0), 2),
                batch_id=batch_id,
                operator_id=op,
            ))

    db.session.add_all(metrics)
    db.session.commit()
