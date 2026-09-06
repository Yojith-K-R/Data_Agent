from pydantic import BaseModel, Field
from typing import Annotated, Literal
from operator import add
from langgraph.graph.message import add_messages
from langchain_core.messages import BaseMessage

class AgentState(BaseModel):
    """
    State used by the SQL agent workflow.
    """
    validation_error: str | None = Field(
    default=None,
    description="Reason why generated SQL failed validation.",
    )
    messages: Annotated[list[BaseMessage], add_messages] = Field(
        default_factory=list
    )

    user_question: str = Field(
        ...,
        description="The original user question."
    )

    generated_sql_query: str | None = Field(
        default=None,
        description="SQL query generated from the user's question."
    )

    sql_query_execution_result: str | None = Field(
        default=None,
        description="Result returned by the database."
    )

    final_answer: str | None = Field(
        default=None,
        description="Natural-language answer generated from the query result."
    )


class ETLAgentSchema(BaseModel):
    """Represent the schema for the ETL Agent"""
    messages:Annotated[list[BaseMessage], add_messages]=Field(...,description="the message list to be processed by the etl agent")


class RouterSchema(BaseModel):
    answer:Literal['sql','etl']=Field(...,description="This the router that will decide wheather to go to sql agent or etl analyst agent based on the user question")
    comments:str=Field(...,description="Additional comments upon the decision")

class DataAgentState(BaseModel):
    messages:Annotated[list[BaseMessage], add_messages]=Field(...,description="the message list to be processed by the data_agent")
    routerResponse:Literal['etl','sql']|None=Field(default=None,description="The router response for understading where actually the flow needs to route")
    generated_sql_query:str|None=Field(default=None, description="The generated query in case of sql node")