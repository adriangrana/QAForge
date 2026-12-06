"""Isolated v19 -> v20 migration preserving genuine controlled TLS ledger rows."""
import os
import sys
from pathlib import Path
from uuid import UUID
from psycopg import sql
from psycopg.types.json import Jsonb
from qaforge import m1_store as store
from qaforge.project_policy import DEFAULT_PROJECT


def rows(conn,table):
    return [r["row"] for r in conn.execute(sql.SQL("SELECT to_jsonb(t) AS row FROM {} t ORDER BY to_jsonb(t)::text").format(sql.Identifier(table))).fetchall()]


def main():
    pid=UUID(sys.argv[1])
    assert pid!=DEFAULT_PROJECT and os.environ["QAFORGE_DB_NAME"]=="qaforge"
    tables=("fixture_projects","fixture_environments","target_read_policies","target_read_sessions")
    with store.connect() as conn:
        original={t:rows(conn,t) for t in tables}
        assert len(original["target_read_sessions"])==2
        assert {r["close_reason"] for r in original["target_read_sessions"]}=={"completed","cancelled"}
        assert all(r["project_id"]==str(pid) and r["launch_manifest_sha256"] for r in original["target_read_sessions"])
        assert len(rows(conn,"target_json_reports"))==1
    os.environ["QAFORGE_DB_NAME"]="qaforge_migration_control"
    migrations=sorted((Path(store.__file__).parent/"migrations").glob("*.sql"))
    assert [int(p.name[:3]) for p in migrations]==list(range(1,21))
    with store.connect() as conn:
        assert conn.execute("SELECT count(*) AS n FROM pg_tables WHERE schemaname='public'").fetchone()["n"]==0
        conn.execute("CREATE TABLE qaforge_migrations(version integer PRIMARY KEY)")
        for version,path in enumerate(migrations[:19],1):
            conn.execute(path.read_text())
            conn.execute("INSERT INTO qaforge_migrations VALUES (%s)",(version,))
        # Migrations create the default project/environment. Replace their
        # exact rows with genuine current rows before copying dependent data.
        for table in ("fixture_environments","fixture_projects"):
            conn.execute(sql.SQL("DELETE FROM {}").format(sql.Identifier(table)))
        for table in tables:
            statement=sql.SQL("INSERT INTO {} SELECT (jsonb_populate_record(NULL::{},%s)).*").format(sql.Identifier(table),sql.Identifier(table))
            for row in original[table]:
                conn.execute(statement,(Jsonb(row),))
        assert {r["version"] for r in conn.execute("SELECT version FROM qaforge_migrations")}==set(range(1,20))
        assert all(rows(conn,t)==original[t] for t in tables)
    store.migrate()
    store.migrate()
    with store.connect() as conn:
        assert all(rows(conn,t)==original[t] for t in tables)
        assert rows(conn,"target_json_reports")==[]
        assert {r["version"] for r in conn.execute("SELECT version FROM qaforge_migrations")}==set(range(1,21))
    print("Schema 19 -> 20 preserves genuine terminal TLS sessions and creates no historical reports")


if __name__=="__main__":
    main()
