from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response
import time

from app.core.config import settings
from app.core.database import engine, Base
from app.core.redis import init_redis, close_redis
from app.core.metrics import api_request_duration, api_requests_total, registry
from app.api.routes import billing, anomalies, gcs, health


app = FastAPI(
    title="Spendrift API",
    description="GCP Cloud Cost Intelligence & Anomaly Detection Platform",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Prometheus middleware
@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    duration = time.time() - start

    api_request_duration.labels(
        method=request.method,
        endpoint=request.url.path,
    ).observe(duration)

    api_requests_total.labels(
        method=request.method,
        endpoint=request.url.path,
        status=response.status_code,
    ).inc()

    return response


# Startup / shutdown
@app.on_event("startup")
async def startup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await init_redis()


@app.on_event("shutdown")
async def shutdown():
    await close_redis()


# Routes
app.include_router(health.router, tags=["health"])
app.include_router(billing.router, prefix="/api/v1/billing", tags=["billing"])
app.include_router(anomalies.router, prefix="/api/v1/anomalies", tags=["anomalies"])
app.include_router(gcs.router, prefix="/api/v1/gcs", tags=["gcs"])


# Prometheus metrics endpoint
@app.get("/metrics", include_in_schema=False)
async def metrics():
    return Response(
        generate_latest(registry),
        media_type=CONTENT_TYPE_LATEST,
    )
