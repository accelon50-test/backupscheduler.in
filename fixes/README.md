# Backup Scheduler 5.32 — Backup-Run Credential Fixes

Source-level fixes for the two confirmed 5.32 backup failures reported by the
external Windows test harness (2026-12-30):

| Job type | Harness result | Backup-run failure | Test connection / Discover |
|---|---|---|---|
| Proxmox VE | 17 / 30 (13 FAIL) | `Enter the Proxmox password.` | PASS |
| VMware vSphere | 12 / 20 (8 FAIL) | `Enter the VMware password.` | PASS |
| SAP HANA | 26 / 26 PASS | — (hdbsql CLI test double only) | PASS |

**The published 5.32 EXE and release assets are NOT modified by this change.**
This package is applied to the application backend source
(`vaultis/addon/runtime.py` — not present in this website repository) and
ships in the next build (e.g. 5.33).

---

## 1. Root cause

Test connection and Discover run **in the interactive UI process**; backup
runs execute in a **background child process**. Credentials are only handed
to the interactive path. When the backup child's external tool finds no
usable credential it falls back to prompting:

* **VMware** — `Connect-VIServer -Server … -User …` without a usable
  `-Credential` prompts `Enter the VMware password.`. (A `PSCredential` or
  secure string created in the UI process cannot simply be reused in another
  process: DPAPI/secure strings are user+session scoped.)
* **Proxmox** — the backup path shells out to Windows OpenSSH `ssh`/`scp`
  with password auth. **OpenSSH by design never accepts a password from
  stdin or an environment variable** — it opens the console (or `/dev/tty`)
  and prompts. In a background run that console is hidden, so the prompt is
  invisible and the run fails/hangs. The API token that works for Test
  connection/Discover is simply not an SSH credential.

Verified against the real Proxmox sources (2026-12):

* `POST /nodes/{node}/vzdump` exists; `mode` ∈ snapshot|suspend|stop;
  **`remove` defaults to 1** (auto-prune) — the fix sends `remove=0` and
  deletes the temporary volume explicitly only after every destination has
  a verified copy (`pve-guest-common/src/PVE/VZDump/Common.pm`).
* **The PVE REST API has no backup-download endpoint**
  (`pve-storage/src/PVE/API2/Storage/{Content,Status}.pm` expose
  info/upload/download-url/delete only), so SCP remains the transfer
  channel — it just must never be able to prompt.

## 2. The fix (three layers)

1. **`bsfix/noninteractive.py` — prompting made impossible for every child.**
   stdin = DEVNULL (or an exact secret pipe), child created **detached from
   any console** on Windows (`DETACHED_PROCESS`), output scanned for prompt
   signatures (`Enter the … password`, `password:`, host-key question,
   PowerShell NonInteractive refusal) → immediate `CredentialPromptError`
   with remediation text; hard timeout with process-tree kill.
2. **VMware (`bsfix/vmware_backup.py` + `backup_vmware.ps1`).**
   Password travels parent→child only via a **stdin pipe** into a
   **DPAPI-protected stash file** (never argv). The script rebuilds the
   `PSCredential` *inside the child* (`ConvertTo-SecureString` on the stash,
   same Windows user) and always calls `Connect-VIServer -Credential`.
   Host flags: `-NonInteractive -NoProfile -ExecutionPolicy Bypass -File`.
   Backup mechanics mirror the documented 5.32 behavior (OVA export for
   powered-off VMs via `Export-VApp`; temporary snapshot + `Copy-HardDisk`
   for running VMs, snapshot removed in `finally`; optional ZIP).
3. **Proxmox (`bsfix/proxmox_api.py`, `ssh_transfer.py`, `proxmox_backup.py`).**
   vzdump orchestration uses the **same API token** as Test connection
   (`Authorization: PVEAPIToken=user@realm!token=secret`), `remove=0`.
   Transfers use **key-based OpenSSH** with
   `-o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new`
   — BatchMode disables all prompting; an unauthorized key fails fast with
   `Permission denied (publickey)` instead of `Enter the Proxmox password.`.
   Archive (+ `.log`/`.notes`) downloaded to every destination, size-verified
   against the storage content list; the temporary volume is DELETEd **only
   after all destinations succeed**, otherwise kept for retry.

## 3. One-time Proxmox key setup (per node, per run-as account)

Backup runs can no longer prompt, so the node must trust a key once:

```python
from fixes.bsfix import ssh_transfer, credstash

pub = ssh_transfer.generate_keypair(r"C:\ProgramData\BackupScheduler\keys\pve_id")
# ONE-TIME, from the UI with a visible console (setup is interactive by design):
ssh_transfer.install_public_key_interactive("root", "pve-node", pub)
# Store the private key DPAPI-encrypted at rest:
credstash.store_key_encrypted(open(key_path, "rb").read(), key_store_path)
```

Alternatively paste the `.pub` line into `~/.ssh/authorized_keys` on the node
manually. After this, every scheduled/manual run is fully non-interactive.

## 4. Integrating into `vaultis/addon/runtime.py`

1. Copy `bsfix/` into the backend package (rename as desired; fix imports).
2. **VMware backup path:** replace the current `Connect-VIServer` child
   invocation with `vmware_backup.run_backup(job)`. Keep Test connection /
   Discover as they are (they already pass). Reconcile the reference backup
   mechanics in `backup_vmware.ps1` with the existing engine; the credential
   handoff + `-NonInteractive` guarantees must be kept verbatim.
3. **Proxmox backup path:** replace the ssh/scp-with-password invocation with
   `proxmox_backup.run_backup(job, destinations)`. Add the one-time key setup
   to the connection wizard. Keep API-based Test connection / Discover.
4. **Run-as accounts:** DPAPI stash/keys decrypt only under the Windows
   account that created them. If jobs run under a different account than the
   UI, create the stash/key material in the job process under that account.
5. **PowerCLI host:** PowerCLI 13.x is installed per PowerShell host. Set
   `VMwareJob.powershell` to the host where PowerCLI 13.5.2 is installed
   (`powershell.exe` 5.1 or `pwsh` 7) — a mismatch produces a different,
   equally confusing failure.
6. Route **every** external tool in backup runs (robocopy, hdbsql, pg_dump,
   mysqldump, mongodump, …) through `noninteractive.run_noninteractive` so
   this class of bug cannot regress.

## 5. Verification

Unit/contract tests (run on any OS; 33 tests):

```
python3 -m unittest discover -s fixes/tests -t . -v
```

Covers: the exact 5.32 prompt strings are fatal; stdin is DEVNULL; secrets
never in argv; `-NonInteractive`/`BatchMode=yes` always present; `remove=0`;
token header format; cleanup only after all destinations succeed; failed
transfer keeps the temporary volume; hung tools are killed at timeout.

Re-run on the Windows harness after integration (the previously failing
cases): Proxmox TJ-09 backup runs (13 FAIL) and VMware TJ-08 backup runs
(8 FAIL) must pass with **stdin closed and no console**. Add that
no-console condition to the harness for every job type — the current harness
passes Test/Discover because they run interactively.

## 6. SAP HANA — remaining gap (not a code defect)

26/26 against an `hdbsql` CLI test double proves orchestration only. Real
compatibility stays **UNVERIFIED** until the same job runs against a real
HANA (e.g. SAP HANA Express Edition in Docker/WSL or a tenant DB): verify
`BACKUP DATA` syntax, tenant vs full-system selection, and collection from
the server backup folder. No fix in this package can substitute for that.

## 7. Rebuild & release (Windows build machine)

1. Apply the integration above in the backend repo.
2. Rebuild the installer (PyInstaller/Inno per existing pipeline), bump to
   5.33, run the full harness (all 9 job types, stdin closed).
3. Publish new release assets; update `version.json`/`README.md` hashes in
   this website repo **in the same change** as the release.
4. The 5.32 assets remain untouched until then.
