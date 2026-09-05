from typing import Literal

from langchain_core.messages import AIMessage
from langgraph.graph import END, START, StateGraph

from data_agent.config import get_settings
from data_agent.database.database import DatabaseUtils
from data_agent.llm.llm_pick import llm_pick
from data_agent.models.schema import AgentState


def generate_sql(state: AgentState) -> AgentState:
    """
    Generate SQL directly from the user's original question and database schema.
    """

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

    prompt = f"""
You are an SQL analyst agent.

Your task is to convert the user's natural-language question
into a PostgreSQL SQL query.

Use the provided database schema to determine the correct
tables and columns.

Unless the user explicitly asks for a specific number of rows,
limit the output to 10 rows.

Return ONLY the SQL query.
Do not provide explanations.
Do not use Markdown code fences.

User question:
{state.user_question}

Database schema:
{schema_info}
"""

    llm = llm_pick("medium")

    response = llm.invoke(prompt)

    state.generated_sql_query = response.content.strip()

    return state


def validate(state: AgentState) -> AgentState:
    """
    Placeholder for deterministic SQL validation.

    The actual sqlglot AST validation will be implemented in Phase 2.
    """

    return state


def execute(state: AgentState) -> AgentState:
    """
    Execute the generated SQL query.
    """

    sql_query = state.generated_sql_query

    settings = get_settings()

    conn_details = {
        "host": settings.host,
        "port": settings.port,
        "user": settings.user,
        "password": settings.password,
        "database": settings.database,
    }

    db_obj = DatabaseUtils(conn_details)

    execution_result = db_obj.run_sql_query(sql_query)

    state.sql_query_execution_result = execution_result

    return state


def answer(state: AgentState) -> AgentState:
    """
    Generate the final natural-language answer from the query result.
    """

    execution_result = state.sql_query_execution_result

    llm = llm_pick("low")

    prompt = f"""
You are an SQL analyst agent.

Answer the user's question based on the database execution result.

Keep the answer concise, clear, and user-friendly.
Do not include SQL code or technical implementation details.

User question:
{state.user_question}

Execution result:
{execution_result}
"""

    response = llm.invoke(prompt)

    state.final_answer = response.content

    state.messages = [
        AIMessage(content=response.content)
    ]

    return state


graph = StateGraph(AgentState)

graph.add_node("generate_sql", generate_sql)
graph.add_node("validate", validate)
graph.add_node("execute", execute)
graph.add_node("answer", answer)

graph.add_edge(START, "generate_sql")
graph.add_edge("generate_sql", "validate")
graph.add_edge("validate", "execute")
graph.add_edge("execute", "answer")
graph.add_edge("answer", END)

sql_agent_workflow = graph.compile()


if __name__ == "__main__":
    initial_state = AgentState(
        user_question="Show me the top 10 customers based on total payments"
    )

    result = sql_agent_workflow.invoke(initial_state)

    print("Generated SQL:")
    print(result["generated_sql_query"])

    print("\nExecution Result:")
    print(result["sql_query_execution_result"])

    print("\nFinal Answer:")
    print(result["final_answer"])