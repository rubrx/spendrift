from prometheus_client import Counter, Gauge, Histogram, CollectorRegistry

registry = CollectorRegistry()

# Cost metrics
total_spend_gauge = Gauge(
    "spendrift_total_spend_usd",
    "Total GCP spend in USD",
    ["project", "service"],
    registry=registry,
)

daily_spend_gauge = Gauge(
    "spendrift_daily_spend_usd",
    "Daily GCP spend in USD",
    ["project", "service", "date"],
    registry=registry,
)

# Anomaly metrics
anomaly_detected_counter = Counter(
    "spendrift_anomalies_detected_total",
    "Total number of cost anomalies detected",
    ["service", "severity"],
    registry=registry,
)

anomaly_score_gauge = Gauge(
    "spendrift_anomaly_z_score",
    "Z-score of the latest spend anomaly",
    ["service"],
    registry=registry,
)

# GCS metrics
gcs_api_requests_gauge = Gauge(
    "spendrift_gcs_api_requests_total",
    "Total GCS API requests by bucket",
    ["bucket", "operation"],
    registry=registry,
)

# API metrics
api_request_duration = Histogram(
    "spendrift_api_request_duration_seconds",
    "API request duration in seconds",
    ["method", "endpoint"],
    registry=registry,
)

api_requests_total = Counter(
    "spendrift_api_requests_total",
    "Total API requests",
    ["method", "endpoint", "status"],
    registry=registry,
)
