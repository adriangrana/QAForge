"""Local API for fixture queue and persisted results. No browser here."""
import hmac
import os
from contextlib import asynccontextmanager
from uuid import UUID
from pathlib import Path
from typing import Literal

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse, FileResponse, Response
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from . import m1_store as store
from . import m1_jobs as jobs
from . import m1_evidence as evidence
from . import m1_activity as activity
from . import m1_projects as projects
from . import m1_environments as environments
from . import m2_targets as targets
from . import m2_lab_runs as lab_runs
from . import m2_target_reports as target_reports
from . import m2_target_json_reports as json_reports
from .project_policy import SCOPE_VERSION
from .regression_export import export_regression
from .m2_insights import build_insights
from . import m2_test_library as library
from . import m2_test_suites as suites
from . import m2_regressions as regressions
from .openapi_preview import MAX_CONTRACT_BYTES, preview_contract
from .api_status_contract import EvidenceConflict
from . import m2_api_contracts
from .api_json_contract import MAX_BYTES as MAX_SYNTHETIC_CONTRACT_BYTES
from .target_scope import ProposedReadScope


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


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    # Validation inputs and arbitrary field names may contain credentials.
    return JSONResponse(status_code=422, content={"detail": "Invalid request parameters"})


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
def runs(limit: int = Query(default=50, ge=1, le=100), project_id: UUID | None = None,
         environment_id: UUID | None = None):
    require_environment_filter(project_id, environment_id)
    return {"items": store.list_runs(limit, project_id, environment_id)}


@app.get("/api/v1/runs/{run_id}", dependencies=[Depends(authorize)])
def detail(run_id: UUID):
    return require_run(run_id)


@app.get("/api/v1/runs/{run_id}/graph", dependencies=[Depends(authorize)])
def graph(run_id: UUID):
    worker = require_run(run_id)["report"]["worker"]
    return {"states": worker["states"], "transitions": worker["transitions"],
            "frontier": worker.get("frontier")}


@app.get("/api/v1/runs/{run_id}/findings", dependencies=[Depends(authorize)])
def findings(run_id: UUID):
    return {"items": require_run(run_id)["report"]["worker"]["findings"]}


class BudgetSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_actions: int = Field(default=60, strict=True, ge=1, le=60)
    max_states: int = Field(default=10, strict=True, ge=1, le=10)
    max_requests: int = Field(default=100, strict=True, ge=1, le=100)
    seconds: int = Field(default=45, strict=True, ge=1, le=45)


class StartJob(BudgetSettings):
    mode: Literal["clean", "defective"]
    project_id: UUID | None = None
    environment_id: UUID | None = None


class CreateProject(BudgetSettings):
    name: str = Field(strict=True, min_length=1, max_length=80)
    scope_version: Literal["http-demo-v1", "http-demo-form-v1"] = SCOPE_VERSION


class CreateEnvironment(BudgetSettings):
    name: str = Field(strict=True, min_length=1, max_length=80)
    scope_version: Literal["http-demo-v1", "http-demo-form-v1"] | None = None


def require_project(project_id):
    if project_id is not None and projects.get(project_id) is None:
        raise HTTPException(404, detail="Project not found")


def require_environment_filter(project_id: UUID | None, environment_id: UUID | None) -> None:
    require_project(project_id)
    if environment_id is not None:
        if project_id is None:
            raise HTTPException(422, detail="Project required with environment")
        if environments.get(project_id, environment_id) is None:
            raise HTTPException(404, detail="Environment not found")



def library_operation(operation, *args):
    try:
        return operation(*args)
    except library.Missing as exc:
        raise HTTPException(404, detail=str(exc)) from exc
    except (library.Conflict, jobs.Conflict) as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except ValueError:
        raise HTTPException(422, detail="Invalid or incompatible saved test source") from None


class LibraryReplay(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["clean", "defective"]


@app.get("/api/v1/projects/{project_id}/environments/{environment_id}/test-library", dependencies=[Depends(authorize)])
def test_library(project_id: UUID, environment_id: UUID):
    require_environment_filter(project_id, environment_id)
    return library_operation(library.list_library, project_id, environment_id)


@app.put("/api/v1/projects/{project_id}/environments/{environment_id}/test-library/sources/{source_run_id}/{source_ref}",
         dependencies=[Depends(authorize)])
def save_library_test(project_id: UUID, environment_id: UUID, source_run_id: UUID, source_ref: str):
    require_environment_filter(project_id, environment_id)
    return library_operation(library.save, project_id, environment_id, source_run_id, source_ref)


@app.get("/api/v1/projects/{project_id}/environments/{environment_id}/test-library/{test_id}/regression", dependencies=[Depends(authorize)])
def export_library_test(project_id: UUID, environment_id: UUID, test_id: UUID):
    require_environment_filter(project_id, environment_id)
    source = library_operation(library.export, project_id, environment_id, test_id)
    return Response(source, media_type="text/plain", headers={
        "Content-Disposition": f'attachment; filename="qaforge-test-{test_id}.spec.ts"',
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'",
    })


@app.post("/api/v1/projects/{project_id}/environments/{environment_id}/test-library/{test_id}/replay",
          status_code=202, dependencies=[Depends(authorize)])
def replay_library_test(project_id: UUID, environment_id: UUID, test_id: UUID, body: LibraryReplay,
                        idempotency_key: UUID = Header(alias="Idempotency-Key")):
    require_environment_filter(project_id, environment_id)
    return library_operation(library.replay, project_id, environment_id, test_id, idempotency_key, body.mode)


class CreateSuite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(strict=True, min_length=1, max_length=80)
    test_ids: list[UUID] = Field(min_length=1, max_length=10)


@app.get("/api/v1/projects/{project_id}/environments/{environment_id}/test-suites", dependencies=[Depends(authorize)])
def test_suites(project_id: UUID, environment_id: UUID):
    require_environment_filter(project_id, environment_id)
    return library_operation(suites.workspace, project_id, environment_id)


@app.post("/api/v1/projects/{project_id}/environments/{environment_id}/test-suites", status_code=201, dependencies=[Depends(authorize)])
def create_suite(project_id: UUID, environment_id: UUID, body: CreateSuite, idempotency_key: UUID = Header(alias="Idempotency-Key")):
    require_environment_filter(project_id, environment_id)
    return library_operation(suites.create, project_id, environment_id, idempotency_key, body.name, body.test_ids)


class SuiteLaunch(LibraryReplay):
    build_ref: str | None = Field(default=None, strict=True, max_length=80)


@app.post("/api/v1/projects/{project_id}/environments/{environment_id}/test-suites/{suite_id}/runs",
          status_code=202, dependencies=[Depends(authorize)])
def run_suite(project_id: UUID, environment_id: UUID, suite_id: UUID, body: SuiteLaunch,
              idempotency_key: UUID = Header(alias="Idempotency-Key")):
    require_environment_filter(project_id, environment_id)
    return library_operation(suites.launch, project_id, environment_id, suite_id, idempotency_key, body.mode, body.build_ref)


@app.get("/api/v1/projects/{project_id}/environments/{environment_id}/regressions/{suite_id}", dependencies=[Depends(authorize)])
def regression_workspace(project_id: UUID, environment_id: UUID, suite_id: UUID):
    require_environment_filter(project_id, environment_id)
    return library_operation(regressions.workspace, project_id, environment_id, suite_id)


@app.put("/api/v1/projects/{project_id}/environments/{environment_id}/regressions/{suite_id}/baseline/{run_id}", dependencies=[Depends(authorize)])
def regression_baseline(project_id: UUID, environment_id: UUID, suite_id: UUID, run_id: UUID):
    require_environment_filter(project_id, environment_id)
    return library_operation(regressions.save_baseline, project_id, environment_id, suite_id, run_id)


@app.get("/api/v1/projects/{project_id}/environments/{environment_id}/regressions/{suite_id}/compare/{candidate_id}", dependencies=[Depends(authorize)])
def regression_compare(project_id: UUID, environment_id: UUID, suite_id: UUID, candidate_id: UUID):
    require_environment_filter(project_id, environment_id)
    return library_operation(regressions.compare, project_id, environment_id, suite_id, candidate_id)


@app.get("/api/v1/projects/{project_id}/environments/{environment_id}/tls-json-reports",
         dependencies=[Depends(authorize)])
def tls_json_reports(project_id: UUID, environment_id: UUID, limit: int = Query(default=50, ge=1, le=50)):
    require_environment_filter(project_id, environment_id)
    try:
        return {"project_id":project_id,"environment_id":environment_id,
                "items":json_reports.list_reports(project_id,environment_id,limit)}
    except (ValueError,TypeError):
        raise HTTPException(409, detail="Invalid stored JSON evidence") from None


@app.get("/api/v1/projects/{project_id}/environments/{environment_id}/tls-json-reports/{session_id}",
         dependencies=[Depends(authorize)])
def tls_json_report(project_id: UUID, environment_id: UUID, session_id: UUID):
    require_environment_filter(project_id, environment_id)
    try:
        row=json_reports.get_report(project_id,environment_id,session_id)
    except (ValueError,TypeError):
        raise HTTPException(409, detail="Invalid stored JSON evidence") from None
    if row is None:
        raise HTTPException(404, detail="JSON report not found")
    return row


@app.get("/api/v1/projects/{project_id}/environments/{environment_id}/static-reports",
         dependencies=[Depends(authorize)])
def static_reports(project_id: UUID, environment_id: UUID, limit: int = Query(default=50, ge=1, le=100)):
    require_environment_filter(project_id, environment_id)
    return {"items": target_reports.list_reports(project_id, environment_id, limit)}


@app.get("/api/v1/projects/{project_id}/environments/{environment_id}/static-reports/compare",
         dependencies=[Depends(authorize)])
def static_report_comparison(project_id: UUID, environment_id: UUID, baseline_id: UUID, candidate_id: UUID):
    require_environment_filter(project_id, environment_id)
    try:
        result = target_reports.compare_saved_reports(project_id, environment_id, baseline_id, candidate_id)
    except ValueError:
        raise HTTPException(409, detail="Static reports are not comparable") from None
    if result is None:
        raise HTTPException(404, detail="Static report not found")
    return result


@app.post("/api/v1/projects/{project_id}/environments/{environment_id}/static-reports/{session_id}/status-contract",
          dependencies=[Depends(authorize)])
async def observed_status_contract(project_id: UUID, environment_id: UUID, session_id: UUID, request: Request):
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(415, detail="OpenAPI JSON required")
    await run_in_threadpool(require_environment_filter, project_id, environment_id)
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_CONTRACT_BYTES:
            raise HTTPException(413, detail="Contract exceeds size limit")
        raw.extend(chunk)
    try:
        result = await run_in_threadpool(target_reports.check_saved_status_contract,
                                         project_id, environment_id, session_id, bytes(raw))
    except EvidenceConflict:
        raise HTTPException(409, detail="Ineligible controlled observation evidence") from None
    except ValueError:
        raise HTTPException(422, detail="Unsupported bounded OpenAPI JSON contract") from None
    if result is None:
        raise HTTPException(404, detail="Static report not found")
    return result


@app.get("/api/v1/projects/{project_id}/environments/{environment_id}/static-reports/{session_id}",
         dependencies=[Depends(authorize)])
def static_report(project_id: UUID, environment_id: UUID, session_id: UUID):
    require_environment_filter(project_id, environment_id)
    row = target_reports.get_report(project_id, environment_id, session_id)
    if row is None:
        raise HTTPException(404, detail="Static report not found")
    return row


@app.get("/api/v1/projects", dependencies=[Depends(authorize)])
def list_projects():
    return {"items": projects.list_projects()}


@app.get("/api/v1/projects/{project_id}", dependencies=[Depends(authorize)])
def project_detail(project_id: UUID):
    row = projects.get(project_id)
    if row is None:
        raise HTTPException(404, detail="Project not found")
    return row


@app.post("/api/v1/projects", status_code=201, dependencies=[Depends(authorize)])
def create_project(body: CreateProject, idempotency_key: UUID = Header(alias="Idempotency-Key")):
    try:
        return projects.create(idempotency_key, body.name, body.model_dump(exclude={"name","scope_version"}), body.scope_version)
    except projects.ProjectConflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@app.get("/api/v1/projects/{project_id}/insights", dependencies=[Depends(authorize)])
def project_insights(project_id: UUID, environment_id: UUID | None = None):
    require_environment_filter(project_id, environment_id)
    return build_insights(str(project_id), str(environment_id) if environment_id is not None else None,
                          store.insight_reports(project_id, environment_id))


@app.get("/api/v1/projects/{project_id}/environments", dependencies=[Depends(authorize)])
def list_environments(project_id: UUID):
    require_project(project_id)
    return {"items": environments.list_environments(project_id)}


@app.get("/api/v1/projects/{project_id}/environments/{environment_id}", dependencies=[Depends(authorize)])
def environment_detail(project_id: UUID, environment_id: UUID):
    row = environments.get(project_id, environment_id)
    if row is None:
        raise HTTPException(404, detail="Environment not found")
    return row


@app.post("/api/v1/projects/{project_id}/environments", status_code=201, dependencies=[Depends(authorize)])
def create_environment(project_id: UUID, body: CreateEnvironment, idempotency_key: UUID = Header(alias="Idempotency-Key")):
    require_project(project_id)
    try:
        return environments.create(project_id, idempotency_key, body.name,
                                   body.model_dump(exclude={"name","scope_version"}, exclude_unset=True),
                                   body.scope_version)
    except environments.EnvironmentConflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc


class CreateTarget(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    origin: str = Field(min_length=9, max_length=261)
    paths: list[str] = Field(min_length=1, max_length=100)
    max_requests: int = Field(ge=1, le=100)
    validity_hours: int = Field(ge=1, le=168)


class ChangeTarget(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    policy_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirm: bool


def target_operation(operation, *args, **kwargs):
    try:
        return operation(*args, **kwargs)
    except targets.TargetMissing as exc:
        raise HTTPException(404, detail=str(exc)) from exc
    except targets.TargetConflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, detail="Invalid target configuration") from exc


class LaunchLab(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    profile: Literal["clean", "defective"]
    confirm: bool


@app.get("/api/v1/projects/{project_id}/environments/{environment_id}/lab-runs",
         dependencies=[Depends(authorize)])
def list_lab_runs(project_id: UUID, environment_id: UUID):
    return {"items": target_operation(lab_runs.list_runs, project_id, environment_id),
            "external_execution": False}


@app.post("/api/v1/projects/{project_id}/environments/{environment_id}/lab-runs",
          status_code=202, dependencies=[Depends(authorize)])
def launch_lab(project_id: UUID, environment_id: UUID, body: LaunchLab,
               idempotency_key: UUID = Header(alias="Idempotency-Key")):
    if body.confirm is not True:
        raise HTTPException(422, detail="Explicit lab confirmation required")
    return target_operation(lab_runs.enqueue, project_id, environment_id, idempotency_key, body.profile)


@app.get("/api/v1/projects/{project_id}/environments/{environment_id}/lab-runs/{target_id}",
         dependencies=[Depends(authorize)])
def lab_run(project_id: UUID, environment_id: UUID, target_id: UUID):
    return target_operation(lab_runs.get, project_id, environment_id, target_id)


@app.post("/api/v1/projects/{project_id}/environments/{environment_id}/lab-runs/{target_id}/cancel",
          dependencies=[Depends(authorize)])
def cancel_lab_run(project_id: UUID, environment_id: UUID, target_id: UUID):
    return target_operation(lab_runs.revoke, project_id, environment_id, target_id)


@app.get("/api/v1/projects/{project_id}/environments/{environment_id}/targets",
         dependencies=[Depends(authorize)])
def list_targets(project_id: UUID, environment_id: UUID):
    return {"items": target_operation(targets.list_targets, project_id, environment_id),
            "execution_enabled": False}


@app.post("/api/v1/projects/{project_id}/environments/{environment_id}/targets",
          status_code=201, dependencies=[Depends(authorize)])
def create_target(project_id: UUID, environment_id: UUID, body: CreateTarget,
                  idempotency_key: UUID = Header(alias="Idempotency-Key")):
    return target_operation(targets.create, project_id, environment_id, idempotency_key,
                            body.origin, body.paths, body.max_requests, body.validity_hours)


@app.post("/api/v1/projects/{project_id}/environments/{environment_id}/targets/{target_id}/openapi-preview",
          dependencies=[Depends(authorize)])
async def target_openapi_preview(project_id: UUID, environment_id: UUID, target_id: UUID, request: Request):
    # Stream with a hard size bound; no automatic body parser, no raw error echo.
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(415, detail="OpenAPI JSON required")
    items = await run_in_threadpool(target_operation, targets.list_targets, project_id, environment_id)
    target = next((item for item in items if item["id"] == target_id), None)
    if target is None:
        raise HTTPException(404, detail="Target not found")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_CONTRACT_BYTES:
            raise HTTPException(413, detail="Contract exceeds size limit")
        raw.extend(chunk)
    try:
        result = await run_in_threadpool(preview_contract, bytes(raw),
                                         ProposedReadScope(target["origin"], tuple(target["paths"])))
    except ValueError:
        raise HTTPException(422, detail="Unsupported bounded OpenAPI JSON contract") from None
    return {**result, "target_id": target_id, "project_id": project_id, "environment_id": environment_id,
            "policy_sha256": target["policy_sha256"]}


@app.post("/api/v1/projects/{project_id}/environments/{environment_id}/targets/{target_id}/approve",
          dependencies=[Depends(authorize)])
def approve_target(project_id: UUID, environment_id: UUID, target_id: UUID, body: ChangeTarget):
    if body.confirm is not True:
        raise HTTPException(422, detail="Explicit confirmation required")
    return target_operation(targets.change, project_id, environment_id, target_id,
                            body.policy_sha256, approve=True)


@app.post("/api/v1/projects/{project_id}/environments/{environment_id}/targets/{target_id}/revoke",
          dependencies=[Depends(authorize)])
def revoke_target(project_id: UUID, environment_id: UUID, target_id: UUID, body: ChangeTarget):
    if body.confirm is not True:
        raise HTTPException(422, detail="Explicit confirmation required")
    return target_operation(targets.change, project_id, environment_id, target_id,
                            body.policy_sha256, approve=False)


@app.post("/api/v1/projects/{project_id}/environments/{environment_id}/api-json-contracts",
          dependencies=[Depends(authorize)])
async def save_api_json_contract(project_id: UUID, environment_id: UUID, request: Request,
                                 name: str = Query(min_length=1, max_length=80)):
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(415, detail="OpenAPI JSON required")
    await run_in_threadpool(require_environment_filter, project_id, environment_id)
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_SYNTHETIC_CONTRACT_BYTES:
            raise HTTPException(413, detail="Contract exceeds size limit")
        raw.extend(chunk)
    try:
        return await run_in_threadpool(m2_api_contracts.save, project_id, environment_id, name, bytes(raw))
    except m2_api_contracts.Missing as exc:
        raise HTTPException(404, detail=str(exc)) from None
    except m2_api_contracts.Conflict as exc:
        raise HTTPException(409, detail=str(exc)) from None
    except ValueError:
        raise HTTPException(422, detail="Unsupported synthetic JSON contract") from None


@app.get("/api/v1/projects/{project_id}/environments/{environment_id}/api-json-contracts",
         dependencies=[Depends(authorize)])
def api_json_contracts(project_id: UUID, environment_id: UUID):
    require_environment_filter(project_id, environment_id)
    return {"project_id": project_id, "environment_id": environment_id,
            "items": m2_api_contracts.list_contracts(project_id, environment_id)}


class ApiJsonLaunch(LibraryReplay):
    contract_id: UUID | None = None


@app.post("/api/v1/projects/{project_id}/environments/{environment_id}/api-json-jobs",
          status_code=202, dependencies=[Depends(authorize)])
def start_api_json_job(project_id: UUID, environment_id: UUID, body: ApiJsonLaunch,
                       idempotency_key: UUID = Header(alias="Idempotency-Key")):
    require_environment_filter(project_id, environment_id)
    try:
        return jobs.enqueue_api(idempotency_key, body.mode, project_id, environment_id, body.contract_id)
    except m2_api_contracts.Missing as exc:
        raise HTTPException(404, detail=str(exc)) from None
    except (jobs.Conflict, m2_api_contracts.Conflict) as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except ValueError:
        raise HTTPException(422, detail="Invalid fixed API job") from None


@app.get("/api/v1/projects/{project_id}/environments/{environment_id}/api-json-jobs",
         dependencies=[Depends(authorize)])
def api_json_jobs(project_id: UUID, environment_id: UUID):
    require_environment_filter(project_id, environment_id)
    return {"project_id": project_id, "environment_id": environment_id,
            "items": jobs.list_api_jobs(project_id, environment_id)}


@app.post("/api/v1/jobs", status_code=202, dependencies=[Depends(authorize)])
def start_job(body: StartJob, idempotency_key: UUID = Header(alias="Idempotency-Key")):
    try:
        return jobs.enqueue(idempotency_key, body.mode, project_id=body.project_id,
                            environment_id=body.environment_id,
                            budget=body.model_dump(exclude={'mode','project_id','environment_id'}, exclude_unset=True))
    except jobs.Conflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(404, detail="Project not found") from exc


@app.get("/api/v1/jobs", dependencies=[Depends(authorize)])
def list_jobs(limit: int = Query(default=50, ge=1, le=100), project_id: UUID | None = None,
              environment_id: UUID | None = None):
    require_environment_filter(project_id, environment_id)
    return {"items": jobs.list_jobs(limit, project_id, environment_id)}


@app.get("/api/v1/jobs/{job_id}", dependencies=[Depends(authorize)])
def job_detail(job_id: UUID):
    row = jobs.get(job_id)
    if row is None:
        raise HTTPException(404, detail="Job not found")
    return row


@app.post("/api/v1/jobs/{job_id}/cancel", dependencies=[Depends(authorize)])
def cancel_job(job_id: UUID):
    row = jobs.cancel(job_id)
    if row is None:
        raise HTTPException(404, detail="Job not found")
    return row


@app.get("/api/v1/jobs/{job_id}/events", dependencies=[Depends(authorize)])
def job_events(job_id: UUID, after: int = Query(default=0, ge=0)):
    rows = jobs.events(job_id, after)
    if rows is None:
        raise HTTPException(404, detail="Job not found")
    return {"items": rows}


# Same-origin dashboard, no tokens or credentials embedded in static assets.
DASHBOARD = Path("/app/frontend/dist")
if DASHBOARD.is_dir():
    app.mount("/assets", StaticFiles(directory=DASHBOARD / "assets"), name="dashboard-assets")

    @app.get("/", include_in_schema=False)
    def dashboard():
        return FileResponse(DASHBOARD / "index.html", headers={
            "Cache-Control": "no-store",
            "Content-Security-Policy": "default-src 'self'; img-src 'self' blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
        })


@app.get("/api/v1/runs/{run_id}/evidence/{digest}", dependencies=[Depends(authorize)])
def screenshot(run_id: UUID, digest: str):
    png = evidence.get_png(run_id, digest)
    if png is None:
        raise HTTPException(404, detail="Evidence not available")
    return Response(png, media_type="image/png", headers={
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'",
    })


@app.get("/api/v1/runs/{run_id}/findings/{state_id}/regression", dependencies=[Depends(authorize)])
def regression(run_id: UUID, state_id: str):
    worker = require_run(run_id)["report"]["worker"]
    try:
        source = export_regression(worker, state_id)
    except ValueError as exc:
        raise HTTPException(404, detail="Exportable finding not found") from exc
    return Response(source, media_type="text/plain", headers={
        "Content-Disposition": f'attachment; filename="qaforge-{state_id}.spec.ts"',
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'",
    })


@app.post("/api/v1/runs/{run_id}/findings/{state_id}/replay", status_code=202,
          dependencies=[Depends(authorize)])
def start_replay(run_id: UUID, state_id: str, body: StartJob,
                 idempotency_key: UUID = Header(alias="Idempotency-Key")):
    if state_id.startswith("form:"):
        raise HTTPException(404, detail="Replayable navigation finding not found")
    try:
        return jobs.enqueue(idempotency_key, body.mode, source_run_id=run_id,
                            source_state_id=state_id, project_id=body.project_id, environment_id=body.environment_id,
                            budget=body.model_dump(exclude={'mode','project_id','environment_id'}, exclude_unset=True))
    except jobs.Conflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(404, detail="Replayable finding not found") from exc


@app.get("/api/v1/jobs/{job_id}/activity", dependencies=[Depends(authorize)])
def job_activity(job_id: UUID, after: int = Query(default=0, ge=0)):
    rows = activity.list_activity(job_id, after)
    if rows is None:
        raise HTTPException(404, detail="Job not found")
    return {"items": rows}


@app.get("/api/v1/runs/{run_id}/forms", dependencies=[Depends(authorize)])
def form_results(run_id: UUID):
    return {"suite": require_run(run_id)["report"]["worker"].get("form_suite")}


@app.get("/api/v1/runs/{run_id}/forms/{case_id}/regression", dependencies=[Depends(authorize)])
def form_regression(run_id: UUID, case_id: str):
    from .form_export import export_form_regression

    worker = require_run(run_id)["report"]["worker"]
    try:
        source = export_form_regression(worker, case_id)
    except ValueError as exc:
        raise HTTPException(404, detail="Exportable form finding not found") from exc
    return Response(source, media_type="text/plain", headers={
        "Content-Disposition": f'attachment; filename="qaforge-form-{case_id}.spec.ts"',
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'",
    })


@app.post("/api/v1/runs/{run_id}/forms/{case_id}/replay", status_code=202,
          dependencies=[Depends(authorize)])
def start_form_replay(run_id: UUID, case_id: str, body: StartJob,
                      idempotency_key: UUID = Header(alias="Idempotency-Key")):
    try:
        return jobs.enqueue(idempotency_key, body.mode, source_run_id=run_id,
                            source_state_id="form:" + case_id, project_id=body.project_id, environment_id=body.environment_id,
                            budget=body.model_dump(exclude={"mode","project_id","environment_id"}, exclude_unset=True))
    except jobs.Conflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(404, detail="Replayable form finding not found") from exc
