# Application Testing Report — Backup Scheduler 5.32

| Field | Value |
|---|---|
| **Application** | Backup Scheduler (Windows desktop/server console) |
| **Version under test** | 5.32 (released 2026-12-29) |
| **Report date** | 2026-12-29 · **updated 2026-12-30** with external harness results |
| **Report status** | **Static verification + partial functional results (external harness) + fix package** |
| **EXE modified?** | **No** — release asset untouched; no code, installer, or manifest changes made |
| **Job types executed** | **3 of 9** via the user's external Windows harness (simulators/test doubles — see §8); 6 remain not executed here |

---

## 1. Execution blocker (read this first)

You asked me to create test jobs and check whether every job type works. **I could not execute the application in this environment**, so no job type can honestly be marked Pass or Fail.

Reasons:

1. This workspace is a **Linux sandbox** containing only the product **website** source (`index.html`, `app.js`, `request.php`, docs). It does **not** contain `BackupScheduler.exe` or the backend source.
2. The installer lives on GitHub Releases (`v5.32`) and is a **64-bit Windows Inno Setup installer** requiring Windows, WebView2, and live workload endpoints (Hyper-V host, vCenter, Proxmox, SQL Server, SAP HANA, PostgreSQL, MySQL/MariaDB, MongoDB).
3. There is **no Windows runtime, no Wine, and no hypervisor/database server** available here. Downloading the 44 MB installer alone would not make it runnable.

**Therefore: no job type was executed in this sandbox.** No results have been fabricated. Sections 4–6 give the complete, ready-to-run test job definitions.

**Update 2026-12-30:** the user ran an external Windows test harness against the 5.32 EXE and supplied results for **SAP HANA, Proxmox VE, and VMware vSphere** (with simulators/test doubles, not real backends). Those results are recorded in **§8**, the matrix in §5 is updated accordingly, and a source-level **fix package** for the two confirmed backup-run defects ships in [`fixes/`](fixes/README.md). The other six job types remain `NOT EXECUTED`.

---

## 2. Verification that the EXE was not changed

Static checks were performed against the GitHub Releases API and the local manifest. Nothing was uploaded, overwritten, or rebuilt.

| Artifact | Source | Size (bytes) | SHA-256 (GitHub API digest) | Matches local manifest/docs? |
|---|---|---:|---|---|
| `BackupScheduler_Setup.exe` | `v5.32` release asset `963266151` | 44,290,017 | `c9604c2b2ef6290af5ad2705657ce5a00bb57d23d9c5ae641b37e06ec69274dc` | **Yes** — `version.json` and `README.md` |
| `BackupScheduler_Setup.zip` | `v5.32` release asset `963266152` | 43,790,411 | `e90f6260667fb20e9f972bc738e65506551c7979a98c9b9685859da2f185e1b2` | **Yes** — `README.md` |

Additional static checks:

| # | Check | Result |
|---|---|---|
| S-01 | Release tag `v5.32` published 2026-12-29T06:24:19Z; manifest `version.json` declares `5.32` published 2026-12-29 | **PASS** |
| S-02 | Manifest `url` points to the `v5.32` `BackupScheduler_Setup.exe` release asset | **PASS** |
| S-03 | Manifest `size` (44,290,017) equals release asset size | **PASS** |
| S-04 | Manifest `sha256` equals release asset API digest | **PASS** |
| S-05 | `README.md` ZIP hash equals release ZIP API digest | **PASS** |
| S-06 | Update manifest requires `sha256` + `size` verification before setup starts (documented behavior) | **PASS (documentation)** |
| S-07 | Code signature of `BackupScheduler.exe` / installer | **NOT CHECKED** — requires downloading and inspecting the Windows binary on a Windows host |

> **Note on code signing:** the earlier certificate thread is still relevant here. No CA-issued OV/EV certificate is loaded on this machine, so signing status could not be verified. The only certificate produced in this workspace was a self-signed test PFX (`certs/secureinfra-code-signing.pfx`), which was **not** applied to any EXE.

---

## 3. Job type inventory (from product documentation)

Nine job types are documented. Editions and prerequisites come from `index.md`, `agent-data.json`, `documentation.html`, and `licensing.html`.

| ID | Job type | Engine / method (documented) | Edition required | External prerequisite |
|---|---|---|---|---|
| JT-01 | Files & folders | Robocopy-based; full/incremental, mirror, ZIP | Evaluation / Standard+ | Source & destination folders |
| JT-02 | Hyper-V virtual machines | Host-level VM export | Evaluation / Standard+ | Windows Hyper-V host, VMs |
| JT-03 | SQL Server databases | `BACKUP DATABASE`, optional SQL auth, Copy Only, verify | Evaluation / Standard+ | SQL Server instance |
| JT-04 | SAP HANA | `BACKUP DATA` via `hdbsql`, collect files from server folder | Evaluation / Standard+ | SAP HANA server, `hdbsql` |
| JT-05 | PostgreSQL | `pg_dump` custom format | Evaluation / Standard+ | PostgreSQL server, `pg_dump`, `psql` |
| JT-06 | MySQL & MariaDB | `mysqldump` / `mariadb-dump` | Evaluation / Standard+ | MySQL/MariaDB server, client tools |
| JT-07 | MongoDB | `mongodump`, discovery via `mongosh` | Evaluation / Standard+ | MongoDB server, `mongodump`, `mongosh` |
| JT-08 | VMware vSphere VMs | VMware PowerCLI; OVA for powered-off, snapshot copy for running | **Enterprise / Enterprise Pro** (Evaluation unlocks all) | vCenter or ESXi, PowerCLI |
| JT-09 | Proxmox VE VMs & containers | `vzdump` via Proxmox API, download over SSH/SCP | **Enterprise / Enterprise Pro** (Evaluation unlocks all) | Proxmox VE node, API token / SSH |

Storage targets (shared across all job types): local/network folder, authenticated NAS/SMB, AWS S3, Azure Blob.

---

## 4. Test jobs to create (ready to run on a Windows host)

Each test job below is designed to be created in the console via **Jobs → New job → select workload**, run manually with **Run now**, and verified in **Run History** (double-click a run for the full log).

**Common setup for all jobs**
1. Install `BackupScheduler_Setup.exe` (SHA-256 check above) on a Windows test machine.
2. Launch the app — the **15-day Evaluation** starts on first launch and unlocks **all** job types and storage targets (no key needed).
3. Add a **Local folder** destination first, e.g. `C:\BSTest\Dest`, and click **Test connection**.
4. Use a short manual schedule (no recurring schedule needed) and trigger each job with **Run now**.
5. Confirm the run shows **Success** in Run History, with non-zero duration, data written, and file count, and that the expected backup artifact exists at the destination.

### TJ-01 — Files & folders
- **Setup:** create `C:\BSTest\Src` with a few sample files and a subfolder.
- **Steps:** New job → *Files & folders* → source `C:\BSTest\Src`, destination `C:\BSTest\Dest` → options: full + mirror, one include/exclude rule → **Run now**.
- **Expected:** files copied under the dated destination folder; log shows files copied and bytes; exclude rule honored; clicking the row's folder icon opens `C:\BSTest\Dest` in Explorer.
- **Also verify:** incremental second run copies only changed/new files.

### TJ-02 — Hyper-V virtual machines
- **Setup:** Hyper-V host with at least one stopped VM (and one running VM if available).
- **Steps:** New job → *Hyper-V* → connection details → **Test connection / Discover** → select VM → destination → **Run now**.
- **Expected:** export completes without disrupting the running VM; export files appear at destination; run history shows Success.

### TJ-03 — SQL Server databases
- **Setup:** SQL Server instance with a non-system test DB containing a test table.
- **Steps:** New job → *SQL Server* → server, SQL auth, run-as account if used → **Test connection / Discover** → select the test DB → enable Copy Only / verify → **Run now**.
- **Expected:** `.bak` written to per-DB subfolder; restore-header/verify succeeds; system DBs excluded when "all non-system" is selected.

### TJ-04 — SAP HANA
- **Setup:** HANA instance with `hdbsql` available and a tenant DB.
- **Steps:** New job → *SAP HANA* → connection + server backup folder → choose tenant or full system → dated snapshot, "Keep last N" → **Run now**.
- **Expected:** `BACKUP DATA` completes; backup files collected from the server folder to every destination; retention rule applied.

### TJ-05 — PostgreSQL
- **Setup:** PostgreSQL server with a test database; `pg_dump` and `psql` installed.
- **Steps:** New job → *PostgreSQL* → **Test connection / Discover** → select test DB → **Run now**.
- **Expected:** custom-format dump produced and stored in a dated snapshot; password passed via environment, not CLI arguments (check full log).

### TJ-06 — MySQL & MariaDB
- **Setup:** MySQL or MariaDB server with a test DB containing a routine, trigger, and event.
- **Steps:** New job → *MySQL & MariaDB* → connection → select test DB → enable routines/triggers/events, single-transaction, quick, hex-blob → **Run now**.
- **Expected:** consistent dump containing routine/trigger/event definitions; credentials supplied via temporary option file, not CLI arguments.

### TJ-07 — MongoDB
- **Setup:** MongoDB server with a test DB; `mongodump` and `mongosh` installed.
- **Steps:** New job → *MongoDB* → connection, optional auth DB → **Test connection / Discover** → select test DB → **Run now**.
- **Expected:** each database dumped to its own dated folder; password supplied via temporary config file; full log shows Success.

### TJ-08 — VMware vSphere VMs
- **Setup:** vCenter or standalone ESXi with one powered-off VM and (ideally) one running VM; VMware PowerCLI installed.
- **Steps:** New job → *VMware vSphere* → vCenter/ESXi connection → **Test connection / Discover VMs** → select VMs → optional ZIP → **Run now**.
- **Expected:** powered-off VM exported as OVA; running VM copied using a temporary snapshot that is removed afterward; destination contains artifacts.

### TJ-09 — Proxmox VE VMs & containers
- **Setup:** Proxmox VE node with one QEMU VM and one LXC container; API token or credentials + SSH/SCP access.
- **Steps:** New job → *Proxmox VE* → API endpoint/token, SSH details → **Discover** → select VM + container → choose snapshot / suspend / stop mode → **Run now**.
- **Expected:** `vzdump` archives created in directory storage, downloaded to every destination, temporary volume removed only after all destinations succeed.

### Storage target tests (run once each, then attach to TJ-01)
| ID | Target | Steps | Expected |
|---|---|---|---|
| ST-01 | Local / network folder | Add destination, Test connection, run TJ-01 | Success; capacity/free space shown |
| ST-02 | Authenticated NAS/SMB | Add UNC + credentials, Test connection, run TJ-01 | `net use` authenticates before backup; existing sessions untouched |
| ST-03 | AWS S3 (or S3-compatible) | Bucket, region, keys, optional prefix, Test connection, run TJ-01 | Signed upload succeeds; object present with prefix |
| ST-04 | Azure Blob | Account, container, key/SAS, optional prefix, Test connection, run TJ-01 | Upload succeeds; blob present |

### 5.32 regression checks (from release notes)
| ID | Check | Expected |
|---|---|---|
| R-01 | Update from inside the app while the old `BackupScheduler.exe` is running | No `"DeleteFile failed; code 5. Access is denied"`; update completes |
| R-02 | Click folder icon on a job row (including a job that has never run) | Destination opens in Explorer in front; missing folder is created; no popup / "open with" chooser |
| R-03 | Browse buttons on local console | Native Windows Explorer folder chooser with nav pane, address bar, New folder |
| R-04 | Live update download | Percentage, progress bar, downloaded/total size, speed, then SHA-256 verification |

---

## 5. Result matrix — all job types

**Status key:** `PASS` / `FAIL` / `BLOCKED` / `NOT EXECUTED`

| ID | Job type | Created test job? | Executed? | Result | Run log / artifact evidence |
|---|---|---|---|---|---|
| TJ-01 | Files & folders | No | No | **NOT EXECUTED** | — |
| TJ-02 | Hyper-V VMs | No | No | **NOT EXECUTED** | — |
| TJ-03 | SQL Server | No | No | **NOT EXECUTED** | — |
| TJ-04 | SAP HANA | Yes (harness) | Yes — `hdbsql` **test double** | **26/26 PASS** (orchestration) · real-HANA compatibility **UNVERIFIED** | §8, user harness 2026-12-30 |
| TJ-05 | PostgreSQL | No | No | **NOT EXECUTED** | — |
| TJ-06 | MySQL / MariaDB | No | No | **NOT EXECUTED** | — |
| TJ-07 | MongoDB | No | No | **NOT EXECUTED** | — |
| TJ-08 | VMware vSphere | Yes (harness) | Yes — PowerCLI 13.5.2 vs WSL **vcsim** (test/discover); CLI shim (backup) | **FAIL — 12/20 (8 FAIL)**: backup runs die at `Enter the VMware password.`; connection test + discovery PASS | §8; fix in `fixes/bsfix/vmware_backup.py` |
| TJ-09 | Proxmox VE | Yes (harness) | Yes — **API simulator** + real Windows OpenSSH/scp | **FAIL — 17/30 (13 FAIL)**: backup runs die at `Enter the Proxmox password.`; connection test + discovery PASS | §8; fix in `fixes/bsfix/proxmox_backup.py` |
| ST-01…04 | Storage targets | No | No | **NOT EXECUTED** | — |
| R-01…04 | 5.32 regressions | No | No | **NOT EXECUTED** | — |

---

## 6. How to complete the functional testing on Windows

1. Download the installer from `https://github.com/accelon50-test/backupscheduler.in/releases/download/v5.32/BackupScheduler_Setup.exe` (unchanged).
2. Verify it **before** running:
   ```powershell
   (Get-FileHash .\BackupScheduler_Setup.exe -Algorithm SHA256).Hash
   # Expected: C9604C2B2EF6290AF5AD2705657CE5A00BB57D23D9C5AE641B37E06EC69274DC
   ```
3. Install and launch; evaluation unlocks all nine job types for 15 days.
4. Work through **TJ-01 → TJ-09**, **ST-01 → ST-04**, and **R-01 → R-04** above. For each: note the Run ID, duration, bytes, file count, and full log excerpt.
5. Update the Section 5 matrix with actual `PASS` / `FAIL` / `BLOCKED` values and evidence, and share the results here — I can then turn them into a final signed-off test report.

---

## 7. Summary / sign-off

- **Static integrity:** all published hashes, sizes, version numbers, and release metadata are consistent (**7 PASS**, 1 not checked due to missing Windows binary).
- **EXE integrity:** **untouched** — no release asset, installer, or manifest was modified.
- **Functional verification (updated 2026-12-30):** 3 of 9 job types exercised by the user's external Windows harness against simulators/test doubles (§8). **Two confirmed 5.32 defects** (VMware and Proxmox backup runs fail on hidden credential prompts) and **one verification gap** (SAP HANA tested only against a CLI double). Source-level fixes with 33 passing unit/contract tests ship in [`fixes/`](fixes/README.md); they take effect in the **next build** — the 5.32 EXE itself is unchanged. The remaining 6 job types, storage targets, and regression checks are **NOT EXECUTED**, pending a run on a Windows host with the live services listed in Section 3.

Prepared by: Arena.ai Agent Mode · 2026-12-29, updated 2026-12-30

---

## 8. Functional results received — external Windows harness (2026-12-30)

Results supplied by the user from their own Windows test harness running against the published 5.32 EXE. **Caveat: no real HANA, Proxmox, or vCenter/ESXi backends were used** — simulators and test doubles stand in, so passes prove orchestration, not real-backend compatibility.

| Job type | Result | Real backend? | Verdict |
|---|---|---|---|
| SAP HANA | **26 / 26 PASS** | ❌ No — only an `hdbsql` CLI test double | ⚠️ Orchestration logic passes; real HANA compatibility unverified |
| Proxmox VE | **17 / 30 (13 FAIL)** | ❌ No real Proxmox — API simulator + real Windows OpenSSH/scp | ❌ Backup runs fail in 5.32 (`Enter the Proxmox password.` / token-secret equivalent), though test connection and VM discovery pass |
| VMware | **12 / 20 (8 FAIL)** | ❌ No real vCenter/ESXi — real PowerCLI 13.5.2 against WSL vcsim for test/discovery; CLI shim for backup | ❌ Backup runs fail in 5.32 (`Enter the VMware password.`), though real PowerCLI connection test and discovery work |

### 8.1 Root cause (both failures)

Test connection / Discover run in the **interactive UI process**; backup runs run in a **background child** that never receives usable credentials, so the external tool falls back to prompting on a hidden console:

- **VMware:** `Connect-VIServer` called without a usable `-Credential` in the child (secure strings/`PSCredential` are user+session scoped and don't survive a naive cross-process handoff).
- **Proxmox:** backup transfers use OpenSSH `ssh`/`scp` with password auth — **OpenSSH cannot accept a password from stdin/env by design**; it always opens the console/`/dev/tty`. The working API token is not an SSH credential.

### 8.2 Fix package (this branch, `fixes/`)

Source-level fixes ready to apply to the backend (`vaultis/addon/runtime.py`, not in this website repo) — see [`fixes/README.md`](fixes/README.md):

- `bsfix/noninteractive.py` — every backup child: stdin=DEVNULL, **no console** (`DETACHED_PROCESS`), prompt-signature detection → immediate descriptive error, hard timeout + tree kill.
- **VMware:** `bsfix/vmware_backup.py` + `backup_vmware.ps1` — password via stdin pipe → DPAPI stash → `PSCredential` rebuilt **inside** the child → `Connect-VIServer -Credential`; host runs `-NonInteractive -NoProfile`.
- **Proxmox:** `bsfix/proxmox_api.py` + `ssh_transfer.py` + `proxmox_backup.py` — vzdump via the same API token (`remove=0`, verified against real `pve-guest-common` schema), transfers via **key-based SSH with `BatchMode=yes`** (prompting impossible; the PVE API has **no backup-download endpoint**, verified against `pve-storage` sources), size-verified copies to all destinations, temporary volume deleted **only after all succeed**.
- **33 unit/contract tests pass** (`python3 -m unittest discover -s fixes/tests -t .`), including regression tests for the exact prompt strings above.

### 8.3 What remains open

1. Apply the fixes in the backend repo, rebuild (e.g. 5.33) on a Windows build machine, re-run the harness with **stdin closed / no console** — the 13 Proxmox + 8 VMware failing cases must pass.
2. SAP HANA: run against real HANA (e.g. HANA Express in Docker/WSL) to close the compatibility gap.
3. Execute the remaining 6 job types (TJ-01/02/03/05/06/07), storage targets, and 5.32 regression checks per §4.
