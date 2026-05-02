from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # App
    APP_NAME: str = "Spendrift"
    ENV: str = "development"
    DEBUG: bool = True

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://spendrift:spendrift@localhost:5432/spendrift"

    # Redis
    REDIS_URL: str = "redis://localhost:6379"

    # GCP
    GCP_PROJECT_ID: str = ""
    BIGQUERY_DATASET: str = "spendrift_billing"
    BIGQUERY_TABLE: str = "billing_export"

    # Anomaly detection
    ANOMALY_Z_SCORE_THRESHOLD: float = 2.5
    ANOMALY_LOOKBACK_DAYS: int = 30

    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
