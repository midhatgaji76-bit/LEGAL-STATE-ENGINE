"""Explicit, idempotent import of owned local records into PostgreSQL."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import uuid

from psycopg.types.json import Jsonb
import production_store as store


def import_records(path):
    records = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(records, list):
        raise ValueError("Expected a history list.")
    store.initialize()
    imported = skipped = 0
    cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    with store.connect() as conn:
        for record in records:
            try:
                ident = str(uuid.UUID(record["assessment_id"]))
                owner = record["_owner"]
                created = datetime.fromisoformat(record["created_at"])
                if len(owner) != 64 or any(c not in "0123456789abcdef" for c in owner):
                    raise ValueError()
                if created.tzinfo is None or created <= cutoff:
                    raise ValueError()
                payload = {k: v for k, v in record.items() if k != "_owner"}
            except (KeyError, TypeError, ValueError, AttributeError):
                skipped += 1
                continue
            count = conn.execute("""INSERT INTO lse_assessments(id,owner,created_at,payload)
                VALUES (%s,%s,%s,%s) ON CONFLICT(id) DO NOTHING""",
                (ident, owner, created, Jsonb(payload))).rowcount
            imported += count
            skipped += 1 - count
    return imported, skipped


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", required=True)
    parser.add_argument("--confirm-import", action="store_true")
    args = parser.parse_args()
    if not args.confirm_import:
        parser.error("Use --confirm-import after reviewing the source and target database.")
    try:
        added, skipped = import_records(args.file)
        print(f"Imported {added} records; skipped {skipped}.")
    except Exception as exc:
        print("Import failed: " + type(exc).__name__)
        raise SystemExit(1) from None
