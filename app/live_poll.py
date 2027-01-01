"""Live polling of FortiSwitches over SSH.

Every command sent is read-only (get / show / diagnose ... list) and is checked against an allow-list before it
leaves: nothing here changes a switch.

Main account: env NETDASH_SSH_USER / NETDASH_SSH_PASS, else credentials.json in the data folder. More accounts can
be added on the Polling page (poll_accounts.py). Passwords are never sent to the browser.
"""
import concurrent.futures
import hashlib
import json
import mactable
import os
import poll_accounts
import re
import sys
import threading
import time
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
from paths import DATA  # noqa: E402
CRED_FILE = os.path.join(DATA, "credentials.json")
INTERVAL_MIN = 15
WORKERS = 6  # parallel SSH sessions; kept low so a cycle never looks like a login storm
# a full "show" takes a while, so each device's config backup is refreshed at most this often
# (and on every "Poll now"); the Config tab / Download .conf read that backup
CONFIG_EVERY_H = 6

# Read-only by construction: anything else is refused before it reaches a switch.
SAFE = re.compile(r"^(get|show|diagnose\s+\S+(\s+\S+)*\s+list\b|diagnose\s+switch\s+physical-ports\s+summary$)", re.I)
COMMANDS = {
    "status": "get system status",
    "interfaces": "show system interface",
    "vlans": "show switch vlan",
    "sw_intf": "show switch interface",
    "trunks": "diagnose switch trunk list",
    "stp": "diagnose stp instance list",   # summary list omits non-forwarding ports
    "ospf": "get router info ospf neighbor",
    "vrrp": "get router info vrrp",
    "lldp": "get switch lldp neighbors-detail",
    "mod_status": "get switch modules status",
    "mod_summary": "get switch modules summary",
    "phys_cfg": "show switch physical-port",
    "ports": "diagnose switch physical-ports summary",   # link up / down per port, for the Events page
    "mac": "diagnose switch mac-address list",           # which port has learned which address (mactable.py)
}

_gui = None


def gui():
    """The output parsers (switch_parsers.py)."""
    global _gui
    if _gui is None:
        import switch_parsers as sp
        _gui = (sp, sp.Parsers())
    return _gui


def load_creds():
    u, p = os.environ.get("NETDASH_SSH_USER"), os.environ.get("NETDASH_SSH_PASS")
    if u and p:
        return {"user": u, "pass": p}
    try:
        with open(CRED_FILE, encoding="utf-8") as fh:
            c = json.load(fh)
        if c.get("user") and c.get("pass"):
            return c
    except (OSError, ValueError):
        pass
    try:        # no main account: one added on the Polling page for all switches does its job
        return poll_accounts.first_general()
    except (OSError, ValueError):
        return None


def save_creds(user, password, fw_user=None, fw_pass=None):
    """Switch account; optionally a separate FortiGate account (fw_poll.py). A saved firewall
    account is kept when only the switch account changes."""
    try:
        with open(CRED_FILE, encoding="utf-8") as fh:
            old = json.load(fh)
    except (OSError, ValueError):
        old = {}
    c = {"user": user, "pass": password}
    if fw_user and fw_pass:
        c.update(fw_user=fw_user, fw_pass=fw_pass)
    elif old.get("fw_user") and old.get("fw_pass"):
        c.update(fw_user=old["fw_user"], fw_pass=old["fw_pass"])
    with open(CRED_FILE, "w", encoding="utf-8") as fh:
        json.dump(c, fh)
    if os.name == "nt":  # owner-only access to the file
        import subprocess
        subprocess.run(["icacls", CRED_FILE, "/inheritance:r", "/grant:r", f"{os.environ.get('USERNAME')}:F"],
                       capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def creds_for(ip, cred):
    """Accounts to try on `ip`, in order: those added on the Polling page for its network, the main
    account, then those added for all switches. The same login is listed once."""
    try:
        near, general = poll_accounts.for_ip(ip)
    except (OSError, ValueError):       # unreadable accounts file: the main account still polls
        near, general = [], []
    out = near + ([cred] if cred else [])
    seen = set()
    return [c for c in out + general if not (cred_tag(c) in seen or seen.add(cred_tag(c)))]


def test_login(ip, cred):
    """One login with this account, one read-only command, and out again. Returns the switch's hostname."""
    ssh, shell = connect(ip, cred)
    try:
        m = re.search(r"Hostname:\s+(\S+)", run(shell, "get system status", timeout=30))
        return m.group(1) if m else ""
    finally:
        try:
            shell.send("exit\n")
            time.sleep(0.2)
        except Exception:  # noqa: BLE001
            pass
        ssh.close()


def cred_tag(c):
    return hashlib.sha256(f"{c['user']}\0{c['pass']}".encode()).hexdigest()[:12] if c else ""


class MaxAdminsError(Exception):
    """Login accepted, then refused: the switch has no free admin session."""


def connect(ip, cred, timeout=20):
    import paramiko
    fg, _ = gui()
    if hasattr(paramiko.Transport, "_preferred_pubkeys"):  # legacy host keys on older FortiSwitchOS
        keys = list(paramiko.Transport._preferred_pubkeys)
        for k in ("ssh-rsa", "ssh-dss"):
            if k not in keys:
                keys.append(k)
        paramiko.Transport._preferred_pubkeys = tuple(keys)
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        ssh.connect(ip, username=cred["user"], password=cred["pass"], timeout=timeout,
                    look_for_keys=False, allow_agent=False, banner_timeout=timeout, auth_timeout=timeout)
        shell = ssh.invoke_shell(term=fg.PTY_TERM_SCRAPE, width=fg.PTY_WIDTH, height=fg.PTY_HEIGHT)
        time.sleep(1.5)
        hello = b""
        while shell.recv_ready():
            hello += shell.recv(65535)
        if re.search(rb"maximum number of logged in administrators", hello, re.I) or shell.closed:
            # the password was accepted, then the switch dropped the session: every admin login slot is taken
            # (sessions that were never logged out stay until the switch's admintimeout runs out)
            raise MaxAdminsError("No free admin session: switch says 'Reached maximum number of logged in "
                                 "administrators' (old logins never logged out, held until admintimeout)")
    except Exception:
        ssh.close()
        raise
    return ssh, shell


def run(shell, cmd, timeout=45):
    if not SAFE.match(cmd):
        raise ValueError(f"refusing non read-only command: {cmd}")
    _, g = gui()
    out = g.read_until_prompt(shell, cmd, timeout=timeout)  # pages through --More-- itself
    return "\n".join(l for l in out.splitlines() if l.strip() != cmd)


PROMPT_LINE = re.compile(r"^\S+(\s*\([^)]*\))?\s*[#$]$")  # long hostnames are cut: "WH-ACCESS-SW-0~ $"


def fetch_config(shell, extra=(), log=lambda *a, **k: None):
    """The running configuration ("show"), as the GUI's sync stores it in device_backups. `extra` are
    sections appended when the top-level show leaves them out (FortiGate VDOMs). Returns None when the
    output is cut short (timeout / stall), so a partial config never replaces the last good one."""
    _, g = gui()

    def grab(cmd, timeout):
        if not SAFE.match(cmd):
            raise ValueError(f"refusing non read-only command: {cmd}")
        out = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", g.read_until_prompt(shell, cmd, timeout=timeout))
        lines = [l.split("\r")[-1].replace("--More--", "").rstrip() for l in out.replace("\r\n", "\n").split("\n")]
        return "\n".join(l for l in lines if l.strip() != cmd and not PROMPT_LINE.match(l.strip())).strip()

    t0 = time.time()
    cfg = grab("show", 300)
    if not cfg.startswith(("#config-version", "config ")) or cfg.splitlines()[-1].strip() != "end":
        log("warn", f"Config backup skipped: output incomplete ({len(cfg)} chars), keeping the previous backup")
        return None
    for c in extra:
        sect = c.split(" ", 1)[1]
        if f"config {sect}\n" not in cfg + "\n":
            cfg += "\n\n" + grab(c, 60)
    log("cmd", f"show  ->  config backup, {len(cfg.splitlines())} lines, {time.time() - t0:.1f}s")
    return cfg


def config_due(con, ips, force=False):
    """IPs whose stored config backup is missing or older than CONFIG_EVERY_H."""
    if force:
        return set(ips)
    cut = (datetime.now() - timedelta(hours=CONFIG_EVERY_H)).strftime("%Y-%m-%d %H:%M:%S")
    fresh = {r[0] for r in con.execute("SELECT ip FROM backups WHERE at >= ?", (cut,))}
    return set(ips) - fresh


def poll_switch(ip, cred, log=lambda *a, **k: None, want_config=False):
    """SSH one switch, return records shaped like an *_ai_context.json export."""
    fg, g = gui()
    t0 = time.time()
    ssh, shell = connect(ip, cred)
    log("info", f"SSH login OK as {cred['user']} ({time.time() - t0:.1f}s)")
    out = {}
    try:
        for k, c in COMMANDS.items():
            t1 = time.time()
            out[k] = run(shell, c, timeout=90 if k in ("lldp", "mod_status", "mac") else 45)
            log("cmd", f"{c}  ->  {len(out[k].splitlines())} lines, {time.time() - t1:.1f}s")
            if re.search(r"permission denied|command fail|return code -\d+|unknown action|not allowed", out[k], re.I) \
                    and len(out[k].splitlines()) < 12:
                # refused, usually the admin profile lacks a group (swcoregrp for the switch commands)
                log("warn", f"{c}: refused by the switch ({out[k].strip().splitlines()[-1][:80] if out[k].strip() else 'no output'}) - "
                            f"check the {cred['user']} admin profile (swcoregrp read)")
                out[k] = ""
        config = fetch_config(shell, log=log) if want_config else None
    finally:
        try:
            shell.send("exit\n")       # log out, so the switch frees the admin slot at once
            time.sleep(0.2)
        except Exception:
            pass
        try:
            ssh.close()
        except Exception:
            pass
    st = out["status"]
    hn = re.search(r"Hostname:\s+(\S+)", st)
    ver = re.search(r"Version:\s+(\S+)", st)
    host = hn.group(1) if hn else ""
    rec = {"device": {"ip": ip, "host": host, "device_type": ver.group(1) if ver else ""}, "config": config}

    rec["interfaces"] = [{"ip": ip, "name": n, "ip_addr": d["ip"], "netmask": d["netmask"], "vlanid": d["vlanid"]}
                         for n, d in g.parse_interfaces(out["interfaces"]).items()]
    vl = []
    for vid, body in re.findall(r"edit\s+(\d+)(.*?)(?=next|edit|$)", out["vlans"], re.S):
        m = re.search(r'set\s+description\s+("([^"]+)"|([^\s\n\r]+))', body)
        vl.append({"ip": ip, "vlanid": int(vid), "description": (m.group(2) or m.group(3)) if m else f"VLAN {vid}"})
    rec["vlans"] = vl

    tr = []
    for name, allowed in g.parse_trunks(out["sw_intf"]).items():
        lacp = g.parse_lacp_trunk(out["trunks"], name)
        role, state = g.check_stp_blocked(out["stp"], name)
        tr.append({"ip": ip, "name": name, "allowed_vlans": ",".join(map(str, allowed)),
                   "active_ports": ",".join(lacp["active_ports"]) if lacp else "",
                   "blocked_ports": ",".join(f"{p}({s})" for p, s in lacp["non_active_ports"].items()) if lacp else "",
                   "stp_state": f"{role or 'N/A'}/{state or 'N/A'}"})
    rec["trunks"] = tr

    on = []
    for line in out["ospf"].splitlines():  # same column layout the GUI's sync reads
        p = line.split()
        if len(p) >= 7 and re.match(r"^\d+\.\d+\.\d+\.\d+$", p[0]):
            on.append({"ip": ip, "neigh_id": p[0], "priority": p[1], "state": p[2], "up_time": p[3],
                       "dead_time": p[4], "address": p[5], "local_interface": p[6]})
    rec["ospf_neighbors"] = on
    rec["vrrp"] = [{"ip": ip, **v} for v in g.parse_vrrp_output(out["vrrp"])]
    rec["lldp_neighbors"] = [{"ip": ip, **n} for n in g.parse_lldp_neighbors_detail(out["lldp"])]

    mods = g.parse_modules_status_blocks(out["mod_status"])
    info = g.parse_modules_summary_table(out["mod_summary"])
    descs = g.parse_port_descriptions(out["phys_cfg"])
    sfp = []
    sev = {"ddm_alarm": 3, "ddm_warn": 2, "ddm_ok": 1, "ddm_none": 0}
    for port, m in mods.items():
        meta = info.get(port, {})
        xcvr = meta.get("transceiver", "")
        lanes = []
        for ln in m["lanes"]:  # SFP: one entry; QSFP: one per lane, each judged on its own
            st, tag = g.evaluate_optical_power(ln["tx"], ln["rx"], ln.get("alarm_flags"), meta.get("rx_status", ""),
                                               rx_los=ln["rx_los"], tx_off=ln["tx_off"], transceiver=xcvr)
            lanes.append({"lane": ln["lane"], "tx": ln["tx"], "rx": ln["rx"], "bias": ln["bias"],
                          "rx_los": ln["rx_los"], "tx_off": ln["tx_off"], "status": st, "sev": sev.get(tag, 0)})
        # port-level summary = the weakest lane, so one dark lane on a QSFP is never averaged away
        worst = max(lanes, key=lambda l: (l["sev"], l["rx_los"], -(l["rx"] if l["rx"] is not None else 99)))
        multi = len(lanes) > 1
        hit = [l for l in lanes if l["sev"] == worst["sev"]]
        if not multi or worst["sev"] <= 1:
            status = worst["status"]
        elif len(hit) == len(lanes) and len({l["status"] for l in hit}) == 1:
            status = f"All {len(lanes)} lanes: {worst['status']}"
        else:
            status = "; ".join(f"L{l['lane']} {l['status']}" for l in hit)
        sfp.append({"port": port, "module": f"{meta.get('type') or 'SFP/SFP+'} {xcvr}".strip(),
                    "description": descs.get(port, ""), "temp": m["temp"], "voltage": m["voltage"],
                    "bias": worst["bias"], "tx": worst["tx"], "rx": worst["rx"], "rx_los": worst["rx_los"],
                    "status": status, "part": meta.get("part", ""),
                    "lanes": [{k: v for k, v in l.items() if k != "sev"} for l in lanes] if multi else []})
    rec["sfp"] = sfp
    # link state per port:  "port8  down  8100  1  full  10G  QS, ,  none"
    rec["mac"] = mactable.parse(out.get("mac", ""))
    rec["ports"] = [{"port": m.group(1), "status": m.group(2).lower(), "speed": m.group(3), "desc": descs.get(m.group(1), "")}
                    for m in re.finditer(r"^\s*(\S+)\s+(up|down)\s+\S+\s+\S+\s+\S+\s+(\S+)", out["ports"], re.M | re.I)]
    return rec


class Poller:
    def __init__(self, server):
        self.s = server  # the server module: db(), import_export(), store_sfp(), ...
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.state = {"running": False, "last_start": None, "last_end": None, "next": None,
                      "interval_min": INTERVAL_MIN, "devices": {}, "error": None}
        self.auth_blocked = {}  # ip -> set of cred tags that failed; each is skipped until credentials change
        self.stop_req = threading.Event()   # "Stop poll" button: set while a cycle runs, cleared when the next one starts
        self.force_config = False  # set by "Poll now": that cycle refreshes every config backup

    def log(self, level, msg, ip=None, host=None):
        """Persisted poll log (table poll_log), newest rows kept, shown on the Polling page."""
        try:
            # quiet: a log line changes nothing the cached pages show, so it must not empty the page cache
            with self.s._lock, self.s.db(quiet=True) as con:
                con.execute("INSERT INTO poll_log(at, level, ip, host, msg) VALUES(?,?,?,?,?)",
                            (self.s.now(), level, ip, host, msg))
                con.execute("DELETE FROM poll_log WHERE id <= (SELECT MAX(id) FROM poll_log) - 3000")
        except Exception as e:
            sys.stderr.write(f"[live_poll.log error]: {e}\n")

    def status(self):
        c = load_creds()
        paused = bool(getattr(self.s, "POLL_PAUSED", False))
        st = {**self.state, "paused": paused, "configured": bool(c), "user": c["user"] if c else None}
        if paused and not st.get("running"):
            st["next"] = "paused"
        return st

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name="netdash-poller").start()

    def trigger(self):
        self.force_config = True
        self.wake.set()

    def _loop(self):
        time.sleep(5)
        while True:
            paused = bool(getattr(self.s, "POLL_PAUSED", False))
            if paused and not self.force_config:
                self.state["next"] = "paused"
            elif load_creds():
                self.cycle()
            if getattr(self.s, "POLL_PAUSED", False):
                self.state["next"] = "paused"
            else:
                nxt = datetime.now() + timedelta(minutes=INTERVAL_MIN)
                self.state["next"] = nxt.strftime("%Y-%m-%d %H:%M:%S")
            self.wake.wait(INTERVAL_MIN * 60)
            self.wake.clear()

    def recheck(self, ips):
        """Poll only these switches now, forgetting their earlier refused logins (Recheck button)."""
        if self.lock.locked():
            return False
        for ip in ips:
            self.auth_blocked.pop(ip, None)
        threading.Thread(target=self.cycle, kwargs={"only": set(ips)}, daemon=True, name="netdash-recheck").start()
        return True

    def cycle(self, only=None):
        is_manual = bool(only or self.force_config)
        if not is_manual and getattr(self.s, "POLL_PAUSED", False):
            return
        if not self.lock.acquire(blocking=False):      # one poll at a time in this NetDash
            return
        self.stop_req.clear()       # a "Stop poll" belongs to the poll it was pressed for, never to the next one
        try:
            cred = load_creds()
            tag = cred_tag(cred)
            force = False
            if not only:
                force, self.force_config = self.force_config, False
            with self.s.db() as con:
                targets = [(r["ip"], r["host"]) for r in con.execute(
                    "SELECT ip, host FROM devices WHERE IFNULL(role,'') != 'firewall'") if not only or r["ip"] in only]
                cfg_due = config_due(con, [ip for ip, _ in targets], force)
            if only:
                self.state.update(running=True, error=None)
                self.log("cycle", f"Recheck started: {len(targets)} switch(es) - " + ", ".join(h or ip for ip, h in targets)[:200])
            else:
                self.state.update(running=True, last_start=self.s.now(), error=None)
                self.log("cycle", f"Poll started: {len(targets)} switches as {cred['user']}, {WORKERS} at a time")
            c0 = time.time()
            results = {}

            def one(t):
                ip, host = t
                L = lambda lvl, m: self.log(lvl, m, ip, host)
                if self.stop_req.is_set():      # "Stop poll": switches not started yet are not contacted
                    return ip, {"ok": False, "host": host, "error": "poll stopped", "stopped": True}
                blocked = self.auth_blocked.setdefault(ip, set())
                todo = [c for c in creds_for(ip, cred) if cred_tag(c) not in blocked]
                if not todo:
                    L("warn", "Skipped: login was refused earlier with these credentials (avoids account lockout)")
                    return ip, {"ok": False, "host": host, "auth_skipped": True,
                                "error": "login refused earlier with these credentials; "
                                "not retried so the account is not locked out"}
                t0 = time.time()
                L("info", f"Connecting to {ip}")
                try:
                    rec = None
                    for n, cr in enumerate(todo):
                        try:
                            rec = poll_switch(ip, cr, L, want_config=ip in cfg_due)
                            break
                        except Exception as e:
                            if type(e).__name__ != "AuthenticationException":
                                raise
                            blocked.add(cred_tag(cr))
                            if n == len(todo) - 1:
                                raise
                            L("warn", f"Login refused for {cr['user']}; trying {todo[n + 1]['user']}")
                    counts = {"lldp": len(rec["lldp_neighbors"]), "trunks": len(rec["trunks"]),
                              "ospf": len(rec["ospf_neighbors"]), "vrrp": len(rec["vrrp"]), "sfp": len(rec["sfp"]),
                              "sfp_bad": sum(1 for x in rec["sfp"] if self.s.sfp_health(x["status"]) == "bad")}
                    secs = round(time.time() - t0, 1)
                    L("ok", f"Done in {secs}s: {counts['lldp']} LLDP, {counts['trunks']} trunks, {counts['ospf']} OSPF, "
                            f"{counts['vrrp']} VRRP, {counts['sfp']} SFP ({counts['sfp_bad']} LOW/LOS)")
                    return ip, {"ok": True, "host": rec["device"]["host"] or host, "rec": rec, "secs": secs,
                                "login": cr["user"], "counts": counts}
                except Exception as e:
                    # by name: importing paramiko here would raise again when paramiko itself is what is missing,
                    # and that second error used to abort the whole cycle instead of failing this one switch
                    if type(e).__name__ == "AuthenticationException":
                        L("error", f"Login refused for {cr['user']}; this switch is paused until credentials change")
                    else:
                        L("error", f"Failed after {time.time() - t0:.1f}s: {str(e)[:200]}")
                    return ip, {"ok": False, "host": host, "error": str(e)[:200], "secs": round(time.time() - t0, 1)}

            with concurrent.futures.ThreadPoolExecutor(WORKERS) as ex:
                for ip, r in ex.map(one, targets):
                    results[ip] = r

            if self.stop_req.is_set():
                # a stopped poll stores nothing: the last complete poll stays as it is (and no upload follows)
                done = sum(1 for r in results.values() if not r.get("stopped"))
                self.state["skipped"] = "Poll stopped"
                self.log("cycle", f"Poll stopped by request after {done}/{len(results)} switches - nothing stored, "
                                  "the previous poll's data is kept")
                return
            ok = [r["rec"] for r in results.values() if r["ok"]]
            if ok:
                doc = {"scan_name": "Live poll", "exported_at": self.s.now(),
                       "devices": [r["device"] for r in ok]}
                for cat in ("interfaces", "vlans", "trunks", "ospf_neighbors", "vrrp", "lldp_neighbors"):
                    doc[cat] = [x for r in ok for x in r[cat]]
                doc["device_backups"] = [{"ip": r["device"]["ip"], "config": r["config"]} for r in ok if r["config"]]
                self.s.import_export(doc, f"live poll ({cred['user']})")
                self.s.store_sfp({r["device"]["ip"]: r["sfp"] for r in ok}, "live poll")
                if hasattr(self.s, "store_mac"):
                    self.s.store_mac({r["device"]["ip"]: r.get("mac") for r in ok})
            # state changes against the previous scan (Events page) - ignore switches skipped due to paused credentials
            ev_results = {ip: r for ip, r in results.items() if not r.get("auth_skipped")}
            if ev_results:
                try:
                    import events
                    with self.s._lock, self.s.db() as con:
                        n_ev = events.record(con, self.s.now(), ev_results, self.s.sfp_health)
                    self.log("cycle", f"Events: {n_ev} state changes since the previous scan")
                except Exception as e:  # noqa: BLE001  (events must never break the poll)
                    self.log("error", f"Events not recorded: {str(e)[:200]}")
            if ok and hasattr(self.s, "after_poll"):
                self.s.after_poll("switch")     # findings first-seen, alerts (own thread)
            fresh = {ip: {k: v for k, v in r.items() if k not in ("rec", "auth_skipped")} for ip, r in results.items()}
            n_ok = len(ok)
            if only:        # a recheck updates just its rows of the last cycle
                self.state["devices"] = {**self.state.get("devices", {}), **fresh}
                self.log("cycle", f"Recheck finished: {n_ok}/{len(results)} OK in {time.time() - c0:.0f}s")
            else:
                self.state["devices"] = fresh
                self.state["last_end"] = self.s.now()
                self.log("cycle", f"Poll finished: {n_ok}/{len(results)} switches OK in {time.time() - c0:.0f}s"
                         + ("" if n_ok == len(results) else f", {len(results) - n_ok} failed"))
        except Exception as e:
            self.state["error"] = str(e)[:300]
            self.log("error", f"Poll cycle error: {str(e)[:300]}")
        finally:
            self.state["running"] = False
            self.lock.release()
