"""Open lazy, read-only connections to an explicitly named public-build database."""

import os
import re
from contextlib import contextmanager
from threading import Lock

import psycopg2
import psycopg2.extras
from psycopg2 import pool

connection_pool = None
_pool_lock = Lock()


def connection_settings():
    """Reject operational database names before attempting a connection."""
    database = os.environ.get("DB_NAME", "")
    if not re.fullmatch(r"critic_build_repo_[a-z0-9_]+", database):
        raise ValueError("DB_NAME must identify a dedicated critic_build_repo_<name> database")
    if not os.environ.get("DB_USER"):
        raise ValueError("DB_USER must be an explicit SELECT-only account")
    return dict(
        host=os.environ.get("DB_HOST", "localhost"),
        port=int(os.environ.get("DB_PORT", "5432")),
        dbname=database,
        user=os.environ["DB_USER"],
        password=os.environ.get("DB_PASSWORD", ""),
        application_name="critic_web",
        connect_timeout=10,
        options="-c search_path=catalog,public -c default_transaction_read_only=on "
        "-c statement_timeout=120000 -c idle_in_transaction_session_timeout=120000 "
        "-c max_parallel_workers_per_gather=0",
    )


def check_readonly_role(conn, database):
    """Reject elevated roles and effective write privileges, not just writable transactions."""
    with conn.cursor() as cur:
        cur.execute("""
            SELECT current_database(), current_setting('transaction_read_only'), rolsuper, rolcreatedb, rolcreaterole,
       rolreplication, rolbypassrls
FROM pg_roles
WHERE rolname = current_user
        """)
        row = cur.fetchone()
        if not row or row[0] != database or row[1] != "on" or any(row[2:]):
            raise PermissionError("Web connections require an unprivileged read-only role")
        cur.execute("""
            SELECT has_database_privilege(current_database(), 'CREATE,TEMP'), EXISTS
    (SELECT 1
     FROM pg_namespace
     WHERE nspname IN ('catalog','public')
         AND has_schema_privilege(oid, 'CREATE')), EXISTS
    (SELECT 1
     FROM pg_class c
     JOIN pg_namespace n ON n.oid=c.relnamespace
     WHERE n.nspname IN ('catalog','public')
         AND c.relkind IN ('r','p','v','m','f')
         AND has_table_privilege(c.oid,
                 'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER'))
        """)
        if any(cur.fetchone()):
            raise PermissionError("Web role has effective privileges beyond SELECT")
    conn.rollback()


def get_pool():
    """Initialize once after configuration and privileges have both been checked."""
    global connection_pool
    with _pool_lock:
        if connection_pool is None:
            settings = connection_settings()
            candidate = None
            try:
                candidate = pool.ThreadedConnectionPool(1, 10, **settings)
                conn = candidate.getconn()
                try:
                    check_readonly_role(conn, settings["dbname"])
                finally:
                    candidate.putconn(conn)
            except Exception:
                if candidate is not None:
                    candidate.closeall()
                raise PermissionError(
                    "Web connection or SELECT-only privilege check failed"
                ) from None
            connection_pool = candidate
    return connection_pool


@contextmanager
def get_db():
    connections = get_pool()
    conn = connections.getconn()
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            yield cur
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        connections.putconn(conn)


@contextmanager
def get_db_stream(name="critic_stream", itersize=5000, statement_timeout_ms=600000):
    connections = get_pool()
    conn = connections.getconn()
    try:
        with conn.cursor() as setup:
            setup.execute("SET statement_timeout = %s", (statement_timeout_ms,))
        with conn.cursor(name=name, cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.itersize = itersize
            yield cur
    finally:
        conn.rollback()
        connections.putconn(conn)
