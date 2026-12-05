"""Immutable configurations for the isolated synthetic fixture.

A project remains an upper bound on authorized fixture scope. Environments may
narrow that scope, never widen it. Names do not authorize any external origin.
"""
from __future__ import annotations

from uuid import UUID

from . import m1_store as store
from .budgets import normalize, DEFAULTS
from .project_policy import scope, FORM_SCOPE, SCOPE_VERSION

MAX_ENVIRONMENTS = 20


class EnvironmentConflict(ValueError):
    pass


def present(row: dict) -> dict:
    return {**row, "scope": scope(row["scope_version"])}


def create_default(conn, project: dict) -> None:
    conn.execute(
        """INSERT INTO fixture_environments
           (id,project_id,name,is_default,scope_version,max_actions,max_states,max_requests,seconds,created_at)
           VALUES (%s,%s,'Synthetic fixture',true,%s,%s,%s,%s,%s,%s)""",
        (project["id"], project["id"], project["scope_version"], project["max_actions"],
         project["max_states"], project["max_requests"], project["seconds"], project["created_at"]),
    )


def list_environments(project_id: UUID) -> list[dict]:
    with store.connect() as conn:
        return [present(row) for row in conn.execute(
            """SELECT * FROM fixture_environments WHERE project_id=%s
               ORDER BY is_default DESC,created_at,id""", (project_id,)
        ).fetchall()]


def get(project_id: UUID, environment_id: UUID) -> dict | None:
    with store.connect() as conn:
        row = conn.execute(
            "SELECT * FROM fixture_environments WHERE project_id=%s AND id=%s",
            (project_id, environment_id),
        ).fetchone()
        return present(row) if row else None


def create(project_id: UUID, environment_id: UUID, name: str, budget: dict,
           scope_version: str | None = None) -> dict:
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80 or not name.isprintable():
        raise ValueError("Invalid environment name")
    name = name.strip()
    with store.connect() as conn:
        # Same lock as project creation. Avoid races on global ID and per-project name/limit.
        conn.execute("SELECT pg_advisory_xact_lock(716393)")
        project = conn.execute("SELECT * FROM fixture_projects WHERE id=%s", (project_id,)).fetchone()
        if not project:
            raise ValueError("Project not found")
        selected_scope = scope_version if scope_version is not None else project["scope_version"]
        scope(selected_scope)
        if selected_scope == FORM_SCOPE and project["scope_version"] != FORM_SCOPE:
            raise ValueError("Environment cannot widen project scope")
        if selected_scope not in {SCOPE_VERSION, FORM_SCOPE}:
            raise ValueError("Unsupported fixture scope")
        settings = normalize({**{k: project[k] for k in DEFAULTS}, **budget})
        existing = conn.execute("SELECT * FROM fixture_environments WHERE id=%s", (environment_id,)).fetchone()
        if existing:
            if (existing["is_default"] or existing["project_id"] != project_id
                    or existing["name"] != name or existing["scope_version"] != selected_scope
                    or any(existing[k] != v for k, v in settings.items())):
                raise EnvironmentConflict("Environment key already used with different configuration")
            return present(existing)
        if environment_id == project_id:
            raise EnvironmentConflict("Default environment identity reserved")
        if conn.execute(
            "SELECT 1 FROM fixture_environments WHERE project_id=%s AND lower(name)=lower(%s)",
            (project_id, name),
        ).fetchone():
            raise EnvironmentConflict("Environment name already exists in project")
        if conn.execute(
            "SELECT count(*) AS n FROM fixture_environments WHERE project_id=%s", (project_id,)
        ).fetchone()["n"] >= MAX_ENVIRONMENTS:
            raise EnvironmentConflict("Environment limit reached")
        row = conn.execute(
            """INSERT INTO fixture_environments
               (id,project_id,name,is_default,scope_version,max_actions,max_states,max_requests,seconds)
               VALUES (%s,%s,%s,false,%s,%s,%s,%s,%s) RETURNING *""",
            (environment_id, project_id, name, selected_scope, settings["max_actions"],
             settings["max_states"], settings["max_requests"], settings["seconds"]),
        ).fetchone()
        return present(row)
