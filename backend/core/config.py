import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    app_name: str = "Fund Weekly Report API"
    app_version: str = "2.0.0"
    app_env: str = os.getenv("APP_ENV", "dev")

    host: str = os.getenv("API_HOST", "0.0.0.0")
    port: int = int(os.getenv("API_PORT", "5000"))

    cors_allow_origins: list[str] = None

    default_index_id: str = os.getenv("DEFAULT_INDEX_ID", "8841388.WI")

    db_host: str = os.getenv("DB_HOST", "192.168.2.231")
    db_port: int = int(os.getenv("DB_PORT", "3306"))
    db_user: str = os.getenv("DB_USER", "lichenghao")
    db_pass: str = os.getenv("DB_PASS", "Xm_260113")
    db_name: str = os.getenv("DB_NAME", "oakamc_dev")

    def __post_init__(self):
        origins_raw = os.getenv("CORS_ALLOW_ORIGINS", "*")
        origins = [o.strip() for o in origins_raw.split(",") if o.strip()]
        object.__setattr__(self, "cors_allow_origins", origins if origins else ["*"])


settings = Settings()
