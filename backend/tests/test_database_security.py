import psycopg2
import pytest

from data_agent.config import get_settings


def test_readonly_role_rejects_insert():
    settings = get_settings()

    connection = psycopg2.connect(
        host=settings.host,
        port=settings.port,
        user=settings.user,
        password=settings.password,
        database=settings.database,
    )

    try:
        with connection.cursor() as cursor:
            # Intentionally bypass SQLGlot and execute SQL directly.
            # PostgreSQL itself must reject this operation.
            with pytest.raises(
                (
                    psycopg2.errors.InsufficientPrivilege,
                    psycopg2.errors.ReadOnlySqlTransaction,
                )
            ):
                cursor.execute(
                    "INSERT INTO users DEFAULT VALUES"
                )

    finally:
        connection.rollback()
        connection.close()