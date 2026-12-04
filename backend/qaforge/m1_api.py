"""Read-only local API for persisted M0 fixture executions. No browser here."""
import hmac
import os
from contextlib import asynccontextmanager
from uuid import UUID

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from . import m1_store as store


@asynccontextmanager
async def lifespan(app: FastAPI):
    token = os.environ.get("QAFORGE_API_TOKEN", "")
    if len(token) < 32 or not token.isascii():
        raise RuntimeError("Configure a local API token of at least 32 ASCII characters")
    app.state.token = token.encode()
    store.migrate()
    yield


app = FastAPI(title="QAForge M1", version="0.1.0", lifespan=lifespan,
              docs_url=None, redoc_url=None, openapi_url=None)


def authorize(request: Request, authorization: str | None = Header(default=None)) -> None:
    supplied = (authorization or "").encode()
    expected = b"Bearer " + request.app.state.token
    if not hmac.compare_digest(supplied, expected):
        raise HTTPException(401, detail="Unauthorized", headers={"WWW-Authenticate": "Bearer"})


@app.exception_handler(psycopg.Error)
async def database_unavailable(request: Request, exc: psycopg.Error):
    return JSONResponse(status_code=503, content={"detail": "Database unavailable"})


@app.get("/healthz")
def health():
    with store.connect() as conn:
        conn.execute("SELECT 1")
    return {"status": "ok"}


def require_run(run_id: UUID) -> dict:
    run = store.get_run(run_id)
    if run is None:
        raise HTTPException(404, detail="Run not found")
    return run


@app.get("/api/v1/runs", dependencies=[Depends(authorize)])
def runs(limit: int = Query(default=50, ge=1, le=100)):
    return {"items": store.list_runs(limit)}


@app.get("/api/v1/runs/{run_id}", dependencies=[Depends(authorize)])
def detail(run_id: UUID):
    return require_run(run_id)


@app.get("/api/v1/runs/{run_id}/graph", dependencies=[Depends(authorize)])
def graph(run_id: UUID):
    worker = require_run(run_id)["report"]["worker"]
    return {"states": worker["states"], "transitions": worker["transitions"]}


@app.get("/api/v1/runs/{run_id}/findings", dependencies=[Depends(authorize)])
def findings(run_id: UUID):
    return {"items": require_run(run_id)["report"]["worker"]["findings"]}
