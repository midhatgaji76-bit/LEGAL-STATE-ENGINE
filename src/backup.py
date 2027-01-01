"""Encrypted PostgreSQL logical backups to a private S3 bucket."""
import argparse
from datetime import datetime, timezone
import hashlib
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import boto3
from cryptography.fernet import Fernet
from psycopg.conninfo import conninfo_to_dict
import psycopg

MAX_DUMP = 128 * 1024 * 1024


def pg_environment(url):
    values = conninfo_to_dict(url)
    names = {"host": "PGHOST", "port": "PGPORT", "user": "PGUSER", "password": "PGPASSWORD",
             "dbname": "PGDATABASE", "sslmode": "PGSSLMODE", "sslrootcert": "PGSSLROOTCERT",
             "sslcert": "PGSSLCERT", "sslkey": "PGSSLKEY"}
    if set(values) - set(names):
        raise ValueError("Unsupported database connection options for backup.")
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR", "HOME") if k in os.environ}
    env.update({names[k]: v for k, v in values.items()})
    env["PGCONNECT_TIMEOUT"] = "10"
    return env


def dump(url):
    # PostgreSQL tools on Windows can translate binary standard streams.
    with TemporaryDirectory(prefix="lse-backup-") as directory:
        path = Path(directory) / "database.dump"
        subprocess.run(["pg_dump", "--format=custom", "--no-owner", "--no-acl", "--file", str(path)],
            env=pg_environment(url), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180, check=True)
        if path.stat().st_size > MAX_DUMP:
            raise ValueError("Backup exceeds the configured size limit.")
        return path.read_bytes()


def backup():
    cipher = Fernet(os.environ["LSE_BACKUP_KEY"].encode())
    data = cipher.encrypt(dump(os.environ["DATABASE_URL"]))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    key = "lse/" + stamp + ".dump.fernet"
    boto3.client("s3").put_object(Bucket=os.environ["LSE_BACKUP_BUCKET"], Key=key, Body=data,
        ServerSideEncryption="AES256", Metadata={"sha256": hashlib.sha256(data).hexdigest()})
    return key


def restore(key):
    # Restore only to a separately provisioned, empty database.
    target = os.environ["RESTORE_DATABASE_URL"]
    if target == os.environ.get("DATABASE_URL"):
        raise ValueError("Refusing to restore to the source database.")
    with psycopg.connect(target, connect_timeout=10) as conn:
        count = conn.execute("""SELECT count(*) FROM information_schema.tables
            WHERE table_schema NOT IN ('pg_catalog','information_schema')""").fetchone()[0]
        if count:
            raise ValueError("Restore target must be an empty database.")
    response = boto3.client("s3").get_object(Bucket=os.environ["LSE_BACKUP_BUCKET"], Key=key)
    encrypted = response["Body"].read(MAX_DUMP * 2 + 1)
    if len(encrypted) > MAX_DUMP * 2:
        raise ValueError("Backup exceeds the configured size limit.")
    data = Fernet(os.environ["LSE_BACKUP_KEY"].encode()).decrypt(encrypted)
    env = pg_environment(target)
    name = env.get("PGDATABASE", "")
    if not name or not all(c.isalnum() or c == "_" for c in name):
        raise ValueError("Restore database name must contain only letters, digits and underscores.")
    with TemporaryDirectory(prefix="lse-restore-") as directory:
        path = Path(directory) / "database.dump"
        path.write_bytes(data)
        subprocess.run(["pg_restore", "--dbname", name, "--exit-on-error", "--no-owner", "--no-acl", str(path)],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180, check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--restore-key")
    parser.add_argument("--confirm-restore", action="store_true")
    args = parser.parse_args()
    try:
        if args.restore_key:
            if not args.confirm_restore:
                parser.error("Restoring requires --confirm-restore and an empty target database.")
            restore(args.restore_key)
            print("Restore completed.")
        else:
            backup()
            print("Encrypted backup completed.")
    except Exception as exc:
        # Never print connection strings, credentials or document contents.
        print("Backup operation failed: " + type(exc).__name__)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
