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
| `downloads/BackupScheduler_Setup.exe` | Installer served by the primary Download buttons |
| `downloads/BackupScheduler_Setup.zip` | ZIP copy of the same installer plus `README.txt` |

## Download package

The primary download is the Inno Setup installer
`downloads/BackupScheduler_Setup.exe`. It installs to
`C:\Program Files\Backup Scheduler`, creates a **Desktop icon** and a Start Menu
shortcut, adds a "Backup Scheduler" entry in Apps & features, and offers to
launch the app when setup finishes.

`downloads/BackupScheduler_Setup.zip` contains the **same** installer at the top
level (no subfolder), so the EXE inside the ZIP is byte-for-byte identical:

```
BackupScheduler_Setup.exe
README.txt
```

The buttons in `index.html` (`Download free trial`, `Download installer`,
`Download ZIP`, footer `Download`) point at these two files.

When you rebuild the application, rebuild the installer and refresh both
downloads:

```powershell
# 1. rebuild the app EXE, then compile the installer
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" BackupScheduler_Setup.iss

# 2. publish the installer and a ZIP that contains the same EXE
Copy-Item .\BackupScheduler_Setup_5.23.exe `
  website\downloads\BackupScheduler_Setup.exe -Force

# The EXE inside the ZIP must use the published file name (no version suffix)
$stage = Join-Path $env:TEMP "bs-zip"
New-Item -ItemType Directory -Force -Path $stage | Out-Null
Copy-Item .\BackupScheduler_Setup_5.23.exe "$stage\BackupScheduler_Setup.exe" -Force
Copy-Item .\README.txt "$stage\README.txt" -Force
Compress-Archive -Path "$stage\BackupScheduler_Setup.exe", "$stage\README.txt" `
  -DestinationPath website\downloads\BackupScheduler_Setup.zip -Force

# 3. update the sizes and SHA-256 values shown on index.html
Get-FileHash website\downloads\BackupScheduler_Setup.exe -Algorithm SHA256
Get-FileHash website\downloads\BackupScheduler_Setup.zip -Algorithm SHA256
```

Current installer: 42.1 MB, SHA-256
`E3D281BA98791FCEFD72D16CFDBDDA304EA942FD2CC54D1B5F5DF473BBEA14F4`.
ZIP: 41.6 MB, SHA-256
`BF9B981A7FBD8494416FF0125E667978E3ABC74D4640EA5A164DCF0DC197A772`.

## In-app updates

`version.json` is the update manifest read by **Check for updates** in the app.
It must be served from the same site as the installer:

```json
{
  "version": "5.23",
  "url": "downloads/BackupScheduler_Setup.exe",
  "sha256": "E3D281BA98791FCEFD72D16CFDBDDA304EA942FD2CC54D1B5F5DF473BBEA14F4",
  "size": 44123269,
  "published": "2026-12-24",
  "notes": ["Backup Scheduler 5.23 is the current release."]
}
```

- `version` is compared numerically with the installed version.
- `url` may be relative to `version.json` (shown above) or an absolute HTTPS URL.
- `sha256` and `size` are mandatory; the app verifies both before starting setup.
- `notes` is optional and is displayed on the License page when an update is available.
- The default manifest URL is `https://www.example.com/version.json`. Change
  `DEFAULT_UPDATE_URL` in `vaultis/addon/runtime.py` before building, set the
  `BACKUP_SCHEDULER_UPDATE_URL` environment variable, or save a different URL
  from **License → Software updates → Update source** as an administrator.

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

Copy the whole `website` folder — including `downloads/` — to any static host.
Open `index.html` directly for a local preview, or serve it:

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
    server_name backup.example.com;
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
    ServerName backup.example.com
    DocumentRoot /var/www/backup-scheduler
    <Directory /var/www/backup-scheduler>
        Require all granted
    </Directory>
    AddType application/zip .zip
</VirtualHost>
```

### GitHub Pages / Cloudflare Pages

- Push the `website` folder to a repository and enable Pages (root or `/docs`).
- Keep the file under the host limits: GitHub rejects files over 100 MB and
  recommends sites under 1 GB; the current 42.1 MB package is fine.
- For larger installers, host the ZIP on object storage and change the three
  download links in `index.html`.

### Azure Static Web Apps / S3 + CloudFront

- Upload the folder contents as static files.
- Set `index.html` as the default document.
- Ensure `.zip` is served as `application/zip` (S3: set `Content-Type` on the object).
- Put CloudFront/ Azure Front Door in front for HTTPS and caching.

## Before going live

1. Replace the placeholder addresses:
   - `sales@yourcompany.com`
   - `support@yourcompany.com`
   in `index.html`, `about.html` and `licensing.html`.
2. Replace the publisher/company name in the footer if needed.
3. Update the version, size and SHA-256 in the download section after each build.
4. Check the edition table on `licensing.html` if your licence levels change.
5. The request form only builds a `mailto:` link — it does not post to a server.
   If you want a hosted form, point it at your own endpoint and keep the same
   fields (Machine ID, edition, term, contact e-mail).
6. Keep the licence key generator and private seed off the web server that hosts
   this public site. See `../LICENCE_KEYGEN.md`.
7. Serve the site over HTTPS; the download is an executable.
8. Sign `BackupScheduler.exe` with your code-signing certificate before public
   distribution, otherwise Windows SmartScreen may warn on the direct EXE
   download. Sign first, then rebuild the ZIP so both files match.





