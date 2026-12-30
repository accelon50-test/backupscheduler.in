"""Non-interactive child-process execution for backup runs.

This is the structural fix for the 5.32 failures:

    VMware  backup run -> "Enter the VMware password."
    Proxmox backup run -> "Enter the Proxmox password."

Mechanism of the bug: Test connection / Discover run in the interactive UI
process, so a tool that is missing credentials can prompt and the user types
the password. Scheduled/manual backup runs execute in a background child. On
Windows, OpenSSH reads passwords from the *console* (not stdin), and
PowerShell can open prompt dialogs — so a child created with a hidden console
(CREATE_NO_WINDOW) prompts invisibly and the run fails/hangs.

The fix enforced here for EVERY external tool used by a backup run:

  1. stdin is DEVNULL (or an exact secret pipe) — never an inherited console.
  2. The child is created DETACHED from any console on Windows, so no tool
     can open a hidden prompt. Missing credentials become an immediate,
     descriptive error instead of a prompt.
  3. Output is scanned for known prompt signatures; if a tool still tries to
     prompt, we kill it and raise CredentialPromptError with remediation text.
  4. Hard timeout with process-tree kill — a hung prompt can never stall the
     scheduler.

Pure argv/flag construction lives in the sibling modules so it is unit-testable
on any OS; actual execution here is cross-platform.
"""
from __future__ import annotations

import os
import re
import signal
import subprocess
import sys
import threading
from dataclasses import dataclass

# Signatures of interactive prompting. If any of these appear, the run is
# aborted with CredentialPromptError — a backup must NEVER wait for a human.
PROMPT_SIGNATURES = (
    re.compile(r"Enter the .{0,40}password", re.IGNORECASE),   # app fallback prompts
    re.compile(r"(?m)^.*\bpassword\s*:\s*$", re.IGNORECASE),   # ssh / hdbsql / generic
    re.compile(r"are you sure you want to continue connecting", re.IGNORECASE),  # ssh host key
    re.compile(r"NonInteractive mode", re.IGNORECASE),         # PowerShell refusing a prompt
    re.compile(r"read_passphrase|can't open /dev/tty", re.IGNORECASE),
)

REMEDIATION = (
    "A backup run attempted an interactive credential prompt. Backup runs are "
    "non-interactive by design: verify the stored credential for this job is "
    "complete (VMware: user+password; Proxmox: API token AND an authorized SSH "
    "key), and that the job runs under the Windows account the credential was "
    "saved for. See fixes/README.md."
)


class CredentialPromptError(RuntimeError):
    """An external tool tried to prompt for credentials during a backup run."""


class ToolTimeoutError(RuntimeError):
    """An external tool exceeded its hard timeout and was killed."""


@dataclass
class RunResult:
    returncode: int
    output: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0


def contains_prompt(text: str) -> bool:
    """True if tool output contains a known interactive-prompt signature."""
    return any(p.search(text) for p in PROMPT_SIGNATURES)


def creation_flags() -> int:
    """Windows: no console at all. POSIX: own session for tree-kill."""
    if sys.platform == "win32":
        # DETACHED_PROCESS: child has NO console, so OpenSSH cannot open a
        # hidden password prompt. CREATE_NEW_PROCESS_GROUP: clean tree kill.
        return subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]
    return 0


def kill_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       capture_output=True)
    else:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except ProcessLookupError:
            pass


def _close_stdout(proc: subprocess.Popen, pump: threading.Thread) -> None:
    if not pump.is_alive() and proc.stdout is not None:
        try:
            proc.stdout.close()
        except OSError:
            pass


def run_noninteractive(argv: list[str], *, timeout: float,
                       env: dict[str, str] | None = None,
                       cwd: str | None = None,
                       secret_stdin: str | None = None) -> RunResult:
    """Run an external tool with prompting made impossible.

    secret_stdin: the ONLY data ever written to the child's stdin (used for
    the PowerShell DPAPI stash step). Secrets must never be placed in argv.
    """
    if not argv:
        raise ValueError("empty argv")
    merged_env = dict(os.environ)
    if env:
        merged_env.update(env)

    kwargs: dict = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = creation_flags()
    else:
        kwargs["start_new_session"] = True

    proc = subprocess.Popen(
        argv,
        stdin=subprocess.PIPE if secret_stdin is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=merged_env,
        cwd=cwd,
        **kwargs,
    )

    chunks: list[str] = []
    prompted = threading.Event()

    def _pump() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            chunks.append(line)
            if contains_prompt(line):
                prompted.set()
                kill_tree(proc)
                return

    pump = threading.Thread(target=_pump, daemon=True)
    pump.start()

    if secret_stdin is not None and proc.stdin is not None:
        try:
            proc.stdin.write(secret_stdin)
            proc.stdin.close()
        except (BrokenPipeError, OSError):
            pass

    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_tree(proc)
        proc.wait()
        pump.join(timeout=5)
        _close_stdout(proc, pump)
        raise ToolTimeoutError(
            f"{argv[0]} exceeded {timeout:.0f}s and was killed. "
            + (REMEDIATION if prompted.is_set() else
               "Check network reachability and tool responsiveness.")
        )
    pump.join(timeout=5)
    _close_stdout(proc, pump)
    output = "".join(chunks)

    if prompted.is_set() or contains_prompt(output):
        raise CredentialPromptError(
            f"{argv[0]} attempted an interactive prompt during a backup run.\n"
            f"{REMEDIATION}\n--- tool output ---\n{output[-4000:]}"
        )
    return RunResult(proc.returncode, output)
