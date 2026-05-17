"""Generate a realistic Indian telco demo CSV that exercises every TelCortex AI feature.

Run once:  python scripts/generate_india_demo_csv.py
Outputs:   data/telco_india_demo.csv  (~800 rows, 100 subscribers, 24h window)

Scenarios engineered (mapped to backend agent rule branches):

Fraud Detection (app/agents/fraud_detection.py)
  - Premium-rate abuse (callees +900/+976/+809/+284/+649)
  - Rapid sequential calls (very short voice durations)
  - SIM box (international + signal < -95 dBm)
  - Bypass fraud (international + billing < duration*0.005)
  - Abnormal duration (> 7200s)
  - Behavioural deviation (clean baseline, sudden international)

Network Anomaly (app/agents/network_anomaly.py)
  - Critical signal (< -100 dBm) and weak signal (< -90 dBm)
  - Critical quality (< 1.5) and warning quality (< 2.5)
  - Tower-wide drop/fail cluster on TWR-003 Delhi CP and TWR-007 Hyderabad
  - Low data throughput (< 0.5 Mbps)
  - Multi-indicator (signal + quality + drop)
  - Subscriber signal drop (deviation from personal baseline)

Revenue Leakage (app/agents/revenue_leakage.py)
  - Voice / data / SMS underbilling
  - Zero-rated international
  - Mediation gap (zero billing on long completed call)
  - Billing spike (>>5x subscriber average)

QoS Monitor (app/agents/qos_monitor.py)
  - Every grade A/B/C/D/F
  - SLA-breach mix (dropped/failed)
  - Low-throughput data sessions

Churn Prediction (app/agents/churn_prediction.py)
  - Quality drop, drop-ratio spike, usage decline,
    new international, repeat anomalies, near-zero billing
"""

from __future__ import annotations

import csv
import os
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

SEED = 42
random.seed(SEED)

OUT_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data",
    "telco_india_demo.csv",
)

TOWER_IDS = [f"TWR-{str(i).zfill(3)}" for i in range(1, 21)]

TOWER_REGION = {
    "TWR-001": "Mumbai",     "TWR-002": "Mumbai",
    "TWR-003": "Delhi",      "TWR-004": "Delhi",
    "TWR-005": "Bangalore",  "TWR-006": "Bangalore",
    "TWR-007": "Hyderabad",  "TWR-008": "Hyderabad",
    "TWR-009": "Chennai",    "TWR-010": "Chennai",
    "TWR-011": "Kolkata",
    "TWR-012": "Pune",       "TWR-013": "Pune",
    "TWR-014": "Ahmedabad",
    "TWR-015": "Jaipur",
    "TWR-016": "Lucknow",
    "TWR-017": "Gurugram",
    "TWR-018": "Noida",
    "TWR-019": "Goa",
    "TWR-020": "Kochi",
}

OPERATOR_IMSI_PREFIXES = {
    "Jio":    ["405857", "405867", "405870", "405874"],
    "Airtel": ["405840", "405845", "404100", "404102"],
    "Vi":     ["405660", "405700", "404150", "404155"],
    "BSNL":   ["404710", "404740", "404720"],
}
OPERATOR_WEIGHTS = [("Jio", 0.40), ("Airtel", 0.30), ("Vi", 0.20), ("BSNL", 0.10)]

IMEI_TAC_PREFIXES = [
    "35908409", "35332108", "86893603", "86731504",
    "35624611", "35457110", "86547703", "35775110",
]

INTL_NORMAL_PREFIXES = ["+1", "+44", "+971", "+65", "+966", "+61", "+49", "+81"]
PREMIUM_PREFIXES = ["+900", "+976", "+809", "+284", "+649"]

NOW = datetime.now(timezone.utc).replace(microsecond=0)


def pick_operator() -> str:
    r = random.random()
    cum = 0.0
    for name, w in OPERATOR_WEIGHTS:
        cum += w
        if r <= cum:
            return name
    return OPERATOR_WEIGHTS[-1][0]


def gen_msisdn() -> str:
    first = random.choice([6, 7, 8, 9])
    rest = "".join(str(random.randint(0, 9)) for _ in range(9))
    return f"+91{first}{rest}"


def gen_imsi(operator: str) -> str:
    prefix = random.choice(OPERATOR_IMSI_PREFIXES[operator])
    pad = "".join(str(random.randint(0, 9)) for _ in range(15 - len(prefix)))
    return prefix + pad


def gen_imei() -> str:
    tac = random.choice(IMEI_TAC_PREFIXES)
    serial = "".join(str(random.randint(0, 9)) for _ in range(6))
    luhn = str(random.randint(0, 9))
    return tac + serial + luhn


def gen_intl_callee() -> str:
    prefix = random.choice(INTL_NORMAL_PREFIXES)
    digits = random.randint(7, 11)
    body = "".join(str(random.randint(0, 9)) for _ in range(digits))
    return prefix + body


def gen_premium_callee() -> str:
    prefix = random.choice(PREMIUM_PREFIXES)
    body = "".join(str(random.randint(0, 9)) for _ in range(7))
    return prefix + body


@dataclass
class Subscriber:
    msisdn: str
    operator: str
    imsi: str
    imei: str
    home_tower: str
    secondary_tower: str
    avg_quality: float
    avg_signal: float
    intl_user: bool

    def pick_tower(self) -> str:
        r = random.random()
        if r < 0.65:
            return self.home_tower
        if r < 0.85:
            return self.secondary_tower
        return random.choice(TOWER_IDS)


def make_subscribers(n: int) -> list[Subscriber]:
    subs: list[Subscriber] = []
    used = set()
    for _ in range(n):
        msisdn = gen_msisdn()
        while msisdn in used:
            msisdn = gen_msisdn()
        used.add(msisdn)
        op = pick_operator()
        home = random.choice(TOWER_IDS)
        sec_pool = [t for t in TOWER_IDS if t != home]
        secondary = random.choice(sec_pool)
        subs.append(
            Subscriber(
                msisdn=msisdn,
                operator=op,
                imsi=gen_imsi(op),
                imei=gen_imei(),
                home_tower=home,
                secondary_tower=secondary,
                avg_quality=round(random.uniform(3.6, 4.7), 2),
                avg_signal=round(random.uniform(-78, -55), 1),
                intl_user=random.random() < 0.12,
            )
        )
    return subs


def diurnal_offset(hours_ago_max: int = 24) -> timedelta:
    """Return a timedelta in the past with peaks at IST 09-12 and 18-22."""
    while True:
        hours_ago = random.uniform(0, hours_ago_max)
        ts = NOW - timedelta(hours=hours_ago)
        ist = ts + timedelta(hours=5, minutes=30)
        h = ist.hour
        if 9 <= h <= 12 or 18 <= h <= 22:
            weight = 1.0
        elif 7 <= h <= 23:
            weight = 0.55
        else:
            weight = 0.18
        if random.random() < weight:
            return timedelta(hours=hours_ago)


def fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def base_billing_voice(duration: int, intl: bool) -> float:
    rate = 0.018 if not intl else 0.060
    return round(duration * rate + random.uniform(-0.05, 0.10), 2)


def base_billing_data(mb: float) -> float:
    return round(mb * 0.011 + random.uniform(0.00, 0.20), 2)


def base_billing_sms(intl: bool) -> float:
    return round(0.12 + (0.30 if intl else 0.0) + random.uniform(0, 0.05), 2)


def normal_row(sub: Subscriber, hours_ago: float | None = None) -> dict:
    call_type = random.choices(
        ["voice", "sms", "data"], weights=[0.55, 0.15, 0.30]
    )[0]
    if hours_ago is None:
        offset = diurnal_offset()
    else:
        offset = timedelta(hours=hours_ago)
    start = NOW - offset
    tower = sub.pick_tower()
    signal = round(random.gauss(sub.avg_signal, 4.0), 1)
    signal = max(-95, min(-45, signal))
    quality = round(random.gauss(sub.avg_quality, 0.25), 2)
    quality = max(2.8, min(5.0, quality))

    if call_type == "voice":
        is_intl = sub.intl_user and random.random() < 0.18
        duration = random.randint(20, 1500)
        end = start + timedelta(seconds=duration)
        billing = base_billing_voice(duration, is_intl)
        callee = gen_intl_callee() if is_intl else gen_msisdn()
        data_mb = 0.0
        status = random.choices(["completed", "dropped", "failed"], weights=[0.96, 0.03, 0.01])[0]
    elif call_type == "sms":
        is_intl = sub.intl_user and random.random() < 0.10
        duration = 0
        end = start
        billing = base_billing_sms(is_intl)
        callee = gen_intl_callee() if is_intl else gen_msisdn()
        data_mb = 0.0
        status = "completed"
    else:
        is_intl = False
        duration = random.randint(60, 2400)
        end = start + timedelta(seconds=duration)
        data_mb = round(random.uniform(5.0, 800.0), 2)
        billing = base_billing_data(data_mb)
        callee = gen_msisdn()
        status = random.choices(["completed", "dropped"], weights=[0.97, 0.03])[0]

    return {
        "caller_number": sub.msisdn,
        "callee_number": callee,
        "call_type": call_type,
        "duration_seconds": duration,
        "start_time": fmt(start),
        "end_time": fmt(end),
        "cell_tower_id": tower,
        "signal_strength": signal,
        "call_quality_score": quality,
        "data_usage_mb": data_mb,
        "billing_amount": max(0.01, billing),
        "is_international": "true" if is_intl else "false",
        "status": status,
        "imsi": sub.imsi,
        "imei": sub.imei,
    }


def custom_row(
    sub: Subscriber,
    *,
    callee: str | None = None,
    call_type: str = "voice",
    duration: int = 60,
    tower: str | None = None,
    signal: float | None = None,
    quality: float | None = None,
    data_mb: float = 0.0,
    billing: float | None = None,
    is_intl: bool = False,
    status: str = "completed",
    hours_ago: float | None = None,
) -> dict:
    if hours_ago is None:
        offset = diurnal_offset()
    else:
        offset = timedelta(hours=hours_ago)
    start = NOW - offset
    end = start + timedelta(seconds=duration if call_type != "sms" else 0)
    return {
        "caller_number": sub.msisdn,
        "callee_number": callee or gen_msisdn(),
        "call_type": call_type,
        "duration_seconds": duration,
        "start_time": fmt(start),
        "end_time": fmt(end),
        "cell_tower_id": tower or sub.pick_tower(),
        "signal_strength": signal if signal is not None else round(random.uniform(-75, -55), 1),
        "call_quality_score": quality if quality is not None else round(random.uniform(3.5, 4.5), 2),
        "data_usage_mb": data_mb,
        "billing_amount": billing if billing is not None else 0.01,
        "is_international": "true" if is_intl else "false",
        "status": status,
        "imsi": sub.imsi,
        "imei": sub.imei,
    }


def main() -> None:
    subs = make_subscribers(100)
    rows: list[dict] = []

    # ---------- Phase 1: clean baselines for every subscriber ----------
    # Each subscriber gets 5-7 normal records so profile-based features fire.
    for sub in subs:
        n_baseline = random.randint(5, 7)
        for _ in range(n_baseline):
            rows.append(normal_row(sub))

    # ---------- Phase 2: targeted fraud scenarios ----------

    # Premium-rate abuse: 6 different subscribers, each calling premium prefixes
    fraud_subs = random.sample(subs, 30)
    for s in fraud_subs[:6]:
        rows.append(custom_row(
            s,
            callee=gen_premium_callee(),
            call_type="voice",
            duration=random.randint(180, 900),
            tower=s.home_tower,
            signal=round(random.uniform(-75, -60), 1),
            quality=round(random.uniform(3.0, 4.0), 2),
            billing=round(random.uniform(45, 180), 2),
            is_intl=True,
            status="completed",
            hours_ago=random.uniform(0.5, 8),
        ))

    # Rapid sequential: subscriber #6 makes 12 short calls in ~1 hour
    rapid_sub = fraud_subs[6]
    base_offset = random.uniform(2, 6)
    for i in range(12):
        rows.append(custom_row(
            rapid_sub,
            callee=gen_msisdn(),
            call_type="voice",
            duration=random.randint(5, 14),
            tower=rapid_sub.home_tower,
            signal=round(random.uniform(-72, -58), 1),
            quality=round(random.uniform(2.0, 3.5), 2),
            billing=round(random.uniform(0.05, 0.30), 2),
            status="completed",
            hours_ago=base_offset - i * 0.06,
        ))

    # SIM box fraud: 4 subscribers, intl + very weak signal
    for s in fraud_subs[7:11]:
        rows.append(custom_row(
            s,
            callee=gen_intl_callee(),
            call_type="voice",
            duration=random.randint(120, 900),
            tower=random.choice(TOWER_IDS),
            signal=round(random.uniform(-105, -96), 1),
            quality=round(random.uniform(1.5, 2.5), 2),
            billing=round(random.uniform(0.5, 3.0), 2),
            is_intl=True,
            status="completed",
            hours_ago=random.uniform(1, 10),
        ))

    # Bypass fraud: 3 subscribers, intl long call billed below cost
    for s in fraud_subs[11:14]:
        dur = random.randint(120, 600)
        rows.append(custom_row(
            s,
            callee=gen_intl_callee(),
            call_type="voice",
            duration=dur,
            tower=s.home_tower,
            signal=round(random.uniform(-72, -58), 1),
            quality=round(random.uniform(3.2, 4.2), 2),
            billing=round(dur * 0.003, 2),
            is_intl=True,
            status="completed",
            hours_ago=random.uniform(0.5, 12),
        ))

    # Abnormal duration: 3 subscribers with multi-hour calls
    for s in fraud_subs[14:17]:
        dur = random.randint(8000, 14000)
        rows.append(custom_row(
            s,
            callee=gen_msisdn(),
            call_type="voice",
            duration=dur,
            tower=s.home_tower,
            signal=round(random.uniform(-72, -55), 1),
            quality=round(random.uniform(3.5, 4.5), 2),
            billing=round(dur * 0.018, 2),
            status="completed",
            hours_ago=random.uniform(2, 18),
        ))

    # Behavioural deviation: subscribers whose baseline is purely domestic
    # but suddenly make an intl call. Their baseline already exists from Phase 1.
    for s in fraud_subs[17:21]:
        rows.append(custom_row(
            s,
            callee=gen_intl_callee(),
            call_type="voice",
            duration=random.randint(120, 600),
            tower=s.home_tower,
            signal=round(random.uniform(-70, -55), 1),
            quality=round(random.uniform(3.2, 4.0), 2),
            billing=round(random.uniform(15, 60), 2),
            is_intl=True,
            status="completed",
            hours_ago=random.uniform(0.2, 4),
        ))

    # Repeat offender: 3 fraud rows for one subscriber to push anomaly_count
    repeat_sub = fraud_subs[21]
    for _ in range(3):
        rows.append(custom_row(
            repeat_sub,
            callee=gen_premium_callee(),
            call_type="voice",
            duration=random.randint(120, 600),
            tower=repeat_sub.home_tower,
            signal=round(random.uniform(-70, -55), 1),
            quality=round(random.uniform(2.5, 3.5), 2),
            billing=round(random.uniform(40, 120), 2),
            is_intl=True,
            status="completed",
            hours_ago=random.uniform(0.5, 20),
        ))

    # ---------- Phase 3: network anomaly scenarios ----------

    # Tower-wide failure cluster on TWR-003 Delhi CP
    cluster_subs_delhi = random.sample(subs, 14)
    for i, s in enumerate(cluster_subs_delhi):
        is_drop = i < 8
        rows.append(custom_row(
            s,
            callee=gen_msisdn(),
            call_type=random.choice(["voice", "data"]),
            duration=random.randint(20, 180) if is_drop else random.randint(0, 5),
            tower="TWR-003",
            signal=round(random.uniform(-108, -98), 1),
            quality=round(random.uniform(0.8, 2.0), 2),
            data_mb=round(random.uniform(2, 30), 2) if i % 3 == 2 else 0.0,
            billing=round(random.uniform(0.30, 2.50), 2),
            status="dropped" if is_drop else "failed",
            hours_ago=random.uniform(0.3, 6),
        ))

    # Tower-wide congestion cluster on TWR-007 Hyderabad HITEC
    cluster_subs_hyd = random.sample(subs, 10)
    for s in cluster_subs_hyd:
        dur = random.randint(60, 300)
        rows.append(custom_row(
            s,
            callee=gen_msisdn(),
            call_type="data",
            duration=dur,
            tower="TWR-007",
            signal=round(random.uniform(-95, -85), 1),
            quality=round(random.uniform(1.8, 2.4), 2),
            data_mb=round(random.uniform(1.0, 10.0), 2),
            billing=round(random.uniform(0.20, 1.00), 2),
            status=random.choices(["completed", "dropped"], weights=[0.6, 0.4])[0],
            hours_ago=random.uniform(0.3, 5),
        ))

    # Multi-indicator (signal+quality+drop) on assorted towers
    for s in random.sample(subs, 6):
        rows.append(custom_row(
            s,
            callee=gen_msisdn(),
            call_type="voice",
            duration=random.randint(15, 60),
            tower=random.choice(["TWR-008", "TWR-013", "TWR-019"]),
            signal=round(random.uniform(-104, -96), 1),
            quality=round(random.uniform(0.6, 1.4), 2),
            billing=round(random.uniform(0.20, 1.20), 2),
            status="dropped",
            hours_ago=random.uniform(0.5, 9),
        ))

    # Critical signal degradation rows on rural towers
    for s in random.sample(subs, 5):
        rows.append(custom_row(
            s,
            callee=gen_msisdn(),
            call_type="voice",
            duration=random.randint(30, 200),
            tower=random.choice(["TWR-019", "TWR-020", "TWR-016"]),
            signal=round(random.uniform(-110, -101), 1),
            quality=round(random.uniform(1.0, 2.0), 2),
            billing=round(random.uniform(0.40, 2.50), 2),
            status=random.choices(["completed", "dropped"], weights=[0.4, 0.6])[0],
            hours_ago=random.uniform(0.5, 12),
        ))

    # Subscriber-specific signal drop: pick a sub with great avg signal,
    # add one bad row from an unfamiliar tower
    deviation_sub = random.choice([s for s in subs if s.avg_signal > -65])
    rows.append(custom_row(
        deviation_sub,
        callee=gen_msisdn(),
        call_type="voice",
        duration=90,
        tower="TWR-016",
        signal=-96.0,
        quality=2.1,
        billing=1.65,
        status="dropped",
        hours_ago=1.2,
    ))

    # Low-throughput data sessions (congestion)
    for s in random.sample(subs, 6):
        dur = random.randint(120, 600)
        rows.append(custom_row(
            s,
            callee=gen_msisdn(),
            call_type="data",
            duration=dur,
            tower=random.choice(TOWER_IDS),
            signal=round(random.uniform(-92, -80), 1),
            quality=round(random.uniform(2.2, 3.0), 2),
            data_mb=round(random.uniform(2, 12), 2),
            billing=round(random.uniform(0.05, 0.35), 2),
            status="completed",
            hours_ago=random.uniform(0.2, 8),
        ))

    # ---------- Phase 4: revenue leakage scenarios ----------

    # Voice underbilling (long call, tiny charge)
    for s in random.sample(subs, 5):
        rows.append(custom_row(
            s,
            callee=gen_msisdn(),
            call_type="voice",
            duration=random.randint(400, 800),
            tower=s.home_tower,
            signal=round(random.uniform(-75, -55), 1),
            quality=round(random.uniform(3.5, 4.5), 2),
            billing=round(random.uniform(0.20, 0.80), 2),
            status="completed",
            hours_ago=random.uniform(1, 14),
        ))

    # Data underbilling (heavy data usage, near-zero charge)
    for s in random.sample(subs, 5):
        rows.append(custom_row(
            s,
            callee=gen_msisdn(),
            call_type="data",
            duration=random.randint(600, 1800),
            tower=s.home_tower,
            signal=round(random.uniform(-72, -55), 1),
            quality=round(random.uniform(3.5, 4.5), 2),
            data_mb=round(random.uniform(300, 900), 2),
            billing=round(random.uniform(0.05, 0.40), 2),
            status="completed",
            hours_ago=random.uniform(1, 14),
        ))

    # SMS underbilling
    for s in random.sample(subs, 4):
        rows.append(custom_row(
            s,
            callee=gen_msisdn() if random.random() < 0.5 else gen_intl_callee(),
            call_type="sms",
            duration=0,
            tower=s.home_tower,
            signal=round(random.uniform(-72, -55), 1),
            quality=round(random.uniform(3.8, 4.6), 2),
            billing=0.0,
            is_intl=False,
            status="completed",
            hours_ago=random.uniform(0.5, 18),
        ))

    # Zero-rated international (intl + zero billing, > 30s)
    for s in random.sample(subs, 5):
        rows.append(custom_row(
            s,
            callee=gen_intl_callee(),
            call_type="voice",
            duration=random.randint(60, 480),
            tower=s.home_tower,
            signal=round(random.uniform(-72, -55), 1),
            quality=round(random.uniform(3.4, 4.5), 2),
            billing=0.0,
            is_intl=True,
            status="completed",
            hours_ago=random.uniform(0.5, 16),
        ))

    # Mediation gap (long completed call, zero billing)
    for s in random.sample(subs, 4):
        rows.append(custom_row(
            s,
            callee=gen_msisdn(),
            call_type="voice",
            duration=random.randint(120, 600),
            tower=s.home_tower,
            signal=round(random.uniform(-72, -55), 1),
            quality=round(random.uniform(3.5, 4.5), 2),
            billing=0.0,
            status="completed",
            hours_ago=random.uniform(1, 12),
        ))

    # Billing spike (5x+ subscriber average)
    for s in random.sample(subs, 4):
        rows.append(custom_row(
            s,
            callee=gen_msisdn(),
            call_type="voice",
            duration=90,
            tower=s.home_tower,
            signal=round(random.uniform(-70, -55), 1),
            quality=round(random.uniform(3.8, 4.5), 2),
            billing=round(random.uniform(48, 95), 2),
            status="completed",
            hours_ago=random.uniform(0.5, 10),
        ))

    # ---------- Phase 5: QoS Monitor — every grade explicitly ----------

    grade_specs = [
        ("A", (4.2, 4.9), "completed"),
        ("B", (3.1, 3.9), "completed"),
        ("C", (2.0, 2.8), "completed"),
        ("D", (1.0, 1.8), "dropped"),
        ("F", (0.3, 0.9), "failed"),
    ]
    for grade, q_range, status in grade_specs:
        for s in random.sample(subs, 5):
            rows.append(custom_row(
                s,
                callee=gen_msisdn(),
                call_type="voice",
                duration=random.randint(40, 320),
                tower=random.choice(TOWER_IDS),
                signal=round(random.uniform(-95, -55), 1),
                quality=round(random.uniform(*q_range), 2),
                billing=round(random.uniform(0.40, 8.00), 2),
                status=status,
                hours_ago=random.uniform(0.3, 22),
            ))

    # ---------- Phase 6: Churn-specific engineered subscribers ----------
    # These already have baselines from Phase 1; we add a degrading row.

    churn_subs = random.sample(subs, 6)

    # 6.1 quality drop > 1.0 → priority_support
    s = churn_subs[0]
    rows.append(custom_row(
        s,
        callee=gen_msisdn(),
        call_type="voice",
        duration=random.randint(120, 360),
        tower=s.home_tower,
        signal=round(s.avg_signal + random.uniform(-3, 3), 1),
        quality=round(max(1.0, s.avg_quality - 1.6), 2),
        billing=round(random.uniform(2.0, 6.0), 2),
        status="completed",
        hours_ago=0.4,
    ))

    # 6.2 drop ratio spike → network_improvement (need >5% baseline drop)
    s = churn_subs[1]
    for _ in range(2):
        rows.append(custom_row(
            s,
            callee=gen_msisdn(),
            call_type="voice",
            duration=random.randint(20, 90),
            tower=s.home_tower,
            signal=round(random.uniform(-92, -80), 1),
            quality=round(random.uniform(1.6, 2.4), 2),
            billing=round(random.uniform(0.20, 1.80), 2),
            status="dropped",
            hours_ago=random.uniform(0.4, 9),
        ))

    # 6.3 usage decline (<40% of avg) → offer_discount
    s = churn_subs[2]
    rows.append(custom_row(
        s,
        callee=gen_msisdn(),
        call_type="voice",
        duration=20,
        tower=s.home_tower,
        signal=round(s.avg_signal, 1),
        quality=round(s.avg_quality, 2),
        billing=0.45,
        status="completed",
        hours_ago=0.7,
    ))

    # 6.4 new international vs domestic baseline → plan_upgrade
    s = churn_subs[3]
    rows.append(custom_row(
        s,
        callee=gen_intl_callee(),
        call_type="voice",
        duration=180,
        tower=s.home_tower,
        signal=round(s.avg_signal, 1),
        quality=round(s.avg_quality, 2),
        billing=12.50,
        is_intl=True,
        status="completed",
        hours_ago=0.9,
    ))

    # 6.5 repeat offender (3 risky rows) → escalation
    s = churn_subs[4]
    for _ in range(3):
        rows.append(custom_row(
            s,
            callee=gen_msisdn(),
            call_type="voice",
            duration=random.randint(15, 50),
            tower=s.home_tower,
            signal=round(random.uniform(-95, -85), 1),
            quality=round(random.uniform(1.0, 1.8), 2),
            billing=round(random.uniform(0.10, 1.20), 2),
            status="dropped",
            hours_ago=random.uniform(0.5, 18),
        ))

    # 6.6 near-zero billing on long completed call (also fraud-adjacent)
    s = churn_subs[5]
    rows.append(custom_row(
        s,
        callee=gen_msisdn(),
        call_type="voice",
        duration=240,
        tower=s.home_tower,
        signal=round(s.avg_signal, 1),
        quality=round(s.avg_quality, 2),
        billing=0.0,
        status="completed",
        hours_ago=1.5,
    ))

    # ---------- Phase 7: ensure every tower has ≥5 rows ----------

    tower_counts: dict[str, int] = {t: 0 for t in TOWER_IDS}
    for r in rows:
        tower_counts[r["cell_tower_id"]] = tower_counts.get(r["cell_tower_id"], 0) + 1

    for tower_id, count in tower_counts.items():
        deficit = max(0, 5 - count)
        for _ in range(deficit):
            s = random.choice(subs)
            rows.append(custom_row(
                s,
                callee=gen_msisdn(),
                call_type=random.choice(["voice", "data"]),
                duration=random.randint(40, 300),
                tower=tower_id,
                signal=round(random.uniform(-78, -55), 1),
                quality=round(random.uniform(3.6, 4.6), 2),
                data_mb=round(random.uniform(0, 80), 2),
                billing=round(random.uniform(1.0, 8.0), 2),
                status="completed",
                hours_ago=random.uniform(0.5, 22),
            ))

    # ---------- Phase 8: top up to ~800 with extra normal traffic ----------

    target = 800
    while len(rows) < target:
        s = random.choice(subs)
        rows.append(normal_row(s))

    random.shuffle(rows)

    fieldnames = [
        "caller_number", "callee_number", "call_type", "duration_seconds",
        "start_time", "end_time", "cell_tower_id", "signal_strength",
        "call_quality_score", "data_usage_mb", "billing_amount",
        "is_international", "status", "imsi", "imei",
    ]

    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} rows to {OUT_PATH}")
    print(f"Subscribers: {len({r['caller_number'] for r in rows})}")
    print(f"Towers used: {len({r['cell_tower_id'] for r in rows})}")


if __name__ == "__main__":
    main()
