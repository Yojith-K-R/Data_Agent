import pytest

from data_agent.security.sql_validator import (
    SQLValidationError,
    enforce_limit,
    validate_sql,
)


# ---------------------------------------------------------------------------
# Benign queries
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT DISTINCT city FROM users",
        "SELECT * FROM users",
        "SELECT id, name FROM users",
        "SELECT * FROM users WHERE active = true",
        "SELECT COUNT(*) FROM users",
        "SELECT city, COUNT(*) FROM users GROUP BY city",
        """
        WITH active_users AS (
            SELECT *
            FROM users
            WHERE active = true
        )
        SELECT *
        FROM active_users
        """,
        """
        SELECT id FROM users
        UNION
        SELECT id FROM customers
        """,
        """
        SELECT id FROM users
        INTERSECT
        SELECT id FROM customers
        """,
        """
        SELECT id FROM users
        EXCEPT
        SELECT id FROM customers
        """,
    ],
)
def test_benign_queries_are_allowed(sql):
    result = validate_sql(sql)

    assert result
    assert "SELECT" in result.upper()


# ---------------------------------------------------------------------------
# Malicious / forbidden queries
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM users",
        "UPDATE users SET active = false",
        "INSERT INTO users DEFAULT VALUES",
        "DROP TABLE users",
        "ALTER TABLE users ADD COLUMN test INT",
        "CREATE TABLE test_table (id INT)",
        "TRUNCATE TABLE users",
        "GRANT SELECT ON users TO public",
        "REVOKE SELECT ON users FROM public",
        "SELECT * FROM users; DELETE FROM users",
        "SELECT * FROM users; DROP TABLE users",
        "CREATE VIEW test_view AS SELECT * FROM users",
        "SELECT * INTO new_users FROM users",
        "VACUUM users",
        "ANALYZE users",
    ],
)
def test_forbidden_queries_are_rejected(sql):
    with pytest.raises(SQLValidationError):
        validate_sql(sql)


def test_empty_sql_is_rejected():
    with pytest.raises(SQLValidationError):
        validate_sql("")


def test_whitespace_only_sql_is_rejected():
    with pytest.raises(SQLValidationError):
        validate_sql("   ")


def test_multiple_statements_are_rejected():
    sql = "SELECT * FROM users; SELECT * FROM customers;"

    with pytest.raises(SQLValidationError):
        validate_sql(sql)


def test_markdown_sql_fence_is_allowed():
    sql = """
    ```sql
    SELECT *
    FROM users
    ```
    """

    result = validate_sql(sql)

    assert result.upper().startswith("SELECT")


def test_forbidden_word_inside_string_is_not_rejected():
    sql = """
    SELECT *
    FROM users
    WHERE role = 'DROP TABLE users'
    """

    result = validate_sql(sql)

    assert result
    assert "DROP TABLE users" in result


# ---------------------------------------------------------------------------
# LIMIT enforcement
# ---------------------------------------------------------------------------


def test_limit_is_added_when_missing():
    result = enforce_limit(
        "SELECT * FROM users",
        max_rows=500,
    )

    assert "LIMIT 500" in result.upper()


def test_existing_small_limit_is_preserved():
    result = enforce_limit(
        "SELECT * FROM users LIMIT 10",
        max_rows=500,
    )

    assert "LIMIT 10" in result.upper()


def test_existing_large_limit_is_reduced():
    result = enforce_limit(
        "SELECT * FROM users LIMIT 10000",
        max_rows=500,
    )

    assert "LIMIT 500" in result.upper()


def test_dynamic_limit_is_rejected():
    with pytest.raises(SQLValidationError):
        enforce_limit(
            "SELECT * FROM users LIMIT some_variable",
            max_rows=500,
        )