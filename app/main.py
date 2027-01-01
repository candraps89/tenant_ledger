from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from .database import initialize
from .handlers import clients, imports, reports, system, transactions


@asynccontextmanager
async def lifespan(app):
    # Create any missing tables, indexes and triggers before FastAPI serves requests.
    initialize()
    yield


# Keep health checks independent of the versioned business endpoints.
app = FastAPI(title="Tenant Ledger", lifespan=lifespan)
api = APIRouter(prefix="/api/v1")

app.include_router(system.health_router)
api.include_router(system.router)
api.include_router(clients.router)
api.include_router(transactions.router)
api.include_router(imports.router)
api.include_router(reports.router)
app.include_router(api)
