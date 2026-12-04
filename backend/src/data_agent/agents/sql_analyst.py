from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from data_agent.database.database import DatabaseQueryError, DatabaseUtils
from data_agent.llm.llm_pick import llm_pick
from data_agent.models.schema import AgentState
from data_agent.security.sql_validator import (
    SQLValidationError,
    enforce_limit,
    validate_sql,
)

MAX_RETRIES = 2


async def generate_sql(
    state: AgentState,
    config,
) -> AgentState:
    """
    Generate SQL from the user's question.

    If the previous attempt failed validation or execution,
    include the previous SQL and error so the LLM can correct it.
    """

    pool = config["configurable"]["db_pool"]
    request_id = config.get("configurable", {}).get("request_id", "unknown")
    state.request_id=request_id

    db_obj = DatabaseUtils(pool)

    schema_info = await db_obj.schema_details("public")

    system_message = """
You are an SQL analyst agent.

Your task is to convert a user's natural-language question
into a PostgreSQL SQL query.

Security rules:
- Generate only SQL.
- Do not provide explanations.
- Generate read-only SQL only.
- Never generate INSERT, UPDATE, DELETE, DROP, ALTER, CREATE,
  TRUNCATE, GRANT, REVOKE, or other database-changing statements.
- Do not generate multiple SQL statements.
- Use only tables and columns that exist in the provided schema.
- Unless the user explicitly asks for a specific number of rows,
  return at most 10 rows.
- Correct any previous SQL based on the provided error.
- Return only the corrected SQL query.
"""

    human_message = f"""
User question:
{state.user_question}

Database schema:
{schema_info}
"""

    if state.generated_sql_query is not None:
        error = state.validation_error or state.execution_error

        human_message += f"""

Previous SQL:
{state.generated_sql_query}

Previous error:
{error}

Generate a corrected SQL query.
"""

    llm = llm_pick("medium")

    response = await llm.ainvoke(
        [
            SystemMessage(content=system_message),
            HumanMessage(content=human_message),
        ]
    )

    sql = response.content.strip()

    # Remove Markdown SQL fences if the LLM returns them.
    if sql.startswith("```"):
        lines = sql.splitlines()

        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]

        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]

        sql = "\n".join(lines).strip()

    state.generated_sql_query = sql

    return state


def validate(state: AgentState) -> AgentState:
    """
    Validate the generated SQL and enforce the maximum row limit.
    """

    try:
        validated_sql = validate_sql(
            state.generated_sql_query or ""
        )

        limited_sql = enforce_limit(validated_sql)

        state.generated_sql_query = limited_sql
        state.validation_error = None

        return state

    except SQLValidationError as exc:
        state.validation_error = str(exc)
        state.retry_count += 1

        return state


async def execute(
    state: AgentState,
    config,
    
) -> AgentState:
    """
    Execute validated SQL against the database.

    Database errors are captured in the state so the graph can
    regenerate SQL instead of immediately terminating.
    """

    pool = config["configurable"]["db_pool"]

    db_obj = DatabaseUtils(pool)

    try:
        execution_result = await db_obj.run_sql_query(
            state.generated_sql_query or ""
        )

        state.sql_query_execution_result = execution_result
        state.execution_error = None

        return state

    except DatabaseQueryError as exc:
        state.execution_error = str(exc)
        state.retry_count += 1

        return state


async def answer(state: AgentState) -> AgentState:
    """
    Generate the final natural-language answer from the SQL result.
    """

    execution_result = state.sql_query_execution_result

    if execution_result is None:
        state.final_answer = (
            "The query executed successfully, but no result was returned."
        )

        state.messages = [
            AIMessage(content=state.final_answer)
        ]

        return state

    llm = llm_pick("low")

    prompt = f"""
Answer the user's question based on the SQL execution result.

User question:
{state.user_question}

SQL execution result:
Columns: {execution_result.columns}
Rows: {execution_result.rows}
Row count: {execution_result.row_count}
Execution time: {execution_result.execution_time_ms} ms

Provide a concise and useful natural-language answer.
"""

    llm_response = await llm.ainvoke(prompt)

    state.final_answer = llm_response.content

    state.messages = [
        AIMessage(content=state.final_answer)
    ]

    return state


def refuse(state: AgentState) -> AgentState:
    """
    Gracefully terminate the workflow after retry attempts are exhausted.
    """

    error = (
        state.validation_error
        or state.execution_error
        or "The SQL query could not be processed."
    )

    message = (
        "I couldn't execute the query safely after "
        f"{MAX_RETRIES} correction attempts. "
        f"Reason: {error}"
        f"Request ID: {state.request_id}"
    )

    state.final_answer = message

    state.messages = [
        AIMessage(content=message)
    ]

    return state


def route_after_validation(state: AgentState) -> str:
    """
    Decide what to do after SQL validation.
    """

    # Validation succeeded.
    if state.validation_error is None:
        return "execute"

    # Validation failed.
    # Retry if correction attempts are still available.
    if state.retry_count < MAX_RETRIES:
        return "retry"

    # No retries remaining.
    return "blocked"


def check_validation(state: AgentState) -> str:
    """Return the validation status expected by existing callers."""
    return "safe" if state.validation_error is None else "blocked"


def route_after_execution(state: AgentState) -> str:
    """
    Decide what to do after SQL execution.
    """

    # Execution succeeded.
    if state.execution_error is None:
        return "answer"

    # Execution failed.
    # Retry if correction attempts are still available.
    if state.retry_count < MAX_RETRIES:
        return "retry"

    # No retries remaining.
    return "failed"


graph = StateGraph(AgentState)

graph.add_node("generate_sql", generate_sql)
graph.add_node("validate", validate)
graph.add_node("execute", execute)
graph.add_node("answer", answer)
graph.add_node("refuse", refuse)


# -------------------------
# Graph flow
# -------------------------

graph.add_edge(
    START,
    "generate_sql",
)

graph.add_edge(
    "generate_sql",
    "validate",
)


graph.add_conditional_edges(
    "validate",
    route_after_validation,
    {
        "execute": "execute",
        "retry": "generate_sql",
        "blocked": "refuse",
    },
)


graph.add_conditional_edges(
    "execute",
    route_after_execution,
    {
        "answer": "answer",
        "retry": "generate_sql",
        "failed": "refuse",
    },
)


graph.add_edge(
    "answer",
    END,
)

graph.add_edge(
    "refuse",
    END,
)


sql_agent_workflow = graph.compile()