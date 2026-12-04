from psycopg_pool import AsyncConnectionPool

from data_agent.config import get_settings


def create_database_pool() -> AsyncConnectionPool:
    settings = get_settings()

    connection_string = (
        f"host={settings.host} "
        f"port={settings.port} "
        f"dbname={settings.database} "
        f"user={settings.user} "
        f"password={settings.password} "
        "sslmode=require"
    )

    return AsyncConnectionPool(
        conninfo=connection_string,
        min_size=1,
        max_size=10,
        open=False,
    )