from unittest.mock import patch

from data_agent.agents.sql_analyst import check_validation, validate, refuse
from data_agent.models.schema import AgentState


def test_unsafe_sql_is_rejected_by_validation():
    state = AgentState(
        user_question="Delete all customers",
        generated_sql_query="DELETE FROM customers",
    )

    state = validate(state)

    assert state.validation_error is not None
    assert check_validation(state) == "blocked"


def test_safe_sql_passes_validation():
    state = AgentState(
        user_question="Show all customers",
        generated_sql_query="SELECT * FROM customers",
    )

    state = validate(state)

    assert state.validation_error is None
    assert check_validation(state) == "safe"


def test_refuse_generates_safe_response():
    state = AgentState(
        user_question="Delete all customers",
        generated_sql_query="DELETE FROM customers",
    )

    state = validate(state)
    state = refuse(state)

    assert state.final_answer is not None
    assert "couldn't execute" in state.final_answer.lower()

from types import SimpleNamespace
from unittest.mock import patch

from data_agent.agents.sql_analyst import sql_agent_workflow


class FakeLLM:
    def invoke(self, _prompt):
        return SimpleNamespace(content="DELETE FROM customers")


def test_graph_blocks_malicious_sql_before_execution():
    with (
        patch(
            "data_agent.agents.sql_analyst.llm_pick",
            return_value=FakeLLM(),
        ),
        patch(
            "data_agent.agents.sql_analyst.execute"
        ) as mock_execute,
    ):
        result = sql_agent_workflow.invoke(
            {
                "user_question": "Delete all customers",
            }
        )

    assert result["validation_error"] is not None
    assert result["final_answer"] is not None
    mock_execute.assert_not_called()