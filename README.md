# Spendrift 💸

**Cloud Cost Intelligence & Anomaly Detection Platform for GCP**

Spendrift detects billing anomalies, traces GCS API usage spikes to specific buckets and jobs, and surfaces cost waste via Prometheus alerts and a React dashboard.

## Architecture

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│  React UI   │───▶│  FastAPI    │───▶│  BigQuery   │
│  (Recharts) │    │  Backend    │    │  (GCP)      │
└─────────────┘    └──────┬──────┘    └─────────────┘
                          │
              ┌───────────┼───────────┐
              ▼           ▼           ▼
         PostgreSQL     Redis     Prometheus
                                     │
                                  Grafana
```

## Stack

- **Backend:** Python, FastAPI, SQLAlchemy (async), Alembic
- **Data:** GCP BigQuery, Cloud Monitoring
- **Cache:** Redis
- **Metrics:** Prometheus + Grafana
- **Frontend:** React, Recharts, Tailwind CSS
- **Infra:** Docker, Terraform, Helm, GKE

## Getting Started

```bash
# 1. Clone
git clone https://github.com/rubrx/spendrift.git
cd spendrift

# 2. Set up env
cp .env.example .env
# Edit .env with your GCP project ID

# 3. Run everything
docker compose up --build

# 4. Load mock data (no real GCP billing needed)
python scripts/seed_mock_data.py
```

## Endpoints

| URL | Description |
|-----|-------------|
| http://localhost:8000/docs | API docs |
| http://localhost:3000 | React dashboard |
| http://localhost:9090 | Prometheus |
| http://localhost:3001 | Grafana (admin/admin) |
| http://localhost:8000/metrics | Raw metrics |

## License

MIT
