"""Common functions for CRITIC research data."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import os
import re
import json
import tempfile
import psycopg2
from analysis.common import resolve_path

CODE = Path(__file__).resolve().parent


def atomic(path, value):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    tmp.replace(path)


def run_root():
    return resolve_path(os.environ["CRITIC_RUN_DIR"])


def check_output(path):
    p = resolve_path(path).resolve()
    if p == CODE.parent or CODE.parent in p.parents:
        raise ValueError("Output directory must be outside the code repository")
    p.mkdir(parents=True, exist_ok=False)
    for name in ["queries", "results", "logs", "graphs"]:
        d = p / name
        d.mkdir(exist_ok=True)
        with tempfile.TemporaryFile(dir=d) as f:
            f.write(b"write probe")
    return p


class BuildConnection(psycopg2.extensions.connection):
    pass


def connect(readonly=False, schema="public,catalog"):
    if schema not in {"public,catalog", "catalog,public"}:
        raise ValueError("Unsupported schema search path")
    target = os.environ.get("CRITIC_TEST_DBNAME", "")
    if not re.fullmatch("critic_build_repo_[a-z0-9_]+", target):
        raise ValueError(
            "Target must be an explicit dedicated critic_build_repo_<run> database"
        )
    c = psycopg2.connect(
        host=os.environ.get("CRITIC_DB_HOST", "127.0.0.1"),
        port=int(os.environ.get("CRITIC_DB_PORT", "5432")),
        user=os.environ["CRITIC_DB_USER"],
        password=os.environ.get("CRITIC_DB_PASSWORD", ""),
        dbname=target,
        connection_factory=BuildConnection,
        connect_timeout=10,
        application_name="critic_repository_pipeline",
    )
    c.set_session(readonly=readonly)
    with c.cursor() as q:
        q.execute("SELECT current_database()")
        actual = q.fetchone()[0]
        if actual != target:
            c.close()
            raise ValueError("Connected database does not match requested dedicated target")
        q.execute("SET search_path TO " + schema)
        q.execute(
            "SET statement_timeout='30min'; SET lock_timeout='5s'; SET max_parallel_workers_per_gather=0; SET work_mem='64MB'"
        )
    c.commit()
    c.critic_identity = {
        "dbname": target,
        "host": os.environ.get("CRITIC_DB_HOST", "127.0.0.1"),
        "port": int(os.environ.get("CRITIC_DB_PORT", "5432")),
    }
    return c


class TransactionView:
    """Suppress loader commits inside the orchestrator's stage transaction."""

    def __init__(self, connection):
        self.connection = connection

    def __getattr__(self, name):
        return getattr(self.connection, name)

    def commit(self):
        pass

    def close(self):
        pass


DATA_DIR = os.environ.get("CRITIC_DATA_DIR", "")
RESULT_DIR = os.environ.get("CRITIC_RUN_DIR", "")


def get_conn():
    return connect(schema="catalog,public")


def get_or_create_source(cur, source_name, source_type="public_db", **kwargs):
    cur.execute("SELECT source_id FROM source_registry WHERE source_name=%s", (source_name,))
    row = cur.fetchone()
    if row:
        return row[0]
    cur.execute(
        "INSERT INTO source_registry(source_name,source_type) VALUES (%s,%s) RETURNING source_id",
        (source_name, source_type),
    )
    return cur.fetchone()[0]
