"""Production configuration, safe operational events and scheduled retention."""
import asyncio
import base64
from contextlib import asynccontextmanager
import json
import logging
import os
from urllib.parse import urlparse

import production_store as store

log = logging.getLogger("lse.operations")


def production():
    return os.environ.get("LSE_ENV", "development").lower() == "production"


def public_origin():
    return (os.environ.get("LSE_PUBLIC_ORIGIN") or os.environ.get("RENDER_EXTERNAL_URL", "")).rstrip("/")


def validate_config():
    if not production():
        return
    if not store.enabled():
        raise RuntimeError("DATABASE_URL is required in production.")
    encoded = os.environ.get("LSE_SESSION_SECRET_B64")
    secret = base64.b64decode(encoded, validate=True) if encoded else os.environ.get("LSE_SESSION_SECRET", "").encode()
    if len(secret) < 32:
        raise RuntimeError("A stable LSE_SESSION_SECRET of at least 32 bytes is required.")
    origin = urlparse(public_origin())
    if (origin.scheme != "https" or not origin.hostname or origin.username is not None
            or origin.password is not None or origin.path or origin.query or origin.fragment):
        raise RuntimeError("A valid HTTPS LSE_PUBLIC_ORIGIN is required.")
    for key in ("LSE_PRIVACY_CONTACT", "LSE_PRIVACY_CONTROLLER", "LSE_PRIVACY_HOSTING",
                "LSE_BACKUP_RETENTION"):
        if not os.environ.get(key, "").strip():
            raise RuntimeError(f"{key} is required.")


def event(name, **fields):
    # Callers supply only operational numbers, route templates and exception types.
    log.warning(json.dumps({"event": name, **fields}, separators=(",", ":")))


async def retention_loop():
    while True:
        try:
            removed = await asyncio.to_thread(store.cleanup)
            event("retention_complete", removed=removed)
        except Exception as exc:
            event("retention_failed", error_type=type(exc).__name__)
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(app):
    validate_config()
    task = None
    if store.enabled():
        await asyncio.to_thread(store.initialize)
        task = asyncio.create_task(retention_loop())
        event("database_ready")
    try:
        yield
    finally:
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
