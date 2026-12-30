"""Proxmox VE REST client — token auth, vzdump orchestration, content cleanup.

Endpoints verified against the real Proxmox sources (2026-12):
  * POST   /nodes/{node}/vzdump                      (proxmox/pve-manager PVE/API2/VZDump.pm)
  * GET    /nodes/{node}/tasks/{upid}/status         (task exitstatus 'OK' on success)
  * GET    /nodes/{node}/tasks/{upid}/log
  * GET    /nodes/{node}/storage/{storage}/content
  * DELETE /nodes/{node}/storage/{storage}/content/{volume}

Schema facts verified in proxmox/pve-guest-common src/PVE/VZDump/Common.pm:
  * mode   : enum snapshot|suspend|stop (default snapshot)
  * remove : boolean, DEFAULT 1 — prunes old backups per storage retention.
             We MUST send remove=0: the temporary backup volume has to survive
             until every configured destination has a verified copy; cleanup
             is then an explicit DELETE. (5.32 cleanup-order requirement.)

NOTE: the PVE API has NO endpoint to download backup archive bytes (verified:
pve-storage PVE/API2/Storage/Content.pm and Status.pm expose info/upload/
download-url/delete, not file download). Transfer therefore stays on SCP —
see ssh_transfer.py for the non-interactive fix.

Auth: Authorization: PVEAPIToken=USER@REALM!TOKENID=SECRET — the same token
that already works in 5.32 Test connection / Discover. No password involved.
"""
from __future__ import annotations

import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

VALID_MODES = ("snapshot", "suspend", "stop")
_ARCHIVE_RE = re.compile(r"creating vzdump archive '([^']+)'")


def token_header(token_id: str, token_secret: str) -> str:
    """token_id looks like 'user@realm!tokenname'."""
    if "!" not in token_id or not token_secret:
        raise ValueError(
            "Proxmox API token incomplete: expected token id 'user@realm!token' "
            "and a non-empty secret. Fix the stored credential for this job."
        )
    return f"PVEAPIToken={token_id}={token_secret}"


def vzdump_payload(vmid: int | str, storage: str, mode: str = "snapshot",
                   *, compress: str = "zstd", notes: str | None = None) -> dict[str, str]:
    """Pure payload builder. remove=0 is REQUIRED — see module docstring."""
    if mode not in VALID_MODES:
        raise ValueError(f"invalid vzdump mode {mode!r}; expected one of {VALID_MODES}")
    payload = {
        "vmid": str(vmid),
        "storage": storage,
        "mode": mode,
        "remove": "0",          # never auto-prune; explicit DELETE after all destinations
        "compress": compress,
    }
    if notes:
        payload["notes-template"] = notes
    return payload


def parse_archive_path(task_log_lines: list[str]) -> str:
    """Extract the remote archive path from vzdump task log lines."""
    for line in task_log_lines:
        m = _ARCHIVE_RE.search(line)
        if m:
            return m.group(1)
    raise RuntimeError(
        "vzdump task log did not contain 'creating vzdump archive ...' — "
        "cannot locate the backup volume for download."
    )


class ProxmoxAPI:
    def __init__(self, base_url: str, token_id: str, token_secret: str,
                 *, verify: bool | str = True, timeout: float = 60):
        """verify: True (system CAs), False (explicit self-signed opt-in),
        or a path to the node's CA/cert PEM bundle (preferred for self-signed)."""
        self.base = base_url.rstrip("/")
        self._auth = token_header(token_id, token_secret)
        self._timeout = timeout
        if verify is False:
            self._ctx = ssl._create_unverified_context()
        elif isinstance(verify, str):
            self._ctx = ssl.create_default_context(cafile=verify)
        else:
            self._ctx = ssl.create_default_context()

    def _request(self, method: str, path: str,
                 params: dict | None = None) -> object:
        url = f"{self.base}/api2/json{path}"
        data = None
        if params is not None:
            data = urllib.parse.urlencode(params).encode("utf-8")
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", self._auth)
        if data is not None:
            req.add_header("Content-Type", "application/x-www-form-urlencoded")
        try:
            with urllib.request.urlopen(req, timeout=self._timeout,
                                        context=self._ctx) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:1000]
            raise RuntimeError(
                f"Proxmox API {method} {path} failed: HTTP {exc.code} {detail}"
            ) from exc
        return body.get("data")

    # -- connection / discovery (already working in 5.32; kept for parity) --
    def version(self) -> dict:
        return self._request("GET", "/version")  # type: ignore[return-value]

    def list_guests(self, node: str) -> list[dict]:
        qemus = self._request("GET", f"/nodes/{node}/qemu") or []
        lxcs = self._request("GET", f"/nodes/{node}/lxc") or []
        return list(qemus) + list(lxcs)  # type: ignore[arg-type]

    # -- backup orchestration --
    def vzdump(self, node: str, vmid: int | str, storage: str,
               mode: str = "snapshot", **kw) -> str:
        payload = vzdump_payload(vmid, storage, mode, **kw)
        upid = self._request("POST", f"/nodes/{node}/vzdump", payload)
        if not isinstance(upid, str) or not upid.startswith("UPID:"):
            raise RuntimeError(f"vzdump did not return a task UPID: {upid!r}")
        return upid

    def task_status(self, node: str, upid: str) -> dict:
        return self._request("GET", f"/nodes/{node}/tasks/{upid}/status")  # type: ignore[return-value]

    def task_log_lines(self, node: str, upid: str) -> list[str]:
        rows = self._request("GET", f"/nodes/{node}/tasks/{upid}/log") or []
        return [r.get("t", "") for r in rows]  # type: ignore[union-attr]

    def wait_task(self, node: str, upid: str, *, timeout: float = 6 * 3600,
                  poll: float = 5.0) -> dict:
        deadline = time.monotonic() + timeout
        while True:
            status = self.task_status(node, upid)
            if status.get("status") == "stopped":
                return status
            if time.monotonic() >= deadline:
                raise RuntimeError(f"vzdump task {upid} did not finish within {timeout:.0f}s")
            time.sleep(poll)

    def list_content(self, node: str, storage: str) -> list[dict]:
        return self._request("GET", f"/nodes/{node}/storage/{storage}/content") or []  # type: ignore[return-value]

    def find_backup(self, node: str, storage: str, vmid: int | str,
                    basename: str | None = None) -> dict:
        for item in self.list_content(node, storage):
            volid = item.get("volid", "")
            if item.get("content") != "backup":
                continue
            if str(item.get("vmid", "")) != str(vmid):
                continue
            if basename is None or volid.rsplit("/", 1)[-1] == basename:
                return item
        raise RuntimeError(f"backup volume for VM {vmid} not found in storage {storage!r}")

    def delete_content(self, node: str, storage: str, volid: str) -> None:
        quoted = urllib.parse.quote(volid, safe="")
        self._request("DELETE", f"/nodes/{node}/storage/{storage}/content/{quoted}")
