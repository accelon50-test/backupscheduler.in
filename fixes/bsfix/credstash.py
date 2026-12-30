"""Secret handoff to child processes — never via command-line arguments.

argv is visible in process listings, crash dumps, and EDR/audit logs, so a
password must never appear there. Two handoff channels are provided:

  * powershell_secret_file(): for PowerCLI children. The plaintext password
    goes over a stdin pipe into a tiny PowerShell step that DPAPI-protects it
    (ConvertTo-SecureString | ConvertFrom-SecureString) into a temp file. The
    backup script (same Windows user) reverses it with ConvertTo-SecureString.
    Works on both powershell.exe 5.1 and pwsh 7 on Windows.

  * materialized_key(): for OpenSSH children. A DPAPI-encrypted private key is
    decrypted to a temp file whose ACL is restricted to the current user
    (OpenSSH refuses group/world-readable keys), yielded, then shredded.

IMPORTANT (run-as accounts): DPAPI current-user blobs only decrypt under the
Windows account that created them. If jobs run under a different account than
the UI, create the stash/key material *in the job process* under that account.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from typing import Iterator

from .dpapi import protect, unprotect, WindowsOnlyError
from .noninteractive import run_noninteractive

# The stash command reads the secret from $input (stdin) and the destination
# path from an environment variable — neither appears in argv.
STASH_COMMAND = (
    "$input | ConvertTo-SecureString -AsPlainText -Force "
    "| ConvertFrom-SecureString "
    "| Set-Content -LiteralPath $env:BS_CRED_FILE -Encoding ascii"
)


def build_stash_argv(powershell: str) -> list[str]:
    """Pure builder (unit-testable anywhere): no secret material in argv."""
    return [powershell, "-NonInteractive", "-NoProfile", "-Command", STASH_COMMAND]


@contextmanager
def powershell_secret_file(secret: str, *, powershell: str = "powershell.exe",
                           timeout: float = 60) -> Iterator[str]:
    """Yield a path to a DPAPI-protected file containing `secret`.

    The file is decryptable only by the current Windows user. Always deleted
    on exit, including on failure.
    """
    if sys.platform != "win32":
        raise WindowsOnlyError("PowerShell credential stash requires Windows.")
    tmpdir = tempfile.mkdtemp(prefix="bs-cred-")
    path = os.path.join(tmpdir, "cred.dpapi")
    try:
        result = run_noninteractive(
            build_stash_argv(powershell),
            timeout=timeout,
            env={"BS_CRED_FILE": path},
            secret_stdin=secret if secret.endswith("\n") else secret + "\n",
        )
        if not result.ok or not os.path.isfile(path):
            raise RuntimeError(
                "Failed to create DPAPI credential stash "
                f"(exit {result.returncode}): {result.output[-2000:]}"
            )
        yield path
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def icacls_restrict_argv(path: str, user: str) -> list[str]:
    """Pure builder: strip inheritance, grant only `user` full control."""
    return ["icacls", path, "/inheritance:r", "/grant:r", f"{user}:F"]


def restrict_key_acl(path: str) -> None:
    """Windows: OpenSSH rejects private keys readable by other accounts."""
    if sys.platform != "win32":
        os.chmod(path, 0o600)
        return
    user = os.environ.get("USERNAME", "")
    domain = os.environ.get("USERDOMAIN", "")
    principal = f"{domain}\\{user}" if domain else user
    res = subprocess.run(icacls_restrict_argv(path, principal), capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"icacls failed for {path}: {res.stdout} {res.stderr}")


def store_key_encrypted(private_key_pem: bytes, store_path: str) -> None:
    """Persist an SSH private key DPAPI-encrypted at rest."""
    blob = protect(private_key_pem, "BackupScheduler SSH key")
    with open(store_path, "wb") as fh:
        fh.write(blob)


@contextmanager
def materialized_key(store_path: str) -> Iterator[str]:
    """Decrypt a stored SSH key to a locked-down temp file for one run."""
    with open(store_path, "rb") as fh:
        pem = unprotect(fh.read())
    tmpdir = tempfile.mkdtemp(prefix="bs-key-")
    path = os.path.join(tmpdir, "id_ed25519")
    try:
        with open(path, "wb") as fh:
            fh.write(pem)
        restrict_key_acl(path)
        yield path
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
