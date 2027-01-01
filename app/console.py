"""SSH console for the Console tab (the FortiSwitch GUI's "SecureCRT Console", in the browser).

Each browser tab is one interactive SSH shell held here (xterm, sized to the window). The page sends keystrokes
and long-polls for output (the server has no websockets). Sessions with no reader for IDLE_S are closed, so a
closed browser tab does not leave a shell open on a switch.

This is a WRITE path to the devices (whatever the account may do), unlike the read-only poll, so:
  - only NetDash's own page may use it: Host must be 127.0.0.1 / localhost, Origin (if sent) must match it, and
    the request must carry the X-NetDash-Console header - a page on another site cannot add it without a CORS
    preflight, which this server never answers, so cross-site requests and DNS rebinding are refused;
  - every line typed is appended to logs/console_audit.log (time, device, account, line). A line typed while the
    device is asking for a password is NOT logged.
Credentials: the saved poll account (switches; the firewall account for FortiGates), unless the page sends its
own user / password for this one session - those are used once and never stored.
"""
import codecs
import os
import re
import secrets
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
from paths import DATA  # noqa: E402
AUDIT = os.path.join(DATA, "logs", "console_audit.log")
IDLE_S = 600            # no read for 10 min -> close (the page polls every few seconds while open)
MAX_BUF = 4_000_000     # bytes of output kept per session for readers that fell behind
MAX_SESSIONS = 24
PW_PROMPT = re.compile(r"pass(word|phrase)[^\n]*:\s*$", re.I)

_sessions = {}
_lock = threading.Lock()


class Session:
    def __init__(self, ip, host, user, ssh, chan):
        self.id = secrets.token_urlsafe(12)
        self.ip, self.host, self.user = ip, host, user
        self.ssh, self.chan = ssh, chan
        self.buf = bytearray()      # decoded text as utf-8, kept from offset self.base
        self.base = 0               # stream offset of buf[0]
        self.cond = threading.Condition()
        self.closed = False
        self.reason = ""
        self.seen = time.time()
        self.line = ""              # what is being typed, for the audit log
        self.tail = ""              # last output line, to spot password prompts
        self.dec = codecs.getincrementaldecoder("utf-8")("replace")
        threading.Thread(target=self._reader, daemon=True, name=f"console-{ip}").start()

    def _reader(self):
        try:
            while True:
                data = self.chan.recv(65536)
                if not data:
                    break
                text = self.dec.decode(data)
                if text:
                    self._append(text)
        except Exception as e:  # noqa: BLE001
            self.reason = str(e)[:200]
        self._append(f"\r\n\x1b[2m[connection to {self.host or self.ip} closed{': ' + self.reason if self.reason else ''}]\x1b[0m\r\n")
        with self.cond:
            self.closed = True
            self.cond.notify_all()
        self._close_ssh()

    def _append(self, text):
        b = text.encode("utf-8")
        with self.cond:
            self.buf += b
            if len(self.buf) > MAX_BUF:
                cut = len(self.buf) - MAX_BUF
                del self.buf[:cut]
                self.base += cut
            last = text.replace("\r", "").split("\n")[-1]
            self.tail = (self.tail + last)[-200:] if "\n" not in text else last[-200:]
            self.cond.notify_all()

    def read(self, since, wait):
        self.seen = time.time()
        deadline = time.time() + wait
        with self.cond:
            while since >= self.base + len(self.buf) and not self.closed:
                left = deadline - time.time()
                if left <= 0:
                    break
                self.cond.wait(left)
            start = max(since, self.base)
            chunk = bytes(self.buf[start - self.base:])
            nxt = self.base + len(self.buf)
        # buf only ever holds whole characters, so only the START can be mid-character (old output trimmed)
        while chunk and (chunk[0] & 0xC0) == 0x80:
            chunk = chunk[1:]
        return {"data": chunk.decode("utf-8", "replace"), "next": nxt, "closed": self.closed and nxt >= self.base + len(self.buf),
                "skipped": start > since}

    def send(self, data):
        self.seen = time.time()
        if self.closed:
            raise ValueError("session is closed")
        hidden = bool(PW_PROMPT.search(self.tail))
        for ch in data:
            if ch in "\r\n":
                if self.line.strip():
                    audit(self, "<hidden: typed at a password prompt>" if hidden else self.line)
                self.line = ""
            elif ch in "\x7f\b":
                self.line = self.line[:-1]
            elif ch == "\x03":
                self.line = ""
            elif ch >= " " and ch != "\x1b":
                self.line += ch
        self.chan.send(data)

    def resize(self, cols, rows):
        if not self.closed:
            self.chan.resize_pty(width=max(20, min(int(cols), 500)), height=max(5, min(int(rows), 200)))

    def _close_ssh(self):
        for x in (self.chan, self.ssh):
            try:
                x.close()
            except Exception:  # noqa: BLE001
                pass

    def close(self):
        with self.cond:
            self.closed = True
            self.cond.notify_all()
        self._close_ssh()


def audit(s, line):
    try:
        os.makedirs(os.path.dirname(AUDIT), exist_ok=True)
        with open(AUDIT, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}\t{s.ip}\t{s.host}\t{s.user}\t{line}\n")
    except OSError:
        pass


# NetDash's page as served to the tailnet by `tailscale serve --bg 8088` (HTTPS, tailnet devices only).
# Tailscale Serve sets Tailscale-User-Login itself (a client cannot forge it through the proxy), so a request
# with that Host is only accepted when that header is present too.
TAILNET_HOSTS = {h.strip().lower() for h in os.environ.get("NETDASH_TAILNET_HOSTS", "").split(",") if h.strip()}


def allowed(headers, port, local_only=False):
    """Only NetDash's own page: right Host, matching Origin (if any), and the custom header.
    The page served over Tailscale also counts, unless local_only (switches that stay on this PC)."""
    if headers.get("X-NetDash-Console") != "1":
        return False
    host = (headers.get("Host") or "").lower()
    origin = (headers.get("Origin") or "").lower()
    ok_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    if host in ok_hosts:
        return not origin or origin in {f"http://{h}" for h in ok_hosts}
    if local_only:
        return False
    name = host[:-4] if host.endswith(":443") else host
    if name in TAILNET_HOSTS and headers.get("Tailscale-User-Login"):
        return not origin or origin == f"https://{name}"
    return False


def _reap():
    while True:
        time.sleep(30)
        now = time.time()
        with _lock:
            dead = [k for k, s in _sessions.items() if now - s.seen > IDLE_S or (s.closed and now - s.seen > 60)]
            for k in dead:
                _sessions.pop(k).close()


threading.Thread(target=_reap, daemon=True, name="console-reaper").start()


def open_session(srv, ip, host="", role="", user=None, password=None, cols=160, rows=40):
    import paramiko
    import live_poll
    with _lock:
        if sum(1 for s in _sessions.values() if not s.closed) >= MAX_SESSIONS:
            raise ValueError(f"too many open consoles (max {MAX_SESSIONS}); close some tabs")
    if user and password:
        cred = {"user": user, "pass": password}
    else:
        c = live_poll.load_creds()
        if not c:
            raise ValueError("no saved SSH account: enter a username and password, or set the poll credentials")
        cred = {"user": c["fw_user"], "pass": c["fw_pass"]} if role == "firewall" and c.get("fw_user") and c.get("fw_pass") else c
        cred = {"user": cred["user"], "pass": cred["pass"]}
    if hasattr(paramiko.Transport, "_preferred_pubkeys"):      # legacy host keys on older FortiSwitchOS
        keys = list(paramiko.Transport._preferred_pubkeys)
        for k in ("ssh-rsa", "ssh-dss"):
            if k not in keys:
                keys.append(k)
        paramiko.Transport._preferred_pubkeys = tuple(keys)
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        ssh.connect(ip, username=cred["user"], password=cred["pass"], timeout=15, banner_timeout=15, auth_timeout=15,
                    look_for_keys=False, allow_agent=False)
    except paramiko.AuthenticationException:
        raise ValueError(f"login refused for {cred['user']} on {ip}")
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"cannot connect to {ip}: {e}")
    chan = ssh.invoke_shell(term="xterm", width=max(20, min(int(cols), 500)), height=max(5, min(int(rows), 200)))
    s = Session(ip, host, cred["user"], ssh, chan)
    with _lock:
        _sessions[s.id] = s
    audit(s, "<session opened>")
    return {"id": s.id, "ip": ip, "host": host, "user": cred["user"]}


def get(sid):
    with _lock:
        s = _sessions.get(sid)
    if not s:
        raise KeyError("no such console session (it was closed or timed out)")
    return s


def close(sid):
    with _lock:
        s = _sessions.pop(sid, None)
    if s:
        audit(s, "<session closed>")
        s.close()
    return bool(s)


def sfp_power(srv, sid):
    """The GUI's "SFP Power" report: its own read-only session, three commands, one table."""
    import live_poll
    s = get(sid)
    cred = live_poll.load_creds()
    if not cred:
        raise ValueError("SFP Power uses the saved poll account, and none is set")
    ssh, shell = live_poll.connect(s.ip, cred)
    try:
        mods = live_poll.run(shell, "get switch modules status", timeout=60)
        cfg = live_poll.run(shell, "show switch physical-port", timeout=45)
        summ = live_poll.run(shell, "get switch modules summary", timeout=45)
    finally:
        try:
            ssh.close()
        except Exception:  # noqa: BLE001
            pass
    try:
        _, g = live_poll.gui()
        rep = g.build_sfp_power_report(s.host, s.ip, mods, cfg, summ)
    except Exception:  # noqa: BLE001  - the GUI helper wants state the bare instance lacks: show the raw table
        rep = "\r\n" + mods.replace("\n", "\r\n") + "\r\n"
    return {"report": rep if "\r\n" in rep else rep.replace("\n", "\r\n")}
