"""Single-operator fixture projects; organizational grouping, not tenant isolation."""
from . import m1_store as store
from .budgets import normalize
from .project_policy import scope


class ProjectConflict(ValueError):
    pass


def present(row):
    return {**row, "scope": scope()}


def create(project_id, name, budget):
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80 or not name.isprintable():
        raise ValueError("Invalid project name")
    name = name.strip()
    budget = normalize(budget)
    with store.connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(716393)")
        row = conn.execute("SELECT * FROM fixture_projects WHERE id=%s", (project_id,)).fetchone()
        if row:
            if row["name"] != name or any(row[k] != v for k,v in budget.items()):
                raise ProjectConflict("Project key already used with different configuration")
            return present(row)
        if conn.execute("SELECT 1 FROM fixture_projects WHERE lower(name)=lower(%s)", (name,)).fetchone():
            raise ProjectConflict("Project name already exists")
        if conn.execute("SELECT count(*) AS n FROM fixture_projects").fetchone()["n"] >= 100:
            raise ProjectConflict("Project limit reached")
        row = conn.execute(
            """INSERT INTO fixture_projects(id,name,max_actions,max_states,max_requests,seconds)
               VALUES (%s,%s,%s,%s,%s,%s) RETURNING *""",
            (project_id,name,budget["max_actions"],budget["max_states"],
             budget["max_requests"],budget["seconds"])).fetchone()
        return present(row)


def list_projects():
    with store.connect() as conn:
        return [present(r) for r in conn.execute(
            "SELECT * FROM fixture_projects ORDER BY created_at,id").fetchall()]


def get(project_id):
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM fixture_projects WHERE id=%s", (project_id,)).fetchone()
        return present(row) if row else None
