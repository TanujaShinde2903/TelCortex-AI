"""Static verification of data/telco_india_demo.csv.

Confirms that every agent rule-branch in the backend has at least one matching
row, that all 20 towers are referenced, and that enough subscribers have a
3+ record baseline for profile-driven features (churn / behavioural deviation).
"""

from __future__ import annotations

import csv
import os
from collections import Counter, defaultdict

CSV_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data",
    "telco_india_demo.csv",
)

REQUIRED = [
    "caller_number", "callee_number", "call_type", "duration_seconds",
    "start_time", "end_time", "cell_tower_id", "signal_strength",
    "call_quality_score", "data_usage_mb", "billing_amount",
    "is_international", "status", "imsi", "imei",
]

PREMIUM_PREFIXES = ("+900", "+976", "+809", "+284", "+649")


def load() -> list[dict]:
    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def to_float(v: str) -> float:
    try:
        return float(v)
    except (ValueError, TypeError):
        return 0.0


def to_int(v: str) -> int:
    try:
        return int(float(v))
    except (ValueError, TypeError):
        return 0


def to_bool(v: str) -> bool:
    return str(v).strip().lower() in ("true", "1", "yes")


def main() -> None:
    rows = load()
    n = len(rows)
    print(f"Loaded {n} rows from {CSV_PATH}\n")

    header_ok = all(c in rows[0] for c in REQUIRED)
    print(f"[{'OK' if header_ok else 'FAIL'}] Required columns present")

    subs = Counter(r["caller_number"] for r in rows)
    rich_subs = sum(1 for c in subs.values() if c >= 3)
    print(f"[{'OK' if rich_subs >= 6 else 'FAIL'}] {rich_subs}/{len(subs)} subscribers have >=3 records (profile baseline)")

    towers = {r["cell_tower_id"] for r in rows}
    print(f"[{'OK' if len(towers) == 20 else 'FAIL'}] {len(towers)}/20 towers referenced")

    # ---------------- Fraud Detection branches ----------------
    fraud_premium = sum(1 for r in rows if any(r["callee_number"].startswith(p) for p in PREMIUM_PREFIXES))
    fraud_rapid = sum(
        1 for r in rows
        if r["call_type"] == "voice" and 0 < to_int(r["duration_seconds"]) < 15
    )
    fraud_simbox = sum(
        1 for r in rows
        if to_bool(r["is_international"]) and to_float(r["signal_strength"]) < -95
    )
    fraud_bypass = sum(
        1 for r in rows
        if to_bool(r["is_international"])
        and to_int(r["duration_seconds"]) >= 60
        and to_float(r["billing_amount"]) < to_int(r["duration_seconds"]) * 0.005
    )
    fraud_long = sum(1 for r in rows if to_int(r["duration_seconds"]) > 7200)

    print("\nFraud Detection branches:")
    print(f"  premium_rate     : {fraud_premium}")
    print(f"  rapid_sequential : {fraud_rapid}")
    print(f"  sim_box          : {fraud_simbox}")
    print(f"  bypass_fraud     : {fraud_bypass}")
    print(f"  abnormal_duration: {fraud_long}")

    # ---------------- Network Anomaly branches ----------------
    sig_critical = sum(1 for r in rows if to_float(r["signal_strength"]) < -100)
    sig_warning = sum(1 for r in rows if -100 <= to_float(r["signal_strength"]) < -90)
    qual_critical = sum(1 for r in rows if to_float(r["call_quality_score"]) < 1.5)
    qual_warning = sum(
        1 for r in rows
        if 1.5 <= to_float(r["call_quality_score"]) < 2.5
    )
    dropped = sum(1 for r in rows if r["status"] == "dropped")
    failed = sum(1 for r in rows if r["status"] == "failed")
    low_throughput = 0
    for r in rows:
        if r["call_type"] != "data":
            continue
        d = to_int(r["duration_seconds"])
        mb = to_float(r["data_usage_mb"])
        if d > 0 and mb > 0 and (mb * 8) / d < 0.5:
            low_throughput += 1

    print("\nNetwork Anomaly branches:")
    print(f"  signal_critical (<-100)  : {sig_critical}")
    print(f"  signal_warning  (<-90)   : {sig_warning}")
    print(f"  quality_critical (<1.5)  : {qual_critical}")
    print(f"  quality_warning  (<2.5)  : {qual_warning}")
    print(f"  dropped status           : {dropped}")
    print(f"  failed status            : {failed}")
    print(f"  low_throughput (<0.5Mbps): {low_throughput}")

    # Tower failure cluster — TWR-003 should have heavy drop/fail concentration
    cluster_delhi = sum(1 for r in rows if r["cell_tower_id"] == "TWR-003" and r["status"] in ("dropped", "failed"))
    cluster_hyd = sum(1 for r in rows if r["cell_tower_id"] == "TWR-007" and to_float(r["call_quality_score"]) < 2.5)
    print(f"  TWR-003 drop/fail cluster: {cluster_delhi}")
    print(f"  TWR-007 low-quality      : {cluster_hyd}")

    # ---------------- Revenue Leakage branches ----------------
    voice_under = 0
    data_under = 0
    sms_under = 0
    zero_intl = 0
    mediation_gap = 0
    for r in rows:
        ct = r["call_type"]
        d = to_int(r["duration_seconds"])
        b = to_float(r["billing_amount"])
        intl = to_bool(r["is_international"])
        mb = to_float(r["data_usage_mb"])
        mult = 3.5 if intl else 1.0
        if ct == "voice" and d > 0:
            expected = d * 0.015 * mult
            if b < expected * 0.5 and b < expected - 1.0:
                voice_under += 1
        if ct == "data" and mb > 0:
            expected = mb * 0.008 * mult
            if b < expected * 0.5 and b < expected - 0.5:
                data_under += 1
        if ct == "sms":
            expected = 0.10 * mult
            if b < expected * 0.3:
                sms_under += 1
        if intl and b < 0.01 and d > 30:
            zero_intl += 1
        if b < 0.01 and d > 60 and r["status"] == "completed":
            mediation_gap += 1

    print("\nRevenue Leakage branches:")
    print(f"  voice_underbilling : {voice_under}")
    print(f"  data_underbilling  : {data_under}")
    print(f"  sms_underbilling   : {sms_under}")
    print(f"  zero_rated_intl    : {zero_intl}")
    print(f"  mediation_gap      : {mediation_gap}")

    # Billing spike — check ratios per subscriber
    sums: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        sums[r["caller_number"]].append(to_float(r["billing_amount"]))
    spike_subs = 0
    for sub, bills in sums.items():
        if len(bills) < 4 or sum(bills) == 0:
            continue
        avg = sum(bills) / len(bills)
        if avg > 0 and max(bills) > avg * 5 and max(bills) > 5:
            spike_subs += 1
    print(f"  billing_spike subs : {spike_subs}")

    # ---------------- QoS Monitor grades ----------------
    grades = Counter()
    for r in rows:
        q = to_float(r["call_quality_score"])
        if q >= 4.0:
            grades["A"] += 1
        elif q >= 3.0:
            grades["B"] += 1
        elif q >= 2.0:
            grades["C"] += 1
        elif q >= 1.0:
            grades["D"] += 1
        else:
            grades["F"] += 1
    print("\nQoS Monitor grades:")
    for g in "ABCDF":
        print(f"  Grade {g}: {grades[g]}")

    # ---------------- Operator / call type / intl mix ----------------
    by_type = Counter(r["call_type"] for r in rows)
    intl_count = sum(1 for r in rows if to_bool(r["is_international"]))
    print(f"\nCall types: {dict(by_type)}")
    print(f"International rows: {intl_count}")

    # ---------------- Final pass / fail ----------------
    must_pass = {
        "header": header_ok,
        "rich_subs >=6": rich_subs >= 6,
        "20 towers": len(towers) == 20,
        "premium >=4": fraud_premium >= 4,
        "rapid >=10": fraud_rapid >= 10,
        "simbox >=3": fraud_simbox >= 3,
        "bypass >=2": fraud_bypass >= 2,
        "abnormal_duration >=2": fraud_long >= 2,
        "signal_critical >=4": sig_critical >= 4,
        "signal_warning >=8": sig_warning >= 8,
        "quality_critical >=4": qual_critical >= 4,
        "dropped >=15": dropped >= 15,
        "failed >=5": failed >= 5,
        "low_throughput >=3": low_throughput >= 3,
        "voice_under >=3": voice_under >= 3,
        "data_under >=3": data_under >= 3,
        "sms_under >=2": sms_under >= 2,
        "zero_intl >=4": zero_intl >= 4,
        "mediation_gap >=3": mediation_gap >= 3,
        "spike_subs >=3": spike_subs >= 3,
        "grade A>=10": grades["A"] >= 10,
        "grade B>=10": grades["B"] >= 10,
        "grade C>=5": grades["C"] >= 5,
        "grade D>=5": grades["D"] >= 5,
        "grade F>=4": grades["F"] >= 4,
        "TWR-003 cluster>=5": cluster_delhi >= 5,
        "TWR-007 cluster>=5": cluster_hyd >= 5,
    }
    print("\n--- Acceptance summary ---")
    failed_checks = [k for k, v in must_pass.items() if not v]
    for k, v in must_pass.items():
        print(f"  [{'OK' if v else 'FAIL'}] {k}")
    if failed_checks:
        print(f"\n{len(failed_checks)} check(s) failed: {failed_checks}")
        raise SystemExit(1)
    print("\nAll acceptance checks passed.")


if __name__ == "__main__":
    main()
