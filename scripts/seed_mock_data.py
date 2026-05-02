"""
scripts/seed_mock_data.py

Generates 90 days of realistic GCP billing data and loads it into PostgreSQL.
Includes a built-in cost spike and GCS API usage spike for anomaly detection to find.

Usage:
    python scripts/seed_mock_data.py
"""

import asyncio
import random
import json
from datetime import datetime, timedelta

import asyncpg

# ── Config ──────────────────────────────────────────────────────────────────
DB_URL = "postgresql://spendrift:spendrift@localhost:5432/spendrift"
PROJECT_ID = "spendrift-demo"
DAYS = 90
SPIKE_DAY_OFFSET = 3        # spike occurs 3 days ago
GCS_SPIKE_DAY_OFFSET = 1    # GCS spike occurs yesterday

# ── GCP Services & their realistic daily cost ranges (USD) ──────────────────
SERVICES = {
    "Compute Engine": {
        "skus": ["N2 Instance Core", "N2 Instance Ram", "Spot Preemptible N2"],
        "daily_cost_range": (18.0, 28.0),
        "unit": "hour",
    },
    "Cloud Storage": {
        "skus": ["Standard Storage", "Class A Operations", "Class B Operations"],
        "daily_cost_range": (2.0, 5.0),
        "unit": "gibibyte month",
    },
    "BigQuery": {
        "skus": ["Analysis", "Active Storage", "Long-term Storage"],
        "daily_cost_range": (1.0, 4.0),
        "unit": "tebibyte",
    },
    "Cloud SQL": {
        "skus": ["DB custom CORE running", "DB custom RAM running", "SSD Storage"],
        "daily_cost_range": (8.0, 12.0),
        "unit": "hour",
    },
    "Kubernetes Engine": {
        "skus": ["Zonal Cluster Management Fee", "GKE Standard Mode Node"],
        "daily_cost_range": (4.0, 7.0),
        "unit": "hour",
    },
    "Cloud Monitoring": {
        "skus": ["Metrics Volume"],
        "daily_cost_range": (0.5, 1.5),
        "unit": "mebibyte",
    },
    "Networking": {
        "skus": ["Premium Tier Egress", "Load Balancing Forwarding Rule"],
        "daily_cost_range": (1.0, 3.0),
        "unit": "gibibyte",
    },
}

# ── GCS Buckets ──────────────────────────────────────────────────────────────
GCS_BUCKETS = [
    "spendrift-demo-raw-data",
    "spendrift-demo-processed",
    "spendrift-demo-backups",
    "spendrift-demo-logs",
    "spendrift-demo-ml-artifacts",
]

GCS_OPERATIONS = ["GET", "PUT", "LIST", "DELETE", "COPY"]
GCS_JOBS = ["etl-pipeline", "backup-job", "ml-training", "log-archiver", None]


# ── Helpers ──────────────────────────────────────────────────────────────────
def jitter(value: float, pct: float = 0.15) -> float:
    """Add ±pct% random noise to a value."""
    return value * (1 + random.uniform(-pct, pct))


def severity_from_z(z: float) -> str:
    if z >= 4.0:
        return "critical"
    elif z >= 3.0:
        return "high"
    elif z >= 2.5:
        return "medium"
    return "low"


# ── Data generation ──────────────────────────────────────────────────────────
def generate_billing_records(now: datetime) -> list[dict]:
    records = []
    spike_date = now - timedelta(days=SPIKE_DAY_OFFSET)

    for day_offset in range(DAYS):
        date = now - timedelta(days=DAYS - day_offset)

        for service, cfg in SERVICES.items():
            low, high = cfg["daily_cost_range"]
            base_cost = random.uniform(low, high)

            # Inject Compute Engine spike 3 days ago (~3.5x normal)
            is_spike = (
                service == "Compute Engine"
                and date.date() == spike_date.date()
            )
            if is_spike:
                base_cost *= 3.5
                print(f"  💥 Injecting Compute Engine spike on {date.date()} — ${base_cost:.2f}")

            sku = random.choice(cfg["skus"])
            usage_amount = jitter(base_cost * random.uniform(0.8, 1.5))

            records.append({
                "project_id": PROJECT_ID,
                "service": service,
                "sku": sku,
                "usage_date": date.replace(hour=0, minute=0, second=0, microsecond=0),
                "cost_usd": round(jitter(base_cost), 6),
                "usage_amount": round(usage_amount, 4),
                "usage_unit": cfg["unit"],
                "resource_name": f"projects/{PROJECT_ID}/services/{service.lower().replace(' ', '-')}",
                "labels": json.dumps({"env": "production", "team": "platform"}),
            })

    return records


def generate_gcs_records(now: datetime) -> list[dict]:
    records = []
    spike_date = now - timedelta(days=GCS_SPIKE_DAY_OFFSET)
    spike_bucket = "spendrift-demo-raw-data"

    for day_offset in range(30):  # last 30 days of GCS data
        date = now - timedelta(days=30 - day_offset)

        for bucket in GCS_BUCKETS:
            for operation in GCS_OPERATIONS:
                base_requests = random.randint(1000, 8000)
                cost = base_requests * 0.000004  # ~$0.004 per 1000 ops

                # Inject GCS spike: 878% increase on spike_bucket yesterday
                is_gcs_spike = (
                    bucket == spike_bucket
                    and operation == "GET"
                    and date.date() == spike_date.date()
                )
                if is_gcs_spike:
                    base_requests = int(base_requests * 9.78)  # ~878% spike
                    cost = base_requests * 0.000004
                    print(f"  💥 Injecting GCS spike on {bucket} {date.date()} — {base_requests:,} GET requests")

                job = random.choice(GCS_JOBS)
                records.append({
                    "bucket_name": bucket,
                    "operation": operation,
                    "request_count": base_requests,
                    "usage_date": date.replace(hour=0, minute=0, second=0, microsecond=0),
                    "job_name": job,
                    "cost_usd": round(cost, 6),
                })

    return records


def compute_anomalies(billing_records: list[dict], now: datetime) -> list[dict]:
    """
    Simple z-score anomaly detection on daily Compute Engine spend.
    Looks at last 30 days as baseline, flags anything > 2.5 std devs.
    """
    from statistics import mean, stdev

    # Group Compute Engine costs by date
    daily: dict[str, float] = {}
    for r in billing_records:
        if r["service"] == "Compute Engine":
            key = str(r["usage_date"].date())
            daily[key] = daily.get(key, 0) + r["cost_usd"]

    if len(daily) < 7:
        return []

    dates = sorted(daily.keys())
    costs = [daily[d] for d in dates]

    # Use all but last 3 days as baseline
    baseline = costs[:-3]
    if len(baseline) < 7:
        return []

    mu = mean(baseline)
    sigma = stdev(baseline)

    anomalies = []
    for i, (date_str, cost) in enumerate(zip(dates, costs)):
        date = datetime.fromisoformat(date_str)
        if sigma == 0:
            continue
        z = (cost - mu) / sigma
        if z > 2.5:
            anomalies.append({
                "project_id": PROJECT_ID,
                "service": "Compute Engine",
                "anomaly_date": date,
                "expected_cost": round(mu, 4),
                "actual_cost": round(cost, 4),
                "z_score": round(z, 4),
                "severity": severity_from_z(z),
                "is_resolved": False,
                "notes": None,
            })
            print(f"  🚨 Anomaly detected: {date_str} z={z:.2f} actual=${cost:.2f} expected=${mu:.2f} [{severity_from_z(z)}]")

    return anomalies


# ── DB insertion ─────────────────────────────────────────────────────────────
async def seed(db_url: str):
    print("\n🌱 Spendrift mock data seeder")
    print("=" * 50)

    conn = await asyncpg.connect(db_url)
    now = datetime.utcnow()

    try:
        # Billing records
        print(f"\n📊 Generating {DAYS} days of billing records...")
        billing_records = generate_billing_records(now)

        await conn.executemany(
            """
            INSERT INTO billing_records
                (project_id, service, sku, usage_date, cost_usd, usage_amount, usage_unit, resource_name, labels)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
            ON CONFLICT DO NOTHING
            """,
            [
                (
                    r["project_id"], r["service"], r["sku"], r["usage_date"],
                    r["cost_usd"], r["usage_amount"], r["usage_unit"],
                    r["resource_name"], r["labels"],
                )
                for r in billing_records
            ],
        )
        print(f"  ✅ Inserted {len(billing_records)} billing records")

        # GCS records
        print(f"\n🪣 Generating GCS usage records...")
        gcs_records = generate_gcs_records(now)

        await conn.executemany(
            """
            INSERT INTO gcs_usage_records
                (bucket_name, operation, request_count, usage_date, job_name, cost_usd)
            VALUES ($1, $2, $3, $4, $5, $6)
            ON CONFLICT DO NOTHING
            """,
            [
                (
                    r["bucket_name"], r["operation"], r["request_count"],
                    r["usage_date"], r["job_name"], r["cost_usd"],
                )
                for r in gcs_records
            ],
        )
        print(f"  ✅ Inserted {len(gcs_records)} GCS usage records")

        # Anomalies
        print(f"\n🔍 Running anomaly detection on seeded data...")
        anomaly_records = compute_anomalies(billing_records, now)

        if anomaly_records:
            await conn.executemany(
                """
                INSERT INTO anomalies
                    (project_id, service, anomaly_date, expected_cost, actual_cost, z_score, severity, is_resolved, notes)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                ON CONFLICT DO NOTHING
                """,
                [
                    (
                        r["project_id"], r["service"], r["anomaly_date"],
                        r["expected_cost"], r["actual_cost"], r["z_score"],
                        r["severity"], r["is_resolved"], r["notes"],
                    )
                    for r in anomaly_records
                ],
            )
            print(f"  ✅ Inserted {len(anomaly_records)} anomalies")
        else:
            print("  ℹ️  No anomalies detected (try adjusting ANOMALY_Z_SCORE_THRESHOLD)")

        # Summary
        total_spend = sum(r["cost_usd"] for r in billing_records)
        print(f"\n✅ Done!")
        print(f"   Total mock spend: ${total_spend:,.2f} over {DAYS} days")
        print(f"   Avg daily spend:  ${total_spend / DAYS:,.2f}")
        print(f"\n🚀 Start the stack: docker compose up --build")
        print(f"   API docs:         http://localhost:8000/docs")
        print(f"   Dashboard:        http://localhost:3000")
        print(f"   Grafana:          http://localhost:3001  (admin/admin)")

    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(seed(DB_URL))
