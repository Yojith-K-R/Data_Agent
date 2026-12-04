import psycopg
import pytest
from unittest.mock import AsyncMock, MagicMock
import asyncio
from data_agent.database.database import (
    DatabaseQueryError,
    DatabaseUtils,
    QueryResult,
)


@pytest.mark.anyio
async def test_run_sql_query_returns_structured_result():
    mock_pool = MagicMock()
    mock_connection = MagicMock()
    mock_cursor = AsyncMock()

    mock_cursor.description = [
        MagicMock(name="id"),
        MagicMock(name="name"),
    ]

    mock_cursor.description[0].name = "id"
    mock_cursor.description[1].name = "name"

    mock_cursor.fetchall.return_value = [
        (1, "Alice"),
        (2, "Bob"),
    ]

    mock_connection.cursor.return_value.__aenter__ = AsyncMock(
        return_value=mock_cursor
    )

    mock_pool.connection.return_value.__aenter__ = AsyncMock(
        return_value=mock_connection
    )

    db = DatabaseUtils(mock_pool)

    result = await db.run_sql_query(
        "SELECT id, name FROM users"
    )

    assert isinstance(result, QueryResult)
    assert result.columns == ["id", "name"]
    assert result.rows == [
        (1, "Alice"),
        (2, "Bob"),
    ]
    assert result.row_count == 2
    assert result.execution_time_ms >= 0


@pytest.mark.anyio
async def test_database_query_error_is_wrapped():
    mock_pool = MagicMock()
    mock_connection = MagicMock()
    mock_cursor = AsyncMock()

    mock_cursor.execute.side_effect = psycopg.Error(
        "query failed"
    )

    mock_connection.cursor.return_value.__aenter__ = AsyncMock(
        return_value=mock_cursor
    )

    mock_pool.connection.return_value.__aenter__ = AsyncMock(
        return_value=mock_connection
    )

    db = DatabaseUtils(mock_pool)

    with pytest.raises(DatabaseQueryError):
        await db.run_sql_query(
            "SELECT * FROM users"
        )


import asyncio

@pytest.mark.anyio
async def test_concurrent_query_execution():
    """
    Simulate 20 simultaneous database query requests to verify connection pool
    handling under load.
    """
    mock_pool = MagicMock()
    mock_connection = MagicMock()
    mock_cursor = AsyncMock()

    # Setup mock query description and return values
    mock_cursor.description = [MagicMock(name="id")]
    mock_cursor.description[0].name = "id"
    mock_cursor.fetchall.return_value = [(1,)]

    # Mock async context managers used in DatabaseUtils
    mock_connection.cursor.return_value.__aenter__ = AsyncMock(return_value=mock_cursor)
    mock_pool.connection.return_value.__aenter__ = AsyncMock(return_value=mock_connection)

    db = DatabaseUtils(mock_pool)

    # asyncio.gather fires all 20 coroutines concurrently
    tasks = [db.run_sql_query("SELECT 1") for _ in range(20)]
    results = await asyncio.gather(*tasks)

    # Verify all 20 calls completed successfully
    assert len(results) == 20
    for res in results:
        assert isinstance(res, QueryResult)
        assert res.row_count == 1