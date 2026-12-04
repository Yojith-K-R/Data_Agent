import logging

from langchain_core.messages import HumanMessage
from langgraph.graph import END, START, StateGraph
from langchain_core.runnables import RunnableConfig

from data_agent.agents.sql_analyst import sql_agent_workflow
from data_agent.models.schema import AgentState, DataAgentState

logger = logging.getLogger(__name__)


async def sql_node(state: DataAgentState, config: RunnableConfig):
    # Safely extract request_id from config dict, default to "unknown" if missing
    request_id = config.get("configurable", {}).get("request_id", "unknown")

    logger.info("Starting SQL agent: id=%s", request_id)

    initial_state = AgentState(
        user_question=state.messages[-1].content
    )

    # Forward the ID so logs from the SQL workflow can be tied to this request.
    result = await sql_agent_workflow.ainvoke(
        initial_state,
        config={
            "configurable": {
                "db_pool": config["configurable"]["db_pool"],
                "request_id": request_id,
            }
        },
    )

    final_message = result["messages"][-1]

    return {
        "messages": [final_message],
        "generated_sql_query": result.get("generated_sql_query"),
        "sql_query_execution_result": result.get("sql_query_execution_result"),
        "error_code": (
            "sql_validation_error"
            if result.get("validation_error")
            else "sql_execution_error"
            if result.get("execution_error")
            else None
        ),
        "routerResponse": "sql",
        "request_id": request_id,
    }

graph = StateGraph(DataAgentState)

graph.add_node("sql_node", sql_node)

graph.add_edge(START, "sql_node")
graph.add_edge("sql_node", END)

data_agent = graph.compile()


if __name__ == "__main__":
    initial_state = {
        "messages": [
            HumanMessage(
                content="Show me the top 10 customers based on total payments"
            )
        ]
    }

    response = data_agent.invoke(initial_state)

    logger.info("Agent run completed: route=%s", response.get("routerResponse"))