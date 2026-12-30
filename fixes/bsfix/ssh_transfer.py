"""OpenSSH helpers that CANNOT prompt during a backup run (Proxmox fix).

Why 5.32 fails: the backup path shells out to Windows OpenSSH ssh/scp with
password auth. OpenSSH by design never accepts a password from stdin or an
environment variable — it opens the console (or /dev/tty) and prompts. In a
background run that prompt is invisible, so every backup fails with
"Enter the Proxmox password." while Test connection / Discover (which use the
REST API with the token) succeed.

Fix: key-based auth for all backup-time transfers, with:

  -o BatchMode=yes            -> prompts are DISABLED; missing/wrong key is an
                                 immediate "Permission denied (publickey)"
  -o IdentitiesOnly=yes       -> only our key is offered (no agent surprises)
  -o StrictHostKeyChecking=accept-new -> first-seen host keys are recorded,
                                 changed keys still fail (no MITM downgrade)
  -o ConnectTimeout=...       -> unreachable node fails fast

A one-time, explicitly interactive setup step installs the public key on the
Proxmox node (setup happens in the UI where a visible prompt is acceptable —
backup runs never prompt). The PVE API has NO backup-download endpoint
(verified against proxmox/pve-storage PVE/API2/Storage/{Content,Status}.pm),
so SCP remains the transfer channel; it just must never ask for a password.
"""
from __future__ import annotations

import os

from .noninteractive import run_noninteractive

DEFAULT_CONNECT_TIMEOUT = 15


def ssh_options(keyfile: str, *, connect_timeout: int = DEFAULT_CONNECT_TIMEOUT,
                strict_host_key: str = "accept-new") -> list[str]:
    """Options shared by ssh and scp. BatchMode=yes is the critical flag."""
    return [
        "-i", keyfile,
        "-o", "BatchMode=yes",
        "-o", "IdentitiesOnly=yes",
        "-o", f"StrictHostKeyChecking={strict_host_key}",
        "-o", f"ConnectTimeout={connect_timeout}",
    ]


def ssh_exec_argv(keyfile: str, user: str, host: str, remote_cmd: str,
                  *, port: int = 22, **opt_kw) -> list[str]:
    return ["ssh", *ssh_options(keyfile, **opt_kw), "-p", str(port),
            f"{user}@{host}", remote_cmd]


def scp_download_argv(keyfile: str, user: str, host: str, remote_path: str,
                      local_path: str, *, port: int = 22, **opt_kw) -> list[str]:
    # scp uses -P (capital) for the port; ssh uses -p.
    return ["scp", *ssh_options(keyfile, **opt_kw), "-P", str(port),
            f"{user}@{host}:{remote_path}", local_path]


def keygen_argv(private_path: str, comment: str = "backup-scheduler") -> list[str]:
    """Ed25519 keypair, no passphrase (protected at rest with DPAPI instead)."""
    return ["ssh-keygen", "-t", "ed25519", "-N", "", "-f", private_path,
            "-C", comment]


def generate_keypair(private_path: str) -> str:
    """Create the job keypair; returns the public key line for installation."""
    os.makedirs(os.path.dirname(private_path) or ".", exist_ok=True)
    res = run_noninteractive(keygen_argv(private_path), timeout=60)
    if not res.ok:
        raise RuntimeError(f"ssh-keygen failed: {res.output[-2000:]}")
    with open(private_path + ".pub", "r", encoding="utf-8") as fh:
        return fh.read().strip()


def install_key_remote_command(pubkey_line: str) -> str:
    """Idempotent authorized_keys installation command for the Proxmox node."""
    if "'" in pubkey_line or "\n" in pubkey_line:
        raise ValueError("invalid public key line")
    return (
        "mkdir -p ~/.ssh && chmod 700 ~/.ssh && "
        "touch ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys && "
        f"(grep -qxF '{pubkey_line}' ~/.ssh/authorized_keys || "
        f"echo '{pubkey_line}' >> ~/.ssh/authorized_keys)"
    )


def install_public_key_interactive(user: str, host: str, pubkey_line: str,
                                   *, port: int = 22) -> None:
    """ONE-TIME setup step, run from the UI with a VISIBLE console.

    Deliberately NOT BatchMode and NOT run_noninteractive: the user may type
    the node password once here, during connection setup. This function must
    never be called from a scheduled/manual backup run.
    """
    import subprocess
    argv = ["ssh", "-p", str(port),
            "-o", "StrictHostKeyChecking=accept-new",
            f"{user}@{host}", install_key_remote_command(pubkey_line)]
    res = subprocess.run(argv)  # console attached on purpose (setup only)
    if res.returncode != 0:
        raise RuntimeError(
            "Public key installation failed. Install this key manually in "
            "~/.ssh/authorized_keys on the Proxmox node:\n" + pubkey_line
        )


def download_file(keyfile: str, user: str, host: str, remote_path: str,
                  local_path: str, *, port: int = 22,
                  timeout: float = 3600) -> None:
    """Backup-time SCP download. Raises instead of prompting, always."""
    os.makedirs(os.path.dirname(local_path) or ".", exist_ok=True)
    res = run_noninteractive(
        scp_download_argv(keyfile, user, host, remote_path, local_path, port=port),
        timeout=timeout,
    )
    if not res.ok:
        raise RuntimeError(
            f"SCP download failed for {remote_path} (exit {res.returncode}). "
            "If this says 'Permission denied (publickey)', re-run the one-time "
            f"key setup for {user}@{host}.\n{res.output[-2000:]}"
        )
