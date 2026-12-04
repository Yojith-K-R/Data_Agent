import logging
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from data_agent.api.routes import router
from data_agent.config import get_settings
from data_agent.database.pool import create_database_pool

# Configure logging once so application messages share a readable format.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)



@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.settings = get_settings()
    logger.info("Starting %s", app.state.settings.app_name)
    pool = create_database_pool()
    await pool.open()
    app.state.db_pool = pool
    logger.info("Database connection pool is ready")

    try:
        yield
    finally:
        await pool.close()
        logger.info("Application stopped")


app = FastAPI(
    title="Data Agent API",
    version="0.1.0",
    lifespan=lifespan,
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-API-Key", "X-Request-ID"],
)

@app.middleware("http")
async def request_id_middleware(
    request: Request,
    call_next,
):
    request_id = str(uuid4())
    request.state.request_id = request_id
    logger.info(
        "Request started: id=%s method=%s path=%s",
        request_id,
        request.method,
        request.url.path,
    )

    response = await call_next(request)

    response.headers["X-Request-ID"] = request_id
    logger.info(
        "Request finished: id=%s status=%s",
        request_id,
        response.status_code,
    )
    return response


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    error_code = "unauthorized" if exc.status_code == 401 else "http_error"
    logger.warning(
        "Request rejected: id=%s status=%s",
        request.state.request_id,
        exc.status_code,
    )

    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error_code": error_code,
            "request_id": request.state.request_id,
            "message": exc.detail,
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.error(
        "Unexpected error: id=%s type=%s",
        request.state.request_id,
        type(exc).__name__,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return JSONResponse(
        status_code=500,
        content={
            "error_code": "internal_error",
            "request_id": request.state.request_id,
            "message": "Internal server error.",
        },
    )

app.include_router(router)