"""Transactional PostgreSQL storage. Every assessment query is scoped to its owner."""
import os
import uuid

import psycopg
from psycopg.types.json import Jsonb

RETENTION_DAYS = 30


def enabled():
    return bool(os.environ.get("DATABASE_URL"))


def connect():
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=4,
                           options="-c statement_timeout=5000 -c lock_timeout=3000")


def initialize():
    with connect() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(735106421)")
        conn.execute("""CREATE TABLE IF NOT EXISTS lse_assessments (
            id uuid PRIMARY KEY, owner text NOT NULL, created_at timestamptz NOT NULL,
            payload jsonb NOT NULL)""")
        conn.execute("CREATE INDEX IF NOT EXISTS lse_owner_created ON lse_assessments(owner, created_at DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS lse_created ON lse_assessments(created_at)")
        conn.execute("""CREATE TABLE IF NOT EXISTS lse_rate_limits (
            key text PRIMARY KEY, window_start bigint NOT NULL, hits integer NOT NULL)""")


def healthy():
    with connect() as conn:
        return conn.execute("SELECT 1").fetchone()[0] == 1


def create(record):
    payload = {k: v for k, v in record.items() if k != "_owner"}
    with connect() as conn:
        conn.execute("INSERT INTO lse_assessments(id,owner,created_at,payload) VALUES (%s,%s,%s,%s)",
                     (record["assessment_id"], record["_owner"], record["created_at"], Jsonb(payload)))


def unpack(row, owner):
    if row is None:
        return None
    return {**row[0], "_owner": owner}


def get(ident, owner):
    try:
        ident = uuid.UUID(ident)
    except (ValueError, TypeError, AttributeError):
        return None
    with connect() as conn:
        row = conn.execute("""SELECT payload FROM lse_assessments
            WHERE id=%s AND owner=%s AND created_at > now() - interval '30 days'""",
            (ident, owner)).fetchone()
        return unpack(row, owner)


def list_owned(owner):
    with connect() as conn:
        rows = conn.execute("""SELECT payload FROM lse_assessments WHERE owner=%s
            AND created_at > now() - interval '30 days' ORDER BY created_at DESC LIMIT 200""",
            (owner,)).fetchall()
        return [unpack(row, owner) for row in rows]


def update(record):
    payload = {k: v for k, v in record.items() if k != "_owner"}
    with connect() as conn:
        return conn.execute("""UPDATE lse_assessments SET payload=%s WHERE id=%s
            AND owner=%s AND created_at > now() - interval '30 days'""",
            (Jsonb(payload), record["assessment_id"], record["_owner"])).rowcount == 1


def delete(ident, owner):
    try:
        ident = uuid.UUID(ident)
    except (ValueError, TypeError, AttributeError):
        return False
    with connect() as conn:
        return conn.execute("DELETE FROM lse_assessments WHERE id=%s AND owner=%s",
                            (ident, owner)).rowcount == 1


def cleanup():
    with connect() as conn:
        count = conn.execute("DELETE FROM lse_assessments WHERE created_at <= now() - interval '30 days'").rowcount
        conn.execute("DELETE FROM lse_rate_limits WHERE window_start < extract(epoch FROM now())::bigint - 3600")
        return count


def allow_rate(key, limit, seconds=60):
    """Atomic fixed window shared by all application instances."""
    with connect() as conn:
        row = conn.execute("""INSERT INTO lse_rate_limits(key,window_start,hits)
            VALUES (%s, (extract(epoch FROM now())::bigint / %s) * %s, 1)
            ON CONFLICT(key) DO UPDATE SET
              hits=CASE WHEN lse_rate_limits.window_start=EXCLUDED.window_start
                        THEN LEAST(lse_rate_limits.hits+1, %s) ELSE 1 END,
              window_start=EXCLUDED.window_start
            RETURNING hits""", (key, seconds, seconds, limit + 1)).fetchone()
        return row[0] <= limit
