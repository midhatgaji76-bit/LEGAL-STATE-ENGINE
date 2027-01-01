"""Run untrusted document parsing in a bounded, credential-free child process."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import platform
from threading import BoundedSemaphore

from document_evidence_analyzer import DocumentError, MAX_BYTES

_slots = BoundedSemaphore(2)
_worker = Path(__file__).resolve().with_name("document_worker.py")


def analyze_safely(filename, content):
    if len(content) > MAX_BYTES:
        raise DocumentError("The file exceeds the 10 MB limit.")
    if not _slots.acquire(blocking=False):
        raise DocumentError("Document processing is busy. Please try again shortly.")
    try:
        with tempfile.TemporaryDirectory(prefix="lse-parser-") as directory:
            env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR") if k in os.environ}
            env.update({"TEMP": directory, "TMP": directory, "HOME": directory})
            if platform.system() == "Linux" and os.environ.get("LSE_ENV") == "production":
                env["LSE_WORKER_SECCOMP"] = "1"
            header = json.dumps({"filename": filename[:150]}, ensure_ascii=True).encode("ascii") + b"\n"
            try:
                child = subprocess.run([sys.executable, "-I", str(_worker)], input=header + content,
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=directory, env=env,
                    timeout=12, check=False)
            except subprocess.TimeoutExpired as exc:
                raise DocumentError("Document processing timed out. Try a smaller file.") from exc
            if child.returncode != 0 or len(child.stdout) > 128_000:
                raise DocumentError("The document exceeded safe processing limits.")
            try:
                result = json.loads(child.stdout)
            except (ValueError, UnicodeDecodeError) as exc:
                raise DocumentError("The document could not be processed safely.") from exc
            if "error" in result:
                raise DocumentError(result["error"])
            return result["analysis"]
    finally:
        _slots.release()
