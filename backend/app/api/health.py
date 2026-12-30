import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import APP_NAME, APP_VERSION, get_settings
from app.database.session import get_db
from app.schemas.health import (
    AppInfo,
    DatabaseHealth,
    DatabaseUnavailable,
    HealthStatus,
    PgvectorStatus,
)

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/", response_model=AppInfo, tags=["info"])
def read_root() -> AppInfo:
    return AppInfo(
        application=APP_NAME,
        version=APP_VERSION,
        environment=get_settings().app_env,
        docs="/docs",
    )


@router.get("/health", response_model=HealthStatus, tags=["health"])
def read_health() -> HealthStatus:
    return HealthStatus(status="healthy", application=APP_NAME)


@router.get(
    "/health/db",
    response_model=DatabaseHealth,
    responses={503: {"model": DatabaseUnavailable}},
    tags=["health"],
)
def read_database_health(db: Session = Depends(get_db)):
    try:
        database = db.execute(text("SELECT current_database()")).scalar_one()
        vector_version = db.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
        ).scalar_one_or_none()
    except SQLAlchemyError as exc:
        # Log only the error type: driver messages include connection details.
        logger.error("Database health check failed: %s", type(exc).__name__)
        return JSONResponse(status_code=503, content=DatabaseUnavailable().model_dump())

    return DatabaseHealth(
        status="healthy" if vector_version else "degraded",
        connection="connected",
        database=database,
        pgvector=PgvectorStatus(available=vector_version is not None, version=vector_version),
    )
