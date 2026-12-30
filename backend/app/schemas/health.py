from typing import Literal

from pydantic import BaseModel


class AppInfo(BaseModel):
    application: str
    version: str
    environment: str
    docs: str


class HealthStatus(BaseModel):
    status: Literal["healthy"]
    application: str


class PgvectorStatus(BaseModel):
    available: bool
    version: str | None


class DatabaseHealth(BaseModel):
    # "degraded": the database answers but the pgvector extension is not enabled.
    status: Literal["healthy", "degraded"]
    connection: Literal["connected"]
    database: str
    pgvector: PgvectorStatus


class DatabaseUnavailable(BaseModel):
    status: Literal["unhealthy"] = "unhealthy"
    connection: Literal["disconnected"] = "disconnected"
    detail: str = "Database is unreachable."
