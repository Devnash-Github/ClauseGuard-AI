import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from app.api.contracts import router as contracts_router
from app.api.health import router as health_router
from app.api.reviews import router as reviews_router
from app.core.config import APP_NAME, APP_VERSION, get_settings
from app.database.init_db import init_db
from app.database.session import SessionLocal
from app.services.analysis import fail_interrupted_runs

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        init_db()
        with SessionLocal() as db:
            fail_interrupted_runs(db)
    except Exception as exc:
        # Start anyway, so that /health and /health/db can report the problem.
        logger.error(
            "Database setup failed (%s). Start PostgreSQL, then run: python -m app.database.init_db",
            type(exc).__name__,
        )
    yield


app = FastAPI(title=APP_NAME, version=APP_VERSION, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


@app.exception_handler(OperationalError)
def database_unavailable(_: Request, exc: OperationalError) -> JSONResponse:
    logger.error("Database error: %s", type(exc).__name__)
    return JSONResponse(status_code=503, content={"detail": "The database is unavailable."})


app.include_router(health_router)
app.include_router(contracts_router)
app.include_router(reviews_router)
