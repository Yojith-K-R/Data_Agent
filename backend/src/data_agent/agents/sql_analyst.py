from langchain_core.messages import AIMessage,HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from data_agent.config import get_settings
from data_agent.database.database import DatabaseUtils
from data_agent.llm.llm_pick import llm_pick
from data_agent.models.schema import AgentState
from data_agent.security.sql_validator import SQLValidationError, enforce_limit, validate_sql


def generate_sql(state: AgentState) -> AgentState:
    settings = get_settings()

    db_config = {
        "host": settings.host,
        "port": settings.port,
        "user": settings.user,
        "password": settings.password,
        "database": settings.database,
    }

    db_obj = DatabaseUtils(db_config)
    schema_info = db_obj.schema_details("public")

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
- Unless the user explicitly asks for a specific number of rows,
  return at most 10 rows.
- Use only tables and columns that exist in the provided schema.
"""

    human_message = f"""
    User question:
    {state.user_question}

    Database schema:
    {schema_info}
    """
    llm = llm_pick("medium")
    response = llm.invoke([
        SystemMessage(content=system_message),
        HumanMessage(content=human_message)
    ])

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
    try:
        validated_sql = validate_sql(state.generated_sql_query or "")
        limited_sql = enforce_limit(validated_sql)
        state.generated_sql_query = limited_sql
        return state

    except SQLValidationError as exc:
        state.validation_error = str(exc)
        return state


def execute(state: AgentState) -> AgentState:
    sql_query = state.generated_sql_query

    settings = get_settings()

    conn_details = {
        "host": settings.host,
        "port": settings.port,
        "user": settings.user,
        "password": settings.password,
        "database": settings.database,
    }

    obj = DatabaseUtils(conn_details)
    execution_result = obj.run_sql_query(sql_query)

    state.sql_query_execution_result = execution_result

    return state


def answer(state: AgentState) -> AgentState:
    execution_result = state.sql_query_execution_result

    llm = llm_pick("low")

    prompt = f"""
Answer the user's question based on the SQL execution result.

User question:
{state.user_question}

SQL execution result:
{execution_result}

Provide a concise and useful natural-language answer.
"""

    llm_response = llm.invoke(prompt).content

    state.final_answer = llm_response
    state.messages = [AIMessage(content=llm_response)]

    return state


def refuse(state: AgentState) -> AgentState:
    message = (
        "I couldn't execute the generated SQL because it failed "
        f"the safety validation: {state.validation_error}"
    )

    state.final_answer = message
    state.messages = [AIMessage(content=message)]

    return state


def check_validation(state: AgentState) -> str:
    if state.validation_error:
        return "blocked"

    return "safe"


graph = StateGraph(AgentState)

graph.add_node("generate_sql", generate_sql)
graph.add_node("validate", validate)
graph.add_node("execute", execute)
graph.add_node("answer", answer)
graph.add_node("refuse", refuse)

graph.add_edge(START, "generate_sql")
graph.add_edge("generate_sql", "validate")

graph.add_conditional_edges(
    "validate",
    check_validation,
    {
        "safe": "execute",
        "blocked": "refuse",
    },
)

graph.add_edge("refuse", END)
graph.add_edge("execute", "answer")
graph.add_edge("answer", END)

sql_agent_workflow = graph.compile()