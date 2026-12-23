"""Only the launcher handles the TokenRouter secret. Windows DPAPI is scoped to this user."""

import ctypes
import os
from ctypes import wintypes
from getpass import getpass


class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]


def protect(raw, encode):
    if os.name != "nt":
        raise RuntimeError("Use a process environment variable outside Windows.")
    buf = ctypes.create_string_buffer(raw)
    source = Blob(len(raw), ctypes.addressof(buf))
    dest = Blob()
    fn = ctypes.windll.crypt32.CryptProtectData if encode else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(dest)):
        raise RuntimeError("Windows could not access this credential.")
    try:
        return ctypes.string_at(dest.data, dest.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dest.data))


def configure(folder):
    value = getpass("Enter a new TokenRouter API key (hidden): ").strip()
    if not value or not value.isascii() or any(c.isspace() for c in value):
        raise SystemExit("No valid key entered.")
    (folder / "tokenrouter.dpapi").write_bytes(protect(value.encode(), True))


def read_key(folder):
    if value := os.environ.get("TOKENROUTER_API_KEY"):
        return value.strip()
    file = folder / "tokenrouter.dpapi"
    if file.exists():
        try:
            return protect(file.read_bytes(), False).decode()
        except (OSError, RuntimeError, UnicodeError):
            return ""
    return ""
