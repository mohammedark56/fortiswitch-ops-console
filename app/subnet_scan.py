"""Auto-detect switches in a subnet, the same way the FortiSwitch Operations Console does it.

1. Fast sweep of every address for SSH (TCP 22), 80 at a time.
2. One SSH login per open host with the saved poll account (the main one),
   running only `get system status`; hostname and model come from its output (or the prompt).
3. Every new FortiSwitch is added to `devices` (source "subnet-scan"), so the live poll reads it from
   then on. FortiGates and other hosts are listed but not added.

One login attempt per host: a refused login is reported and not retried, so the account is not locked.
Runs in a background thread; the page polls /api/scan for progress.
"""
import concurrent.futures
import ipaddress
import re
import socket
import threading
import time

import live_poll

MAX_HOSTS = 4096
_lock = threading.Lock()
STATE = {"running": False}
_stop = threading.Event()


def _log(msg, level="info"):
    with _lock:
        STATE.setdefault("log", []).append({"t": time.strftime("%H:%M:%S"), "level": level, "msg": msg})
        STATE["log_n"] = STATE.get("log_n", 0) + 1     # running count: the page shows only lines it has not shown yet
        STATE["log"] = STATE["log"][-400:]


def parse_targets(text):
    nets, ips = [], []
    for part in re.split(r"[\s,;]+", text or ""):
        if not part:
            continue
        if "-" in part and "/" not in part:   # 192.0.2.10-40  or  192.0.2.10-192.0.2.40
            a, b = part.split("-", 1)
            start = ipaddress.ip_address(a)
            end = ipaddress.ip_address(b if "." in b else a.rsplit(".", 1)[0] + "." + b)
            if end < start or int(end) - int(start) >= MAX_HOSTS:
                raise ValueError(f"bad range {part}")
            ips += [str(ipaddress.ip_address(i)) for i in range(int(start), int(end) + 1)]
            nets.append(part)
            continue
        n = ipaddress.ip_network(part, strict=False)
        hosts = [str(h) for h in n.hosts()] if n.num_addresses > 2 else [str(h) for h in n]
        if len(hosts) > MAX_HOSTS:
            raise ValueError(f"{part} has {len(hosts)} hosts; limit is {MAX_HOSTS}")
        ips += hosts
        nets.append(str(n))
    ips = list(dict.fromkeys(ips))
    if not ips:
        raise ValueError("enter a subnet, e.g. 192.0.2.0/24")
    if len(ips) > MAX_HOSTS:
        raise ValueError(f"{len(ips)} addresses; limit is {MAX_HOSTS} per scan")
    return nets, ips


def port22(ip):
    if _stop.is_set():
        return None
    try:
        with socket.create_connection((ip, 22), timeout=2.0):
            return ip
    except OSError:
        return None


def probe(ip, cred):
    """-> dict(ip, host, model, kind) or dict(ip, error, auth)"""
    import paramiko
    if _stop.is_set():
        return None
    ssh = None
    try:
        ssh, shell = live_poll.connect(ip, cred, timeout=10)
        out = live_poll.run(shell, "get system status", timeout=20)
    except paramiko.ssh_exception.AuthenticationException:
        return {"ip": ip, "error": "login refused", "auth": True}
    except Exception as e:   # noqa: BLE001 - any SSH failure is reported per host
        return {"ip": ip, "error": str(e)[:160] or type(e).__name__}
    finally:
        try:
            ssh and ssh.close()
        except Exception:  # noqa: BLE001
            pass
    host = re.search(r"Hostname:\s*(\S+)", out, re.I)
    if not host:
        host = re.search(r"^([A-Za-z0-9_.-]+)~?\s*[#$]", out, re.M)
    ver = re.search(r"Version:\s*(\S+)", out, re.I)
    model = ver.group(1) if ver else ""
    kind = ("FortiSwitch" if "fortiswitch" in model.lower() or re.search(r"^FS\w+", model) else
            "FortiGate" if "fortigate" in model.lower() else "other")
    if not host and kind == "other":
        return {"ip": ip, "error": "SSH answered but no FortiOS status output (not a Fortinet device?)"}
    return {"ip": ip, "host": host.group(1) if host else ip, "model": model, "kind": kind}


def start(srv, text, site=""):
    with _lock:
        if STATE.get("running"):
            raise RuntimeError("a scan is already running")
    cred = live_poll.load_creds()
    if not cred:
        raise RuntimeError("SSH credentials are not set: run python set_credentials.py in the netdash folder")
    nets, ips = parse_targets(text)
    _stop.clear()
    with _lock:
        STATE.clear()
        STATE.update(running=True, phase="port 22 sweep", subnets=nets, site=site.strip(), total=len(ips),
                     swept=0, open=0, probed=0, added=[], other=[], failed=[], started=srv.now(), log=[])
    threading.Thread(target=_worker, args=(srv, ips, cred, site.strip()), daemon=True, name="subnet-scan").start()
    return status()


def stop():
    _stop.set()
    _log("Stop requested", "warn")


def status():
    with _lock:
        s = dict(STATE)
        s["log"] = list(STATE.get("log", []))
        return s


def _worker(srv, ips, cred, site):
    try:
        with srv.db() as con:
            have = {r[0] for r in con.execute("SELECT ip FROM devices")}
        scan = [ip for ip in ips if ip not in have]
        _log(f"Scanning {len(scan)} address(es) for SSH port 22 ({len(ips) - len(scan)} already in NetDash, skipped)")
        alive = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=80) as ex:
            for r in ex.map(port22, scan):
                with _lock:
                    STATE["swept"] += 1
                if r:
                    alive.append(r)
                    with _lock:
                        STATE["open"] += 1
        if _stop.is_set():
            return
        _log(f"Found {len(alive)} host(s) answering on SSH. Logging in as {cred['user']} (one try each) ...")
        with _lock:
            STATE["phase"] = "SSH probe"
        found = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
            for r in ex.map(lambda ip: probe(ip, cred), alive):
                with _lock:
                    STATE["probed"] += 1
                if not r:
                    continue
                if r.get("error"):
                    with _lock:
                        STATE["failed"].append(r)
                    _log(f"{r['ip']}: {r['error']}", "warn")
                elif r["kind"] == "FortiSwitch":
                    found.append(r)
                    _log(f"{r['ip']}: {r['host']} ({r['model']})", "ok")
                else:
                    with _lock:
                        STATE["other"].append(r)
                    _log(f"{r['ip']}: {r['host']} ({r['model'] or 'unknown'}) - {r['kind']}, not added", "info")
        if found:
            ts = srv.now()
            with srv._lock, srv.db() as con:
                for r in found:
                    if con.execute("SELECT 1 FROM devices WHERE ip=?", (r["ip"],)).fetchone():
                        continue
                    same = con.execute("SELECT ip FROM devices WHERE lower(host)=lower(?)", (r["host"],)).fetchone()
                    if same:   # the same switch on a second management IP (e.g. 192.0.2.2 = 198.51.100.2)
                        _log(f"{r['ip']}: {r['host']} is already in NetDash as {same[0]}; not added again")
                        continue
                    con.execute("INSERT INTO devices VALUES(?,?,?,?,?,?,?,?,?,?)",
                                (r["ip"], r["host"], r["model"] or "FortiSwitch", site or srv.guess_site(r["host"]),
                                 srv.guess_role(r["host"], r["model"]), "Fortinet",
                                 "found by subnet scan", "subnet-scan", ts, ts))
                    with _lock:
                        STATE["added"].append(r)
            _log(f"Added {len(STATE['added'])} new switch(es) to NetDash. The live poll reads them from now on.", "ok")
        else:
            _log("No new FortiSwitch found.")
    except Exception as e:  # noqa: BLE001
        _log(f"Scan failed: {e}", "bad")
    finally:
        with _lock:
            STATE.update(running=False, phase="stopped" if _stop.is_set() else "done", finished=srv.now())
