"""Proxmox VE backup orchestration — the fixed 5.32 backup path.

Flow (matches the documented 5.32 design, minus the credential defect):
  1. vzdump via REST API with the SAME token used by Test connection /
     Discover, remove=0 so nothing is auto-pruned.
  2. Wait for the task; locate the archive path from the task log.
  3. Download archive (+ .log/.notes auxiliaries when present) to EVERY
     destination over SCP with key auth + BatchMode=yes — prompting is
     impossible; a missing key fails fast with a descriptive error.
  4. Verify each downloaded archive's size against the storage content list.
  5. Only after ALL destinations hold verified copies: DELETE the temporary
     volume via the API. On any failure the volume is kept for retry.

No password is used anywhere in this path, so "Enter the Proxmox password."
can no longer occur.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from .credstash import materialized_key
from .noninteractive import run_noninteractive
from .proxmox_api import ProxmoxAPI, parse_archive_path
from .ssh_transfer import download_file, ssh_exec_argv


@dataclass
class ProxmoxJob:
    base_url: str                  # https://node:8006
    token_id: str                  # user@realm!tokenname
    token_secret: str
    node: str
    vmid: int
    storage: str                   # directory storage with 'backup' content
    ssh_user: str                  # e.g. root
    ssh_host: str
    key_store_path: str            # DPAPI-encrypted private key (see README setup)
    mode: str = "snapshot"         # snapshot | suspend | stop
    ssh_port: int = 22
    verify: bool | str = True
    task_timeout: float = 6 * 3600
    transfer_timeout: float = 6 * 3600
    compress: str = "zstd"


def _existing_remote_files(keyfile: str, job: ProxmoxJob,
                           archive_path: str) -> list[str]:
    """Archive plus vzdump auxiliaries (.log, .notes) that exist on the node."""
    candidates = [archive_path, archive_path + ".log", archive_path + ".notes"]
    quoted = " ".join(f"'{p}'" for p in candidates)
    res = run_noninteractive(
        ssh_exec_argv(keyfile, job.ssh_user, job.ssh_host,
                      f"ls -1 {quoted} 2>/dev/null || true", port=job.ssh_port),
        timeout=120,
    )
    if not res.ok:
        raise RuntimeError(f"Could not list backup files on node: {res.output[-1000:]}")
    found = [ln.strip() for ln in res.output.splitlines() if ln.strip().startswith("/")]
    return found or [archive_path]


def run_backup(job: ProxmoxJob, destinations: list[str],
               *, api: ProxmoxAPI | None = None,
               downloader=download_file,
               remote_lister=None,
               keyfile_override: str | None = None) -> list[str]:
    """Execute the backup. Returns local artifact paths (first destination).

    api/downloader/remote_lister/keyfile_override are injection points for tests.
    """
    if not destinations:
        raise ValueError("at least one destination is required")
    api = api or ProxmoxAPI(job.base_url, job.token_id, job.token_secret,
                            verify=job.verify)

    upid = api.vzdump(job.node, job.vmid, job.storage, job.mode,
                      compress=job.compress)
    status = api.wait_task(job.node, upid, timeout=job.task_timeout)
    log_lines = api.task_log_lines(job.node, upid)
    if status.get("exitstatus") != "OK":
        raise RuntimeError(
            f"vzdump failed for VM {job.vmid} ({status.get('exitstatus')}). "
            f"Task log tail:\n" + "\n".join(log_lines[-25:])
        )

    archive_path = parse_archive_path(log_lines)
    basename = archive_path.rsplit("/", 1)[-1]
    volume = api.find_backup(job.node, job.storage, job.vmid, basename)
    volid = volume["volid"]
    expected_size = int(volume.get("size", 0))

    lister = remote_lister or _existing_remote_files
    artifacts: list[str] = []
    try:
        if keyfile_override is not None:
            _transfer_all(job, keyfile_override, archive_path, destinations,
                          expected_size, downloader, artifacts, lister)
        else:
            with materialized_key(job.key_store_path) as keyfile:
                _transfer_all(job, keyfile, archive_path, destinations,
                              expected_size, downloader, artifacts, lister)
    except Exception as exc:
        raise RuntimeError(
            f"Proxmox backup transfer failed; temporary volume {volid} was "
            f"KEPT on storage {job.storage!r} for retry/cleanup. Cause: {exc}"
        ) from exc

    # ALL destinations verified — only now remove the temporary volume.
    api.delete_content(job.node, job.storage, volid)
    return artifacts


def _transfer_all(job: ProxmoxJob, keyfile: str, archive_path: str,
                  destinations: list[str], expected_size: int,
                  downloader, artifacts: list[str], lister) -> None:
    remote_files = lister(keyfile, job, archive_path)
    for dest in destinations:
        os.makedirs(dest, exist_ok=True)
        for remote in remote_files:
            local = os.path.join(dest, remote.rsplit("/", 1)[-1])
            downloader(keyfile, job.ssh_user, job.ssh_host, remote, local,
                       port=job.ssh_port, timeout=job.transfer_timeout)
            if remote == archive_path and expected_size > 0:
                actual = os.path.getsize(local)
                if actual != expected_size:
                    raise RuntimeError(
                        f"size mismatch for {local}: expected {expected_size}, got {actual}"
                    )
            if remote == archive_path:
                artifacts.append(local)
