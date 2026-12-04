import asyncio
import sys
from dataclasses import dataclass
from time import perf_counter

import psycopg
from psycopg_pool import AsyncConnectionPool
from data_agent.database.pool import create_database_pool

pool = create_database_pool()

class DatabaseError(Exception):
    """Base exception for database-related errors."""

    error_code = "database_error"


class DatabaseConnectionError(DatabaseError):
    """Raised when a database connection cannot be established."""

    error_code = "database_connection_error"


class DatabaseQueryError(DatabaseError):
    """Raised when a database query fails."""

    error_code = "database_query_error"


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[tuple]
    row_count: int
    execution_time_ms: float
    truncated: bool = False


class DatabaseUtils:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def schema_details(self, schema_name: str = "public") -> str:
        """
        Retrieves database schema (tables, columns, and sample rows)
        formatted cleanly for LLM context.
        """
        try:
            # Lease a single connection safely from the pool
            async with self.pool.connection() as connection:
                async with connection.cursor() as cursor:
                    # 1. Fetch all table names in the schema
                    await cursor.execute(
                        """
                        SELECT table_name
                        FROM information_schema.tables
                        WHERE table_schema = %s
                        AND table_type = 'BASE TABLE'
                        ORDER BY table_name;
                        """,
                        (schema_name,),
                    )
                    tables = await cursor.fetchall()

                    schema_context = ""

                    # 2. Iterate over each table to fetch column details and sample data
                    for (table_name,) in tables:
                        schema_context += f"Table: {table_name}\n"

                        await cursor.execute(
                            """
                            SELECT column_name, data_type
                            FROM information_schema.columns
                            WHERE table_schema = %s
                            AND table_name = %s
                            ORDER BY ordinal_position;
                            """,
                            (schema_name, table_name),
                        )
                        columns = await cursor.fetchall()
                        
                        schema_context += "Columns:\n"
                        for column_name, data_type in columns:
                            schema_context += f"  - {column_name}: {data_type}\n"

                        # Fetch top 3 sample rows for context
                        await cursor.execute(
                            f'SELECT * FROM "{schema_name}"."{table_name}" LIMIT 3;'
                        )
                        sample_data = await cursor.fetchall()
                        
                        schema_context += "Sample Rows:\n"
                        for row in sample_data:
                            schema_context += f"  {row}\n"
                        schema_context += "\n"

                    return schema_context

        except psycopg.Error as exc:
            # Wrap PostgreSQL specific errors into our application domain error
            raise DatabaseQueryError(
                f"Failed to retrieve database schema: {exc}"
            ) from exc
        try:
            async with self.pool.connection() as connection:
                async with connection.cursor() as cursor:

                    await cursor.execute(
                        """
                        SELECT table_name
                        FROM information_schema.tables
                        WHERE table_schema = %s
                        AND table_type = 'BASE TABLE'
                        ORDER BY table_name;
                        """,
                        (schema_name,),
                    )

                    tables = await cursor.fetchall()

                    schema_context = ""

                    for (table_name,) in tables:
                        schema_context += (
                            f"These are the complete information "
                            f"for the table {table_name}\n"
                        )

                        await cursor.execute(
                            """
                            SELECT column_name, data_type
                            FROM information_schema.columns
                            WHERE table_schema = %s
                            AND table_name = %s
                            ORDER BY ordinal_position;
                            """,
                            (schema_name, table_name),
                        )

                        columns = await cursor.fetchall()

                        schema_context += "Below is the column information\n"

                        for column_name, data_type in columns:
                            schema_context += (
                                f"{column_name} : {data_type}\n"
                            )

                        await cursor.execute(
                            f"""
                            SELECT *
                            FROM "{schema_name}"."{table_name}"
                            LIMIT 5;
                            """
                        )

                        sample_data = await cursor.fetchall()

                        schema_context += (
                            "Below is the sample data from the table\n"
                        )

                        for row in sample_data:
                            schema_context += f"  {row},\n"

                        schema_context += "\n\n"

                    return schema_context

        except psycopg.Error as exc:
            raise DatabaseQueryError(
                f"Failed to retrieve database schema: {exc}"
            ) from exc

    async def run_sql_query(self, query: str) -> QueryResult:
        try:
            start_time = perf_counter()

            async with self.pool.connection() as connection:
                async with connection.cursor() as cursor:
                    await cursor.execute(query)

                    rows = await cursor.fetchall()

                    columns = [
                        description.name
                        for description in cursor.description
                    ]

            execution_time_ms = (perf_counter() - start_time) * 1000

            return QueryResult(
                columns=columns,
                rows=rows,
                row_count=len(rows),
                execution_time_ms=round(execution_time_ms, 2),
            )

        except psycopg.Error as exc:
            raise DatabaseQueryError(
                f"Failed to execute SQL query: {exc}"
            ) from exc
        
if __name__ == "__main__":
    async def main():
        await pool.open()
        try:
            db_obj = DatabaseUtils(pool)
            result = await db_obj.run_sql_query(
                "SELECT * FROM users ORDER BY user_id LIMIT 10"
            )
            print(result)
        finally:
            await pool.close()

    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())

