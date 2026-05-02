from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Optional
from app.core.database import get_db
from app.models.billing import Anomaly

router = APIRouter()


@router.get("/")
async def list_anomalies(
    resolved: Optional[bool] = None,
    severity: Optional[str] = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    """List detected anomalies."""
    query = select(Anomaly).order_by(Anomaly.detected_at.desc()).limit(limit)

    if resolved is not None:
        query = query.where(Anomaly.is_resolved == resolved)
    if severity:
        query = query.where(Anomaly.severity == severity)

    result = await db.execute(query)
    anomalies = result.scalars().all()

    return {
        "anomalies": [
            {
                "id": a.id,
                "service": a.service,
                "anomaly_date": str(a.anomaly_date.date()),
                "expected_cost_usd": round(a.expected_cost, 4),
                "actual_cost_usd": round(a.actual_cost, 4),
                "z_score": round(a.z_score, 3),
                "severity": a.severity,
                "is_resolved": a.is_resolved,
                "detected_at": a.detected_at.isoformat(),
            }
            for a in anomalies
        ],
        "total": len(anomalies),
    }


@router.patch("/{anomaly_id}/resolve")
async def resolve_anomaly(
    anomaly_id: int,
    notes: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """Mark an anomaly as resolved."""
    result = await db.execute(select(Anomaly).where(Anomaly.id == anomaly_id))
    anomaly = result.scalar_one_or_none()

    if not anomaly:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Anomaly not found")

    anomaly.is_resolved = True
    if notes:
        anomaly.notes = notes
    await db.commit()

    return {"message": "Anomaly resolved", "id": anomaly_id}
