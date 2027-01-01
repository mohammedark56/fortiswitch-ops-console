"""Extra SSH accounts for the switch poll, added on the Polling page.

The main poll account stays where it was (credentials.json / environment). Accounts added here are for switches
the main account cannot log in to. Each one is either limited to some networks, or allowed on every switch:

  order on a switch:  accounts limited to its network  ->  main account  ->  accounts for all switches

Every account is tried at most once per switch until it changes (live_poll.Poller.auth_blocked), so a wrong
password does not lock an account out by being repeated.

Stored in poll_accounts.json beside this file. On Windows each password is encrypted with DPAPI (only this Windows
account on this PC can decrypt it) and the file is owner-only; elsewhere the file is mode 600. No function that
feeds the page returns a password.
"""
import base64
import ipaddress
import json
import os
import secrets
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
from paths import DATA  # noqa: E402
FILE = os.path.join(DATA, "poll_accounts.json")
MAX_ACCOUNTS = 20
_lock = threading.Lock()


def _dpapi(data, protect):
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("n", wintypes.DWORD), ("p", ctypes.POINTER(ctypes.c_char))]

    buf = ctypes.create_string_buffer(data, len(data))
    src, out = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), Blob()
    crypt32, kernel32 = ctypes.WinDLL("crypt32", use_last_error=True), ctypes.WinDLL("kernel32")
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    # 1 = CRYPTPROTECT_UI_FORBIDDEN: fail instead of showing a prompt
    if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(out)):
        raise OSError(f"Windows could not {'encrypt' if protect else 'decrypt'} the password")
    try:
        return ctypes.string_at(out.p, out.n)
    finally:
        kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        kernel32.LocalFree(out.p)


def _seal(password):
    raw = password.encode("utf-8")
    if os.name == "nt":
        return "dpapi:" + base64.b64encode(_dpapi(raw, True)).decode()
    return "plain:" + base64.b64encode(raw).decode()


def _open(sealed):
    kind, _, data = sealed.partition(":")
    raw = base64.b64decode(data)
    return (_dpapi(raw, False) if kind == "dpapi" else raw).decode("utf-8")


def _load():
    try:
        with open(FILE, encoding="utf-8") as fh:
            rows = json.load(fh)
    except FileNotFoundError:
        return []
    return [r for r in rows if isinstance(r, dict) and r.get("id") and r.get("user") and r.get("secret")]


def _save(rows):
    """Written to a private temporary file first, so a crash never leaves half a file."""
    tmp = FILE + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=1)
    if os.name == "nt":
        import subprocess
        subprocess.run(["icacls", tmp, "/inheritance:r", "/grant:r", f"{os.environ.get('USERNAME')}:F"],
                       capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    os.replace(tmp, FILE)


def parse_networks(text):
    """"10.1.0.0/16, 10.2.3.4" -> ["10.1.0.0/16", "10.2.3.4/32"]; empty = every switch."""
    parts = text if isinstance(text, list) else str(text or "").replace(";", ",").replace("\n", ",").split(",")
    out = []
    for p in (str(x).strip() for x in parts):
        if not p:
            continue
        try:
            net = ipaddress.IPv4Network(p, strict=False)
        except ValueError:
            raise ValueError(f"'{p}' is not a network. Write it like 10.1.2.0/24, or one address like 10.1.2.3")
        if net.prefixlen < 8:
            raise ValueError(f"{net} is too wide. Choose 'All switches' instead")
        if str(net) not in out:
            out.append(str(net))
    return out


def in_networks(ip, nets):
    try:
        a = ipaddress.IPv4Address(str(ip))
    except ValueError:
        return False
    return any(a in ipaddress.IPv4Network(n) for n in nets)


def public():
    """What the page may see: never the password, not even encrypted."""
    return [{"id": r["id"], "name": r.get("name") or r["user"], "user": r["user"], "networks": r.get("networks") or [],
             "enabled": bool(r.get("enabled", True)), "added_at": r.get("added_at")} for r in _load()]


def _cred(r):
    return {"user": r["user"], "pass": _open(r["secret"]), "name": r.get("name") or r["user"]}


def _usable(rows):
    out = []
    for r in rows:
        try:
            out.append(_cred(r))
        except (OSError, ValueError):   # file copied from another PC: that password cannot be decrypted here
            continue
    return out


def for_ip(ip):
    """(accounts limited to this switch's network, accounts for every switch)"""
    rows = [r for r in _load() if r.get("enabled", True)]
    return (_usable([r for r in rows if r.get("networks") and in_networks(ip, r["networks"])]),
            _usable([r for r in rows if not r.get("networks")]))


def first_general():
    """An account for every switch, used as the main one when no main account was ever saved."""
    got = _usable([r for r in _load() if r.get("enabled", True) and not r.get("networks")])
    return got[0] if got else None


def check_new(name, user, password, networks, have_main):
    """Everything that can be judged without contacting a switch. Returns the cleaned values."""
    name, user = str(name or "").strip()[:60], str(user or "").strip()
    nets = parse_networks(networks)
    if not user or not password:
        raise ValueError("Enter a username and a password")
    if len(user) > 64 or len(password) > 256 or any(ord(c) < 32 for c in user + password):
        raise ValueError("The username or password is too long, or has characters that cannot be typed")
    if nets and not have_main:
        raise ValueError("There is no main account yet, so the first account must be for all switches")
    rows = _load()
    if len(rows) >= MAX_ACCOUNTS:
        raise ValueError(f"At most {MAX_ACCOUNTS} accounts can be saved")
    name = name or user
    if any((r.get("name") or r["user"]).lower() == name.lower() for r in rows):
        raise ValueError(f"An account named '{name}' already exists. Remove it first to replace it")
    return name, user, nets


def add(name, user, password, networks, at):
    with _lock:
        rows = _load()
        rows.append({"id": secrets.token_hex(6), "name": name, "user": user, "secret": _seal(password),
                     "networks": networks, "enabled": True, "added_at": at})
        _save(rows)
    return public()


def _find(rows, aid):
    r = next((r for r in rows if r["id"] == aid), None)
    if not r:
        raise ValueError("That account no longer exists")
    return r


def set_enabled(aid, on):
    with _lock:
        rows = _load()
        _find(rows, aid)["enabled"] = bool(on)
        _save(rows)
    return public()


def remove(aid):
    with _lock:
        rows = _load()
        rows.remove(_find(rows, aid))
        _save(rows)
    return public()
