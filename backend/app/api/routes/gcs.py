from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.core.database import get_db
from app.models.billing import GCSUsageRecord

router = APIRouter()


@router.get("/usage")
async def get_gcs_usage(
    days: int = Query(default=7, ge=1, le=90),
    db: AsyncSession = Depends(get_db),
):
    """Get GCS API usage grouped by bucket."""
    from datetime import datetime, timedelta
    since = datetime.utcnow() - timedelta(days=days)

    result = await db.execute(
        select(
            GCSUsageRecord.bucket_name,
            GCSUsageRecord.operation,
            func.sum(GCSUsageRecord.request_count).label("total_requests"),
            func.sum(GCSUsageRecord.cost_usd).label("total_cost"),
        )
        .where(GCSUsageRecord.usage_date >= since)
        .group_by(GCSUsageRecord.bucket_name, GCSUsageRecord.operation)
        .order_by(func.sum(GCSUsageRecord.request_count).desc())
    )
    rows = result.all()

    return {
        "period_days": days,
        "buckets": [
            {
                "bucket": r.bucket_name,
                "operation": r.operation,
                "total_requests": r.total_requests,
                "total_cost_usd": round(r.total_cost, 4),
            }
            for r in rows
        ],
    }


@router.get("/spikes")
async def get_gcs_spikes(db: AsyncSession = Depends(get_db)):
    """Get buckets with unusual API usage (potential spikes)."""
    from datetime import datetime, timedelta

    # Compare last 24h vs 7-day average
    now = datetime.utcnow()
    yesterday = now - timedelta(days=1)
    week_ago = now - timedelta(days=7)

    recent = await db.execute(
        select(
            GCSUsageRecord.bucket_name,
            func.sum(GCSUsageRecord.request_count).label("recent_requests"),
        )
        .where(GCSUsageRecord.usage_date >= yesterday)
        .group_by(GCSUsageRecord.bucket_name)
    )

    baseline = await db.execute(
        select(
            GCSUsageRecord.bucket_name,
            func.avg(GCSUsageRecord.request_count).label("avg_requests"),
        )
        .where(GCSUsageRecord.usage_date.between(week_ago, yesterday))
        .group_by(GCSUsageRecord.bucket_name)
    )

    recent_map = {r.bucket_name: r.recent_requests for r in recent.all()}
    baseline_map = {r.bucket_name: r.avg_requests for r in baseline.all()}

    spikes = []
    for bucket, recent_count in recent_map.items():
        avg = baseline_map.get(bucket, 0)
        if avg > 0 and recent_count > avg * 2:
            spikes.append({
                "bucket": bucket,
                "recent_requests": recent_count,
                "baseline_avg": round(avg, 2),
                "spike_ratio": round(recent_count / avg, 2),
            })

    return {"spikes": sorted(spikes, key=lambda x: x["spike_ratio"], reverse=True)}
