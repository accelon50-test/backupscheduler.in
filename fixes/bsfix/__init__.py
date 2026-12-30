"""bsfix — drop-in fixes for Backup Scheduler 5.32 backup-run failures.

Fixes the two confirmed 5.32 defects where backup runs fail with an interactive
password prompt while Test connection / Discover succeed:

  * VMware vSphere : "Enter the VMware password."   (PowerCLI Connect-VIServer)
  * Proxmox VE     : "Enter the Proxmox password."  (Windows OpenSSH ssh/scp)

Root cause: credentials are only handed to the interactive UI path; the
background backup path lets the external tool fall back to prompting on a
hidden console. See fixes/README.md.

Modules:
  noninteractive  — child-process runner that makes prompting impossible
  credstash       — DPAPI-protected secret handoff to PowerShell children
  dpapi           — Windows DPAPI protect/unprotect via ctypes (no pywin32)
  ssh_transfer    — BatchMode OpenSSH argv builders + one-time key setup
  proxmox_api     — PVE REST client (token auth, vzdump, task, content)
  proxmox_backup  — Proxmox backup orchestration (API + key-based SCP)
  vmware_backup   — VMware backup orchestration (PowerCLI, -NonInteractive)
  backup_vmware.ps1 — the PowerShell backup script (reference implementation)
"""

__version__ = "1.0.0"
