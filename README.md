# Backup Scheduler — product website

Static, self-contained site (no build step, no external fonts, scripts or CDNs).

## Pages

| File | Purpose |
|---|---|
| `index.html` | Landing page: features, storage targets, download, how it works, editions |
| `about.html` | About us, values, team and contact details |
| `licensing.html` | Licensing model, editions, activation steps, FAQ and licence request form |
| `styles.css` | Shared dark theme and responsive layout |
| `app.js` | Mobile navigation, footer year, active link, licence request mailto |
| GitHub Releases (`v5.25`) | `BackupScheduler_Setup.exe` and `BackupScheduler_Setup.zip` served by the download buttons and in-app updater |

## Download package

The installer and ZIP are published as assets on
[GitHub Releases](https://github.com/accelon50-test/backupscheduler.in/releases).
The buttons in `index.html` use the stable `releases/latest/download/` URLs, so
they keep working when a newer release replaces the assets. The installer
installs to `C:\Program Files\Backup Scheduler`, creates a **Desktop icon** and
a Start Menu shortcut, adds a "Backup Scheduler" entry in Apps & features, and
offers to launch the app when setup finishes.

`BackupScheduler_Setup.zip` contains the **same** installer at the top level
(no subfolder), so the EXE inside the ZIP is byte-for-byte identical:

```
BackupScheduler_Setup.exe
README.txt
```

Cloudflare Workers Static Assets limits each file to 25 MiB, so the 42–44 MB
installers are kept out of the static deployment (`downloads/` is listed in
`.gitignore` and `.assetsignore`) and hosted on GitHub Releases instead.

When you rebuild the application, rebuild the installer and refresh both
release assets:

```powershell
# 1. rebuild the app EXE, then compile the installer
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" BackupScheduler_Setup.iss

# 2. stage canonical asset names (no version suffix)
$stage = Join-Path $env:TEMP "bs-release"
New-Item -ItemType Directory -Force -Path $stage | Out-Null
Copy-Item .\BackupScheduler_Setup_5.25.exe "$stage\BackupScheduler_Setup.exe" -Force
Copy-Item .\README.txt "$stage\README.txt" -Force
Compress-Archive -Path "$stage\BackupScheduler_Setup.exe", "$stage\README.txt" `
  -DestinationPath "$stage\BackupScheduler_Setup.zip" -Force

# 3. create or refresh the GitHub release assets
gh release create v5.25 "$stage\BackupScheduler_Setup.exe" "$stage\BackupScheduler_Setup.zip" `
  --repo accelon50-test/backupscheduler.in --title "Backup Scheduler 5.25"
# For an existing release:
gh release upload v5.25 "$stage\BackupScheduler_Setup.exe" "$stage\BackupScheduler_Setup.zip" `
  --repo accelon50-test/backupscheduler.in --clobber

# 4. update the sizes and SHA-256 values shown on index.html and version.json
Get-FileHash "$stage\BackupScheduler_Setup.exe" -Algorithm SHA256
Get-FileHash "$stage\BackupScheduler_Setup.zip" -Algorithm SHA256
```

Current installer: 42.1 MB, SHA-256
`302D759C23C0FBF52A52EBD965368AE3F7A637D235879B9B64DEBC41558EC2AB`.
ZIP: 41.6 MB, SHA-256
`170A6002DCEE30C98F048B3D0E017CB84F5C722B130379C9810C5C9B8B0639E9`.

## In-app updates

`version.json` is the update manifest read by **Check for updates** in the app.
It is served with the website at `https://backupscheduler.in/version.json`:

```json
{
  "version": "5.25",
  "url": "https://github.com/accelon50-test/backupscheduler.in/releases/download/v5.25/BackupScheduler_Setup.exe",
  "sha256": "302D759C23C0FBF52A52EBD965368AE3F7A637D235879B9B64DEBC41558EC2AB",
  "size": 44155328,
  "published": "2026-12-27",
  "notes": ["Backup Scheduler 5.25 is the current release."]
}
```

- `version` is compared numerically with the installed version.
- `url` may be relative to `version.json` or an absolute HTTPS URL. The release
  URL used above lets the installer download from GitHub Releases while the
  manifest stays on `backupscheduler.in`.
- `sha256` and `size` are mandatory; the app verifies both before starting setup.
- `notes` is optional and is displayed on the License page when an update is available.
- The production manifest URL is `https://backupscheduler.in/version.json`.
  `DEFAULT_UPDATE_URL` in `vaultis/addon/runtime.py` points there, and the
  updater falls back to the Cloudflare Worker and GitHub Pages copies of the
  same manifest if the custom domain cannot be reached. An administrator can
  still save a different URL from **License → Software updates → Update source**,
  or set the `BACKUP_SCHEDULER_UPDATE_URL` environment variable.

After publishing a new installer, update `version.json` in the same commit so
clients see the new release. The update is downloaded to the Windows temp folder,
SHA-256 verified, and then started with elevation; the app closes while Inno
Setup installs the new build.

## 15-day evaluation on first install

The evaluation is enforced by the application, not by the website:

- It starts the **first time the app is launched**, not when the installer is downloaded.
- It runs for **15 days** (`TRIAL_DAYS = 15` in the licensing layer).
- The start date is stored machine-wide in `HKLM\Software\BackupScheduler`
  (value `Trial`) and `C:\ProgramData\BackupScheduler\trial.dat`.
- Uninstalling and reinstalling does **not** reset it, because both records
  survive the uninstall.
- No account, key or internet connection is needed during the evaluation.
- After 15 days, scheduled and manual backups are blocked until a signed key is
  loaded on **Settings → License**.

The installer asks whether to launch the app at the end; accepting starts the
trial immediately. If the user declines, the trial starts on the first manual
launch.

## Publish

Deploy the website source files to the static host. `downloads/` is not needed
for the Cloudflare / GitHub deployment because the installers are served from
GitHub Releases. Open `index.html` directly for a local preview, or serve it:

```bat
cd website
python -m http.server 8080
```

Then browse to <http://127.0.0.1:8080/>.

### IIS (Windows Server)

1. Install the **Web Server (IIS)** role.
2. Copy the `website` folder to `C:\inetpub\wwwroot\backup-scheduler`.
3. Create a site (or application) pointing at that folder.
4. Add MIME types if they are missing:
   - `.zip` → `application/zip`
   - `.exe` → `application/octet-stream` (only needed if you link the EXE directly)
   - `.svg` → `image/svg+xml`
5. Bind HTTPS with a certificate (WinACME or your CA).

### nginx

```nginx
server {
    listen 443 ssl;
    server_name backupscheduler.in www.backupscheduler.in;
    root /var/www/backup-scheduler;
    index index.html;

    location / {
        try_files $uri $uri/ =404;
    }
    location /downloads/ {
        add_header Content-Disposition "attachment";
    }
}
```

### Apache

```apache
<VirtualHost *:443>
    ServerName backupscheduler.in
    DocumentRoot /var/www/backup-scheduler
    <Directory /var/www/backup-scheduler>
        Require all granted
    </Directory>
    AddType application/zip .zip
</VirtualHost>
```

### GitHub Pages / Cloudflare Workers

- Repository: <https://github.com/accelon50-test/backupscheduler.in> (`main` branch root).
- GitHub Pages: <https://accelon50-test.github.io/backupscheduler.in/>.
- Cloudflare Workers: <https://backupscheduler-in.accelon50.workers.dev/>.
  `wrangler.jsonc` sets `assets.directory` to `.`, keeps the `workers.dev`
  route enabled and disables preview URLs. `.assetsignore` keeps `.git`,
  `.wrangler/`, `README.md`, config files and `downloads/` out of the
  deployment. Cloudflare limits each static asset to 25 MiB, so the 42–44 MB
  installer and ZIP are hosted on GitHub Releases instead.
- Custom domain: `backupscheduler.in` (point DNS/CNAME to the chosen host and
  enable HTTPS).
- The download buttons use the stable `releases/latest/download/` URLs, and
  `version.json` points its `url` at the matching `v5.25` release asset.

### Azure Static Web Apps / S3 + CloudFront

- Upload the folder contents as static files.
- Set `index.html` as the default document.
- Ensure `.zip` is served as `application/zip` (S3: set `Content-Type` on the object).
- Put CloudFront/ Azure Front Door in front for HTTPS and caching.

## Before going live

1. Verify the domain mailboxes and DNS authentication for
   `sales@backupscheduler.in` and `support@backupscheduler.in` (MX, SPF, DKIM, DMARC).
2. Canonical URLs and footer links point at `https://backupscheduler.in/`.
3. Plans on `index.html` and `licensing.html`: Standard ₹999, Enterprise
   ₹1,999 (INR), Enterprise Pro on request. Standard includes files, Hyper-V,
   SQL Server and every database engine; VMware vSphere and Proxmox VE require
   Enterprise or Enterprise Pro, while the 15-day Evaluation unlocks all types.
4. Update the versions, sizes and SHA-256 values in `index.html`, `version.json`
   and the GitHub release assets after each app build.
5. Check the edition table on `licensing.html` if your licence levels change.
6. The request form only builds a `mailto:` link addressed to
   `sales@backupscheduler.in` and `support@backupscheduler.in` — it does not post to a server.
   If you want a hosted form, point it at your own endpoint and keep the same
   fields (Machine ID, edition, term from 1 month, contact name, required phone, contact e-mail).
7. Keep the licence key generator and private seed off the web server that hosts
   this public site. See `../LICENCE_KEYGEN.md`.
8. Serve the site over HTTPS; the download is an executable.
9. Sign `BackupScheduler.exe` with your code-signing certificate before public
   distribution, otherwise Windows SmartScreen may warn on the direct EXE
   download. Sign first, then rebuild the ZIP so both files match.





