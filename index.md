# Backup Scheduler

[Canonical homepage](https://backupscheduler.in/) · [About](https://backupscheduler.in/about.html) · [Contact](https://backupscheduler.in/about.html#contact) · [Licensing](https://backupscheduler.in/licensing.html) · [General terms](https://backupscheduler.in/terms.html)

Windows backup & recovery

## Windows Server, VM & Database Backups That Verify Themselves

One console for files, Hyper-V and VMware vSphere VMs, Proxmox VE, SQL Server, SAP HANA, PostgreSQL, MySQL/MariaDB and MongoDB. Schedule, run and verify every backup to local disks, authenticated NAS shares, AWS S3 or Azure Blob — and see exactly what happened, every time.

[Download free trial](https://github.com/accelon50-test/backupscheduler.in/releases/latest/download/BackupScheduler_Setup.exe) [See how it works](https://backupscheduler.in/#how)

**15-day evaluation** · starts on first launch · no licence key or account required

**Windows Server**
2016 · 2019 · 2022 · 2025

**Virtualization**
Hyper-V · VMware vSphere · Proxmox VE

**Databases**
SQL Server · SAP HANA · PostgreSQL · MySQL · MongoDB

**Cloud & NAS**
SMB · AWS S3 · Azure Blob

### Download Backup Scheduler 5.29

Windows installer (64-bit). Installs to **C:\Program Files\Backup Scheduler**, adds a **Desktop icon** and a Start Menu shortcut, and registers in Apps & features. On Windows Server 2016 / 2019, setup installs the Microsoft Edge WebView2 Runtime automatically when needed (internet connection required during setup). The ZIP contains the **same setup EXE** plus a README. The **15-day evaluation starts the first time you launch the app** — no account, no licence key, no internet connection required.

[Download installer (.exe, 42.2 MB)](https://github.com/accelon50-test/backupscheduler.in/releases/latest/download/BackupScheduler_Setup.exe) [Download ZIP (41.8 MB)](https://github.com/accelon50-test/backupscheduler.in/releases/latest/download/BackupScheduler_Setup.zip)

Installer SHA-256 `13B9BE1D2AE9F01501FADEAE75E81201EAD654CE038B4E207EB67B9860CE3F57`

ZIP SHA-256 `82ABE7A8A03D5C8386FDE0E62E30C41AB5CDDEF83EBAA4C6704A5F317DD3EFA8` · Need a key? [Request a licence](https://backupscheduler.in/licensing.html#request)

**Windows 10/11 · Server 2016–2025** — 64-bit, 4 GB RAM, administrator rights to install

**Install in under a minute** — Run the setup wizard, then sign in with admin / admin

**Activate whenever you are ready** — Load a signed key file offline; evaluation keeps working for 15 days

Everything in one console

## Protect every workload, not just files

Backup Scheduler keeps the proven Windows copy engine and adds the visibility, storage options and controls a modern IT team expects.

### Files & folders

Full or incremental copies with mirror and ZIP options, retention and per-job schedules.

- Robocopy-based engine
- Include / exclude rules
- Run now or on schedule
- Open destinations in Explorer

### Hyper-V virtual machines

Export running or stopped VMs to a repository without disrupting production workloads.

- Host-level protection
- Multiple VMs per job
- Consistent exports

### SQL Server databases

Back up all non-system databases or selected databases with optional SQL authentication, run-as account and retention.

- All non-system or selected databases
- Online-only, per-DB subfolders, Copy Only, verify
- Shared local temporary folder, encrypted credentials

### VMware vSphere VMs

Protect VMs on vCenter or standalone ESXi through VMware PowerCLI. Powered-off VMs are exported as OVA files; running VMs are copied from their datastore using a temporary snapshot.

- Enterprise or Enterprise Pro edition
- Test connection and discover VMs
- Multiple VMs per job, optional ZIP

### Proxmox VE VMs & containers

Create vzdump backups through the Proxmox VE API in directory storage, download them over SSH/SCP, then remove the temporary volume only after every destination has succeeded.

- Enterprise or Enterprise Pro edition
- QEMU VMs and LXC containers
- Password or API token; snapshot, suspend or stop mode

### SAP HANA

Run BACKUP DATA with hdbsql for one tenant database or the full system, then collect the backup files from the server folder and publish them to every destination.

- Tenant database or full system backups
- Server folder plus optional local/mounted path
- Dated snapshots with "Keep last N"

### PostgreSQL

Dump selected databases or every user database with pg_dump in PostgreSQL custom format, then store each dated snapshot at every destination.

- psql test connection and database discovery
- Selected or all user databases
- Password passed through the environment, never arguments

### MySQL & MariaDB

Create consistent logical backups with mysqldump or mariadb-dump for selected databases or all user databases on the server.

- Routines, triggers, events and hex-blob
- Single transaction and quick options
- Encrypted credentials in a temporary option file

### MongoDB

Back up selected databases or all user databases with mongodump, with test connection and discovery through mongosh.

- Optional authentication database
- Password supplied via a temporary config file
- Each database dumped to its own dated folder

### Scheduling that fits

Interval or weekly schedules, separate full-backup days, pause/resume and next-run previews.

- Per-job schedules
- Full backup cadence
- Manual runs anytime

### Run history & verification

Every execution records duration, data written, file count, trigger and the exact result.

- Success / failure detail
- Retry failed runs
- Searchable history
- Live progress percentage
- Double-click full logs

### Alerts that reach people

Route start, success and failure notifications to email (SMTP) and WhatsApp Cloud API.

- Event-based routing
- Delivery log
- Test send

### Settings backup & restore

Export jobs, schedules, storage and alert settings to a file, then restore them after a reinstall.

- Portable JSON backup
- Optional credentials
- Restore on another PC

Storage targets

## Local, NAS or cloud — with real credentials

Add a destination once, test it, attach it to jobs and reuse it. NAS passwords and cloud secret keys are encrypted with Windows DPAPI on the machine.

LOCAL

### Local & network folders

Fast repositories on a local disk, USB drive or mapped share. Capacity and free space appear on the card.

NAS / SMB

### Authenticated NAS shares

UNC path, username, domain and password. The console authenticates with `net use` before each backup and leaves your sessions alone.

AWS S3

### AWS S3 buckets

Bucket, region, access key ID and secret key, optional prefix and S3-compatible endpoint. Signed uploads, no extra SDK.

AZURE

### Azure Blob containers

Storage account, container and access key or SAS token, optional prefix and endpoint. Uploads use the Azure REST API.

Activity logs

## Know who changed what

Sign-ins, job edits, storage changes, backup starts and finishes — every action is recorded with the user, time and outcome. Administrators can clear the log; read-only users can only read it.

**Searchable audit trail** — Filter by user, action or detail.

**Role-aware** — Administrators change data; read-only accounts inspect it.

**Cloud upload events** — See which target received which job and when.

Illustrative log: 10:49 AM · Storage added · AWS backups (s3://company-backups) · **Success**

Illustrative log: 10:46 AM · Backup succeeded · Finance share · **Success**

Illustrative log: 10:45 AM · NAS authentication · \\NAS01\Backups · **Info**

Illustrative log: 10:44 AM · Job updated · SQL ERP database · **Info**

Illustrative log: 10:40 AM · Signed in · admin · **Success**

Illustrative log: 09:58 AM · Backup failed · Design archive (path offline) · **Warning**

How it works

## From install to first verified backup

A local console runs on the Windows machine you protect. It opens in Chrome as an app window and never exposes a public port.

### Install and sign in

Run the installer, open the console, sign in with the administrator account and change the password.

### Add storage

Choose local, NAS, AWS or Azure, enter the credentials and use Test connection before attaching it.

### Create a job

Pick the workload, source, destination and schedule. Hyper-V, VMware, Proxmox and database jobs ask for the connection details and include Test connection and Discover buttons where supported.

### Run and verify

Run once, then check Run History and Activity Logs. Alerts can notify you on success or failure.

### Offline, machine-bound licensing

The app verifies a signed key locally — no licence server has to stay online. Each key is bound to one Machine ID and an expiry date.

### Your data stays yours

Backups go directly to the storage you choose. The console has no telemetry and does not route backup data through us.

### Runs on the machine you protect

No agent cloud, no inbound firewall rule. The console binds to `127.0.0.1` and opens Chrome locally.

Editions

## Start with evaluation, scale when you need

Standard covers files, Hyper-V, SQL Server and every supported database engine. Enterprise adds VMware vSphere and Proxmox VE. Evaluation unlocks every feature free for 15 days.

Evaluation

Free / 15 days

Try every feature on one machine.

- All backup types including VMware & Proxmox
- All storage targets
- Activity logs
- Email & WhatsApp alerts

[How it works](https://backupscheduler.in/licensing.html)

Standard

₹999

For small teams protecting files, Hyper-V and databases.

- Files, Hyper-V & SQL Server
- SAP HANA, PostgreSQL, MySQL/MariaDB & MongoDB
- Up to 50 jobs · 10 TB protected
- 1 Machine ID · Email support

[Request a licence](https://backupscheduler.in/licensing.html#request)

MOST POPULAR Enterprise

₹1,999

Adds virtual machine protection for production estates.

- Everything in Standard
- VMware vSphere VMs (PowerCLI)
- Proxmox VE VMs & containers
- Up to 250 jobs · 50 TB · Priority support

[Request a licence](https://backupscheduler.in/licensing.html#request)

Enterprise Pro

Contact us

For larger deployments and procurement.

- Everything in Enterprise
- Custom pricing & terms
- Up to 250 jobs · 50 TB protected
- Priority support

[Contact sales](https://backupscheduler.in/licensing.html#request)

Prices are in Indian Rupees (INR). Standard includes files, Hyper-V, SQL Server and all database engines; VMware vSphere and Proxmox VE require Enterprise or Enterprise Pro. Enterprise Pro pricing and terms are provided on request.

## Ready to see your backups clearly?

Install the console, add your first storage target and run a verified backup in minutes.

[Download free trial](https://github.com/accelon50-test/backupscheduler.in/releases/latest/download/BackupScheduler_Setup.exe) [Request a licence](https://backupscheduler.in/licensing.html#request)
