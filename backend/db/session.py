from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from core.config import settings


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    conn = (
        f"mysql+pymysql://{settings.db_user}:{settings.db_pass}"
        f"@{settings.db_host}:{settings.db_port}/{settings.db_name}"
    )
    return create_engine(conn)
