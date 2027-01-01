"""Isolated document parser process. Never receives application credentials."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

if sys.platform.startswith("linux"):
    import resource
    import ctypes
    resource.setrlimit(resource.RLIMIT_AS, (768 * 1024**2, 768 * 1024**2))
    resource.setrlimit(resource.RLIMIT_CPU, (8, 8))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    resource.setrlimit(resource.RLIMIT_NOFILE, (32, 32))
    # Prevent privilege gain across exec, even if the host permits it.
    if ctypes.CDLL(None, use_errno=True).prctl(38, 1, 0, 0, 0) != 0:
        raise RuntimeError("Unable to set no_new_privs")

from document_evidence_analyzer import analyze_document, DocumentError, MAX_BYTES


def restrict_syscalls():
    """Deny network access and new processes on Linux production hosts."""
    import ctypes
    import errno
    lib = ctypes.CDLL("libseccomp.so.2", use_errno=True)
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_syscall_resolve_name.restype = ctypes.c_int
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_release.argtypes = [ctypes.c_void_p]
    ctx = lib.seccomp_init(0x7fff0000)
    if not ctx:
        raise RuntimeError("Cannot initialize parser restrictions")
    try:
        for name in ("socket", "socketpair", "connect", "bind", "listen", "accept", "accept4",
                     "execve", "execveat", "fork", "vfork", "clone", "clone3", "ptrace",
                     "mount", "unshare", "setns", "process_vm_readv", "process_vm_writev"):
            number = lib.seccomp_syscall_resolve_name(name.encode())
            if number >= 0 and lib.seccomp_rule_add(ctx, 0x00050000 | errno.EPERM, number, 0) != 0:
                raise RuntimeError("Cannot restrict parser syscall")
        if lib.seccomp_load(ctx) != 0:
            raise RuntimeError("Cannot activate parser restrictions")
    finally:
        lib.seccomp_release(ctx)


def main():
    try:
        if os.environ.get("LSE_WORKER_SECCOMP") == "1":
            restrict_syscalls()
        header = sys.stdin.buffer.readline(512)
        filename = json.loads(header)["filename"]
        content = sys.stdin.buffer.read(MAX_BYTES + 1)
        result = {"analysis": analyze_document(filename, content)}
    except DocumentError as error:
        result = {"error": str(error)}
    except Exception:
        result = {"error": "The document could not be processed safely."}
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=True).encode("ascii"))


if __name__ == "__main__":
    main()
