"""Immutable scoped contract library; no execution or network authority."""
from uuid import uuid4

from . import m1_store as store
from .api_json_saved import canonical_contract, name_value, verify_saved

LIMIT = 30
PUBLIC = "id,project_id,environment_id,name,contract_sha256,operation_count,created_at"


class Conflict(ValueError):
    pass


class Missing(ValueError):
    pass


def read_locked(conn, project_id, environment_id, contract_id):
    row = conn.execute(
        """SELECT * FROM fixture_api_contracts
           WHERE project_id=%s AND environment_id=%s AND id=%s""",
        (project_id, environment_id, contract_id)).fetchone()
    if row is None:
        raise Missing("Saved API contract not found")
    try:
        verify_saved(row["contract_json"].encode("ascii"), row["contract_sha256"], row["operation_count"])
    except (ValueError, UnicodeError, TypeError):
        raise Conflict("Saved API contract integrity mismatch") from None
    return row


def public(row):
    return {key: row[key] for key in PUBLIC.split(",")}


def save(project_id, environment_id, name, raw):
    name = name_value(name)
    canonical, digest, count = canonical_contract(raw)
    with store.connect() as conn:
        env = conn.execute("SELECT id FROM fixture_environments WHERE project_id=%s AND id=%s FOR UPDATE",
                           (project_id, environment_id)).fetchone()
        if env is None:
            raise Missing("Environment not found")
        existing = conn.execute(
            """SELECT * FROM fixture_api_contracts WHERE project_id=%s AND environment_id=%s
               AND (contract_sha256=%s OR lower(name)=lower(%s))""",
            (project_id, environment_id, digest, name)).fetchall()
        if existing:
            if (len(existing) != 1 or existing[0]["name"] != name
                    or existing[0]["contract_sha256"] != digest
                    or existing[0]["contract_json"] != canonical.decode("ascii")):
                raise Conflict("Contract name or content already saved with different identity")
            return public(read_locked(conn, project_id, environment_id, existing[0]["id"]))
        total = conn.execute("SELECT count(*) AS n FROM fixture_api_contracts WHERE project_id=%s AND environment_id=%s",
                             (project_id, environment_id)).fetchone()["n"]
        if total >= LIMIT:
            raise Conflict("Saved API contract capacity reached")
        row = conn.execute(
            """INSERT INTO fixture_api_contracts(id,project_id,environment_id,name,contract_sha256,contract_json,operation_count)
               VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (uuid4(), project_id, environment_id, name, digest, canonical.decode("ascii"), count)).fetchone()
        return public(row)


def list_contracts(project_id, environment_id):
    with store.connect() as conn:
        rows = conn.execute(
            f"""SELECT {PUBLIC} FROM fixture_api_contracts WHERE project_id=%s AND environment_id=%s
                ORDER BY created_at DESC,id DESC LIMIT %s""", (project_id, environment_id, LIMIT)).fetchall()
    return rows
