import sqlglot
from sqlglot import exp


class SQLValidationError(Exception):
    """Raised when generated SQL violates read-only execution rules."""


def _strip_markdown_fences(sql: str) -> str:
    """Remove Markdown SQL fences if present."""
    sql = sql.strip()

    if not sql.startswith("```"):
        return sql

    lines = sql.splitlines()

    if lines and lines[0].strip().startswith("```"):
        lines = lines[1:]

    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]

    return "\n".join(lines).strip()


def validate_sql(sql: str) -> str:
    """
    Validate that SQL contains exactly one read-only PostgreSQL query.

    Allowed:
    - SELECT
    - WITH ... SELECT
    - UNION
    - INTERSECT
    - EXCEPT

    Raises SQLValidationError for anything else.
    """

    if not sql or not sql.strip():
        raise SQLValidationError("SQL query is empty.")

    sql = _strip_markdown_fences(sql)

    try:
        statements = sqlglot.parse(sql, read="postgres")
    except sqlglot.errors.ParseError as exc:
        raise SQLValidationError(
            "Generated SQL could not be parsed."
        ) from exc

    if len(statements) != 1:
        raise SQLValidationError(
            "Multiple SQL statements are not allowed."
        )

    statement = statements[0]

    # Explicit allow-list for query roots.
    allowed_query_types = (
        exp.Select,
        exp.Union,
        exp.Intersect,
        exp.Except,
    )

    if not isinstance(statement, allowed_query_types):
        raise SQLValidationError(
            "Only read-only SELECT queries are allowed."
        )

    # SELECT INTO creates a table, so reject it.
    if isinstance(statement, exp.Select) and statement.args.get("into"):
        raise SQLValidationError(
            "SELECT INTO is not allowed."
        )

    # Defense-in-depth: explicitly reject database-changing
    # and administrative operations anywhere in the AST.
    forbidden_expressions = (
        exp.Insert,
        exp.Update,
        exp.Delete,
        exp.Create,
        exp.Drop,
        exp.Alter,
        exp.TruncateTable,
        exp.Grant,
        exp.Revoke,
        exp.Command,
    )

    if statement.find(*forbidden_expressions):
        raise SQLValidationError(
            "SQL contains a forbidden database operation."
        )

    return statement.sql(dialect="postgres")


def enforce_limit(sql: str, max_rows: int = 500) -> str:
    """
    Ensure a read-only query cannot return more than max_rows rows.

    - No LIMIT -> add max_rows.
    - LIMIT <= max_rows -> keep it.
    - LIMIT > max_rows -> reduce it.
    """

    if max_rows <= 0:
        raise ValueError("max_rows must be greater than zero.")

    try:
        statement = sqlglot.parse_one(sql, read="postgres")
    except sqlglot.errors.ParseError as exc:
        raise SQLValidationError(
            "SQL could not be parsed while enforcing row limit."
        ) from exc

    limit = statement.args.get("limit")

    if limit is None:
        statement = statement.limit(max_rows)
    else:
        limit_expression = limit.expression

        if (
            isinstance(limit_expression, exp.Literal)
            and limit_expression.is_number
        ):
            current_limit = int(limit_expression.this)

            if current_limit > max_rows:
                limit_expression.replace(
                    exp.Literal.number(max_rows)
                )
        else:
            raise SQLValidationError(
                "Dynamic or non-numeric LIMIT values are not allowed."
            )

    return statement.sql(dialect="postgres")