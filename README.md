# Backup Scheduler — product website

Static, self-contained site (no build step, no external fonts, scripts or CDNs).

## Pages

| File | Purpose |
|---|---|
| `index.html` | Landing page: features, storage targets, download, how it works, editions |
| `about.html` | About us, values, team and contact details |
| `licensing.html` | Licensing model, editions, activation steps, FAQ and licence request form |
| `styles.css` | Shared dark theme and responsive layout |
| `app.js` | Mobile navigation, footer year, active link, licence request form (POST to `request.php`, one-click `mailto:` fallback) |
| `request.php` | PHP 8 licence request endpoint: validates the form, e-mails sales@ and support@, keeps a protected JSON copy, rate limits by IP and globally |
| `terms.html` | General website/product terms (downloads, evaluation, licensing, contact) |
| `agent-tools.js`, `agent-data.json`, `index.md`, `llms.txt`, `robots.txt`, `sitemap.xml` | Read-only public product information for agents and crawlers (no licence submission) |
| `og-cover.png`, `apple-touch-icon.png` | Social preview image (1200x630) and home-screen icon |
| GitHub Releases (`v5.32`) | `BackupScheduler_Setup.exe` and `BackupScheduler_Setup.zip` served by the download buttons and in-app updater |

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
Copy-Item .\BackupScheduler_Setup_5.32.exe "$stage\BackupScheduler_Setup.exe" -Force
Copy-Item .\README.txt "$stage\README.txt" -Force
Compress-Archive -Path "$stage\BackupScheduler_Setup.exe", "$stage\README.txt" `
  -DestinationPath "$stage\BackupScheduler_Setup.zip" -Force

# 3. create or refresh the GitHub release assets
gh release create v5.32 "$stage\BackupScheduler_Setup.exe" "$stage\BackupScheduler_Setup.zip" `
  --repo accelon50-test/backupscheduler.in --title "Backup Scheduler 5.32"
# For an existing release:
gh release upload v5.32 "$stage\BackupScheduler_Setup.exe" "$stage\BackupScheduler_Setup.zip" `
  --repo accelon50-test/backupscheduler.in --clobber

# 4. update the sizes and SHA-256 values shown on index.html and version.json
Get-FileHash "$stage\BackupScheduler_Setup.exe" -Algorithm SHA256
Get-FileHash "$stage\BackupScheduler_Setup.zip" -Algorithm SHA256
```

Current installer: 42.2 MB, SHA-256
`C9604C2B2EF6290AF5AD2705657CE5A00BB57D23D9C5AE641B37E06EC69274DC`.
ZIP: 41.8 MB, SHA-256
`E90F6260667FB20E9F972BC738E65506551C7979A98C9B9685859DA2F185E1B2`.

## In-app updates

`version.json` is the update manifest. Since 5.27 the app checks it
automatically in the background (shortly after startup, then every 6 hours,
with a 30-minute retry after a failed check) and the manifest source is fixed
in the backend. It is served with the website at
`https://backupscheduler.in/version.json`:

```json
{
  "version": "5.32",
  "url": "https://github.com/accelon50-test/backupscheduler.in/releases/download/v5.32/BackupScheduler_Setup.exe",
  "sha256": "C9604C2B2EF6290AF5AD2705657CE5A00BB57D23D9C5AE641B37E06EC69274DC",
  "size": 44290017,
  "published": "2026-12-29",
  "notes": ["Native Explorer folder chooser for source/destination folders with New folder and silent picker refresh.", "Live software-update download percentage and progress bar."]
}
```

- `version` is compared numerically with the installed version.
- `url` may be relative to `version.json` or an absolute HTTPS URL. The release
  URL used above lets the installer download from GitHub Releases while the
  manifest stays on `backupscheduler.in`.
- `sha256` and `size` are mandatory; the app verifies both before starting setup.
- `notes` is optional and is displayed on the License page when an update is available.
- The production manifest URL is fixed in the backend at
  `https://backupscheduler.in/version.json` (`DEFAULT_UPDATE_URL` in
  `vaultis/addon/runtime.py`). The updater falls back to the Cloudflare Worker
  and GitHub Pages copies of the same manifest only if the custom domain
  cannot be reached. The console no longer shows or saves a manifest URL; any
  older `update_manifest_url` saved in state is removed at startup. The
  `BACKUP_SCHEDULER_UPDATE_URL` environment variable exists only as an internal
  diagnostic/test override.

After publishing a new installer, update `version.json` in the same commit so
clients see the new release without any console action. The License page and
the **Update** badge on the License navigation item surface an available
update; administrators can install it from the License page after the
SHA-256 check and confirmation prompt. The update is downloaded to the Windows temp folder,
SHA-256 verified, and then started with elevation; the app closes while Inno
Setup installs the new build.

## 15-day evaluation on first install

The evaluation is enforced by the application, not by the website:

- It starts the **first time the app is launched**, not when the installer is downloaded.
- It runs for **15 days** (`TRIAL_DAYS = 15` in the licensing layer).
- Since 5.26 the record is encrypted and authenticated: a machine-scoped
  Windows DPAPI container (with a keyed-HMAC stream fallback) stored in
  `C:\ProgramData\BackupScheduler\trial.dat` plus a hidden system copy
  `.trial.dat`, an app-data copy and HKCU/HKLM `Software\BackupScheduler`
  values, together with a signed `state.json` last-seen date and hidden
  markers. Editing, deleting or rolling back any of these does not extend or
  restart the evaluation.
- Trial records written by 5.25 and earlier (`YYYY-MM-DD|HMAC`) are migrated
  with their original start date, so an expired trial stays expired and an
  active trial keeps its remaining days.
- Uninstalling and reinstalling does **not** reset it, because both records
  survive the uninstall.
- No account, key or internet connection is needed during the evaluation.
- After 15 days, scheduled and manual backups are blocked until a signed key is
  loaded on **Settings → License**.

The installer asks whether to launch the app at the end; accepting starts the
trial immediately. If the user declines, the trial starts on the first manual
launch.

## Licence request endpoint (`request.php`)

`licensing.html#request` posts the request form to the same-origin
`request.php` (PHP 8, `mail()`), so visitors do not need Outlook or any
desktop mail client.

- Fields: Machine ID, edition (Standard / Enterprise / Enterprise Pro), term
  (1 month or longer: 30 / 90 / 180 / 365 / 730 / 1095 days), contact name,
  required phone, contact e-mail and optional notes.
- Spam protection: hidden honeypot field `website`, minimum form fill time
  (`form_started`), same-origin check, per-IP rate limit (5 per 15 minutes)
  and a global limit (60 per hour).
- Delivery: one plain-text message each to `sales@backupscheduler.in` and
  `support@backupscheduler.in` with Reply-To set to the visitor; the details
  are also saved as a JSON copy under a protected folder (`bs-private`
  beside the web root, or `.bs-private` denied by `.htaccess`), and the
  response returns a one-click `mailto:` fallback when mail delivery fails.
- Health check: `GET https://backupscheduler.in/request.php?ping=1`.
- `request.php` is executed only on the PHP host (Hostinger). The static
  mirrors never serve it: Cloudflare Workers excludes `*.php` via
  `.assetsignore`, GitHub Pages excludes it via `_config.yml`, and private
  runtime data (`.bs-private/`, `bs-private/`) is in `.gitignore` and
  `.assetsignore`.

## Search indexing (IndexNow)

`da6b695b8569e85c22b88d9ae385c3a5.txt` at the site root is the IndexNow key
file (the file content is the key). After deploying it to
`backupscheduler.in`, notify Bing/Yandex instantly by opening:

```
https://www.bing.com/indexnow?url=https://backupscheduler.in/&key=da6b695b8569e85c22b88d9ae385c3a5
```

For every later content update, ping the changed URL the same way (or submit
the sitemap in Bing Webmaster Tools). Google does not use IndexNow — submit
the sitemap in Google Search Console instead.

## Publish

Deploy the website source files to the static host. `downloads/` is not needed
for the Cloudflare / GitHub deployment because the installers are served from
GitHub Releases. The PHP host (`backupscheduler.in` on Hostinger) pulls the same
`main` branch and executes `request.php` there; the static mirrors omit it via
`.assetsignore` (Workers) and `_config.yml` (GitHub Pages). Open `index.html` directly for a local preview, or serve it:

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
  `version.json` points its `url` at the matching `v5.32` release asset.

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
6. Deploy `request.php` to the PHP host (Hostinger) and check
   `https://backupscheduler.in/request.php?ping=1` returns
   `"ok":true,"mail":true`. Confirm that
   `sales@backupscheduler.in` and `support@backupscheduler.in` accept the
   messages and that the protected `bs-private` folder is writable.
7. Keep the licence key generator and private seed off the web server that hosts
   this public site. See `../LICENCE_KEYGEN.md`.
8. Serve the site over HTTPS; the download is an executable.
9. Sign `BackupScheduler.exe` with your code-signing certificate before public
   distribution, otherwise Windows SmartScreen may warn on the direct EXE
   download. Sign first, then rebuild the ZIP so both files match.





