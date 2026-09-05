from langchain_core.messages import HumanMessage
from langgraph.graph import END, START, StateGraph
from data_agent.agents.sql_analyst import sql_agent_workflow

from data_agent.models.schema import DataAgentState, AgentState


def sql_node(state: DataAgentState):
    initial_state = AgentState(
        user_question=state.messages[-1].content
    )

    result = sql_agent_workflow.invoke(initial_state)

    final_message = result["messages"][-1]

    return {
        "messages": [final_message],
        "generated_sql_query": result.get("generated_sql_query"),
        "routerResponse": "sql",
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

    print(response)
    print(response["messages"][-1].content)