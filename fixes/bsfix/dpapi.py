"""Windows DPAPI helpers via ctypes — no pywin32 dependency.

Used to encrypt secrets at rest (SSH private keys, API token secrets) under
the Windows account that runs backup jobs. Data protected with
CryptProtectData (current-user scope) can only be unprotected by the SAME
Windows user on the SAME machine — which is exactly the boundary we want.

On non-Windows platforms every function raises WindowsOnlyError so callers
fail with a clear message instead of silently degrading.
"""
from __future__ import annotations

import sys


class WindowsOnlyError(RuntimeError):
    """Raised when a Windows-only credential operation is attempted elsewhere."""


def _require_windows() -> None:
    if sys.platform != "win32":
        raise WindowsOnlyError(
            "DPAPI credential protection requires Windows. "
            "Run backup jobs on the Windows host under the configured account."
        )


def _blob(data: bytes):
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD),
                    ("pbData", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    blob = DATA_BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    return blob, buf


def protect(data: bytes, description: str = "BackupScheduler") -> bytes:
    """Encrypt bytes with current-user DPAPI. Returns the protected blob."""
    _require_windows()
    import ctypes
    from ctypes import wintypes

    blob_in, _buf = _blob(data)
    blob_out = type(blob_in)()
    ok = ctypes.windll.crypt32.CryptProtectData(  # type: ignore[attr-defined]
        ctypes.byref(blob_in), description, None, None, None, 0,
        ctypes.byref(blob_out),
    )
    if not ok:
        raise ctypes.WinError()  # type: ignore[attr-defined]
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)  # type: ignore[attr-defined]


def unprotect(blob: bytes) -> bytes:
    """Decrypt a current-user DPAPI blob. Fails for any other user/machine."""
    _require_windows()
    import ctypes

    blob_in, _buf = _blob(blob)
    blob_out = type(blob_in)()
    ok = ctypes.windll.crypt32.CryptUnprotectData(  # type: ignore[attr-defined]
        ctypes.byref(blob_in), None, None, None, None, 0,
        ctypes.byref(blob_out),
    )
    if not ok:
        raise ctypes.WinError()  # type: ignore[attr-defined]
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob_out.pbData)  # type: ignore[attr-defined]
