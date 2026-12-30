"""VMware vSphere backup orchestration — the fixed 5.32 backup path.

Why 5.32 fails: the backup child calls Connect-VIServer with -User but without
a usable -Credential (or reuses a secure string created in another process —
DPAPI/secure strings are user+session scoped and do not survive that handoff).
PowerCLI then prompts "Enter the VMware password." on a hidden console and the
run fails, while Test connection / Discover succeed interactively.

Fix:
  1. The password travels parent->child ONLY through a stdin pipe into a
     DPAPI-protected stash file (never argv, never an env var containing the
     secret itself).
  2. The backup script builds the PSCredential INSIDE the child process from
     that stash (same Windows user) and calls Connect-VIServer -Credential.
  3. PowerShell runs with -NonInteractive -NoProfile, detached from any
     console: a prompt attempt becomes an immediate error, never a hang.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from .credstash import powershell_secret_file
from .noninteractive import run_noninteractive

SCRIPT_PATH = Path(__file__).with_name("backup_vmware.ps1")


@dataclass
class VMwareJob:
    server: str                    # vCenter or ESXi hostname
    user: str                      # e.g. administrator@vsphere.local
    password: str                  # decrypted from the credential store in-process
    vms: list[str]
    destination: str               # local folder for this run
    zip_output: bool = False
    accept_self_signed_cert: bool = False
    powershell: str = "powershell.exe"   # host where PowerCLI 13.x is installed
    timeout: float = 6 * 3600


def build_backup_argv(job: VMwareJob, credfile: str,
                      script: str | os.PathLike = SCRIPT_PATH) -> list[str]:
    """Pure builder (unit-testable anywhere). The password is NOT in argv."""
    argv = [
        job.powershell,
        "-NonInteractive", "-NoProfile", "-ExecutionPolicy", "Bypass",
        "-File", str(script),
        "-CredFile", credfile,
        "-Server", job.server,
        "-User", job.user,
        "-VMs", ",".join(job.vms),
        "-Destination", job.destination,
    ]
    if job.zip_output:
        argv.append("-Zip")
    if job.accept_self_signed_cert:
        argv.append("-AcceptSelfSignedCert")
    return argv


def run_backup(job: VMwareJob) -> str:
    """Run the backup; returns the child's log output. Raises on failure."""
    if not job.vms:
        raise ValueError("no VMs selected")
    if not job.password:
        raise ValueError(
            "VMware password missing from the stored credential for this job. "
            "Fix the credential instead of letting PowerCLI prompt."
        )
    os.makedirs(job.destination, exist_ok=True)
    with powershell_secret_file(job.password, powershell=job.powershell) as credfile:
        result = run_noninteractive(
            build_backup_argv(job, credfile),
            timeout=job.timeout,
        )
    if not result.ok:
        raise RuntimeError(
            f"VMware backup failed (exit {result.returncode}). "
            f"Log tail:\n{result.output[-4000:]}"
        )
    return result.output
