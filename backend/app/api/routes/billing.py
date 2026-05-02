from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from datetime import datetime, timedelta
from typing import Optional
from app.core.database import get_db
from app.models.billing import BillingRecord

router = APIRouter()


@router.get("/summary")
async def get_billing_summary(
    days: int = Query(default=30, ge=1, le=365),
    project_id: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """Get total spend summary grouped by service."""
    since = datetime.utcnow() - timedelta(days=days)

    query = (
        select(
            BillingRecord.service,
            func.sum(BillingRecord.cost_usd).label("total_cost"),
            func.count(BillingRecord.id).label("record_count"),
        )
        .where(BillingRecord.usage_date >= since)
        .group_by(BillingRecord.service)
        .order_by(func.sum(BillingRecord.cost_usd).desc())
    )

    if project_id:
        query = query.where(BillingRecord.project_id == project_id)

    result = await db.execute(query)
    rows = result.all()

    return {
        "period_days": days,
        "services": [
            {"service": r.service, "total_cost_usd": round(r.total_cost, 4), "record_count": r.record_count}
            for r in rows
        ],
        "total_usd": round(sum(r.total_cost for r in rows), 4),
    }


@router.get("/daily")
async def get_daily_spend(
    days: int = Query(default=30, ge=1, le=365),
    service: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """Get daily spend timeseries."""
    since = datetime.utcnow() - timedelta(days=days)

    query = (
        select(
            func.date_trunc("day", BillingRecord.usage_date).label("date"),
            BillingRecord.service,
            func.sum(BillingRecord.cost_usd).label("daily_cost"),
        )
        .where(BillingRecord.usage_date >= since)
        .group_by(func.date_trunc("day", BillingRecord.usage_date), BillingRecord.service)
        .order_by(func.date_trunc("day", BillingRecord.usage_date))
    )

    if service:
        query = query.where(BillingRecord.service == service)

    result = await db.execute(query)
    rows = result.all()

    return {
        "period_days": days,
        "data": [
            {"date": str(r.date.date()), "service": r.service, "cost_usd": round(r.daily_cost, 4)}
            for r in rows
        ],
    }


@router.get("/services")
async def get_services(db: AsyncSession = Depends(get_db)):
    """List all unique GCP services in billing data."""
    result = await db.execute(select(BillingRecord.service).distinct())
    return {"services": [r[0] for r in result.all()]}
