import logging

from fastapi import APIRouter, HTTPException, Request
from langchain_core.messages import HumanMessage
from pydantic import BaseModel, Field

from slowapi import Limiter
from slowapi.util import get_remote_address

from data_agent.agents.supervisor import data_agent

logger = logging.getLogger(__name__)

limiter = Limiter(key_func=get_remote_address)

class ErrorResponse(BaseModel):
    error_code: str
    request_id: str
    message: str
    
router = APIRouter()


    
class QueryRequest(BaseModel):
    question: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="Natural-language question for the data agent.",
    )


class QueryResponse(BaseModel):
    answer: str
    generated_sql_query: str | None = None
    route: str
    request_id: str
    columns: list[str] | None = None
    rows: list[tuple] | None = None
    row_count: int | None = None
    execution_time_ms: float | None = None
    truncated: bool | None = None
    error_code: str | None = None

@router.get("/api/v1/health")
@limiter.limit("3/minute")
def health_check(request: Request):
    return {"status": "ok"}

@router.post("/api/v1/query", response_model=QueryResponse)
@limiter.limit("5/minute")
async def query(request: Request, query_request: QueryRequest):
    settings = request.app.state.settings

    if settings.api_key and request.headers.get("X-API-Key") != settings.api_key:
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API key.",
        )

    initial_state = {
        "messages": [HumanMessage(content=query_request.question)]
    }
    request_id = request.state.request_id

    try:
        response = await data_agent.ainvoke(
            initial_state,
            config={
                "configurable": {
                    "db_pool": request.app.state.db_pool,
                    "request_id": request_id,
                }
            },
        )
        

        final_message = response["messages"][-1].content

        result = response.get("sql_query_execution_result")

        return QueryResponse(
            answer=final_message,
            route=response["routerResponse"],
            request_id=request.state.request_id,
            generated_sql_query=response["generated_sql_query"],
            columns=result.columns if result else None,
            rows=result.rows if result else None,
            row_count=result.row_count if result else None,
            execution_time_ms=result.execution_time_ms if result else None,
            truncated=result.truncated if result else None,
            error_code=response.get("error_code"),
        )

    except Exception as exc:
        logger.exception("Query failed: id=%s", request_id)

        raise HTTPException(
            status_code=500,
            detail="Failed to process the query.",
        ) from exc