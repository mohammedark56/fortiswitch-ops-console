"""Read-only SSH poll of the FortiGates for the Firewalls page, every 2 hours.

Same rules as the switch poll (live_poll.py): every command is a get / show / diagnose ... list
(plus the SD-WAN health-check readout), checked against an allow-list before it is sent, and a
firewall that refuses the login is not tried again until the credentials change.

Per firewall: interfaces (address + link state), routing table, ARP, OSPF neighbours,
IPsec tunnel summary and SD-WAN health checks. Results replace that firewall's records,
so the Firewalls map, the device pages and the Events page all use them.

Credentials: env NETDASH_FW_USER / NETDASH_FW_PASS, else "fw_user" / "fw_pass" in
credentials.json, else the switch poll account.
"""
import concurrent.futures
import json
import os
import re
import threading
import time
from datetime import datetime, timedelta

import live_poll

INTERVAL_MIN = 120
WORKERS = 4
SCAN_NAME = "Firewall poll"

COMMANDS = {
    "status": "get system status",
    "intf": "get system interface",
    "phys": "get system interface physical",
    "routes": "get router info routing-table all",
    "ospf": "get router info ospf neighbor",
    "arp": "get system arp",
    "ipsec": "get vpn ipsec tunnel summary",
    "sdwan": "diagnose sys sdwan health-check",
}
SLOW = {"routes": 150, "arp": 90}
# appended to the config backup when the top-level "show" leaves them out (same as the GUI's sync)
CONFIG_EXTRA = ("show firewall policy", "show router static", "show router ospf", "show router bgp")
# the switch allow-list, plus the one read-only diagnose that has no "list" form
EXTRA_SAFE = {"diagnose sys sdwan health-check"}

IP = r"\d+\.\d+\.\d+\.\d+"


def load_fw_creds():
    u, p = os.environ.get("NETDASH_FW_USER"), os.environ.get("NETDASH_FW_PASS")
    if u and p:
        return {"user": u, "pass": p}
    try:
        with open(live_poll.CRED_FILE, encoding="utf-8") as fh:
            c = json.load(fh)
        if c.get("fw_user") and c.get("fw_pass"):
            return {"user": c["fw_user"], "pass": c["fw_pass"]}
    except (OSError, ValueError):
        pass
    return live_poll.load_creds()


def run(shell, cmd, timeout=60):
    if not (live_poll.SAFE.match(cmd) or cmd in EXTRA_SAFE):
        raise ValueError(f"refusing non read-only command: {cmd}")
    _, g = live_poll.gui()
    out = g.read_until_prompt(shell, cmd, timeout=timeout)
    return clean("\n".join(l for l in out.splitlines() if l.strip() != cmd))


def clean(text):
    """Strip paging leftovers and terminal escapes so each line parses on its own."""
    text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)
    text = re.sub(r"--More--", "", text).replace("\r\n", "\n")
    return "\n".join(l.split("\r")[-1] for l in text.split("\n"))


# ---------- parsers (pure: text in, records out) ----------

def parse_status(text):
    ver = re.search(r"Version:\s+(\S+)\s+(v[\d.]+)", text)
    host = re.search(r"Hostname:\s+(\S+)", text)
    return {"host": host.group(1) if host else "",
            "device_type": ver.group(1) if ver else "",
            "version": ver.group(2) if ver else ""}


def parse_interfaces(intf_text, phys_text):
    """get system interface (every interface: address, admin status, type) joined with
    get system interface physical (link state and speed of the real ports)."""
    out = {}
    for name, body in re.findall(r"==\s*\[\s*([^\]]+?)\s*\](.*?)(?=\s*==\s*\[|\Z)", intf_text, re.S):
        ip = re.search(rf"ip:\s+({IP})\s+({IP})", body)
        st = re.search(r"status:\s+(\w+)", body)
        ty = re.search(r"type:\s+(\S+)", body)
        out[name] = {"name": name, "ip_addr": ip.group(1) if ip else "", "netmask": ip.group(2) if ip else "",
                     "status": st.group(1) if st else "", "type": ty.group(1) if ty else ""}
    for name, body in re.findall(r"==\s*\[\s*([^\]]+?)\s*\](.*?)(?=\s*==\s*\[|\Z)", phys_text, re.S):
        if name.lower() in ("onboard",) or "status:" not in body:
            continue
        st = re.search(r"status:\s+(\w+)", body)
        sp = re.search(r"speed:\s+(\S+)", body)
        ip = re.search(rf"ip:\s+({IP})\s+({IP})", body)
        r = out.setdefault(name, {"name": name, "ip_addr": ip.group(1) if ip else "",
                                  "netmask": ip.group(2) if ip else "", "status": "", "type": "physical"})
        r["link"] = (st.group(1) if st else "").lower()
        r["speed"] = sp.group(1) if sp and sp.group(1) != "n/a" else ""
    for r in out.values():
        if r["ip_addr"] == "0.0.0.0":
            r["ip_addr"] = r["netmask"] = ""
    return list(out.values())


def _via(seg):
    """'Site-B tunnel 198.51.100.65, 00:10:51, [1/0]' or '198.51.100.1, wan1, [10/0]'."""
    m = re.match(rf"\s*({IP}),\s*([^,\s]+)", seg)
    if m:
        return m.group(1), m.group(2)
    m = re.match(rf"\s*(\S+)\s+tunnel\s+({IP})", seg)
    if m:
        return m.group(2), m.group(1)
    m = re.match(r"\s*([^,\s]+)", seg)
    return "", m.group(1) if m else ""


def parse_routes(text):
    rows, cur = [], None
    for line in text.splitlines():
        m = re.match(rf"^([A-Z][A-Z0-9*]*(?:\s[A-Z0-9]{{1,2}})?)\s+({IP}/\d+)\s+(.*)$", line)
        if m:
            code, dst, rest = m.group(1).strip(), m.group(2), m.group(3)
            cur = (code, dst)
            if "directly connected" in rest:
                rows.append({"code": code, "destination": dst, "gateway": "0.0.0.0",
                             "interface": rest.split(",")[-1].strip()})
                continue
            v = re.search(r"via\s+(.*)$", rest)
            if v:
                gw, itf = _via(v.group(1))
                rows.append({"code": code, "destination": dst, "gateway": gw, "interface": itf})
            continue
        m = re.match(r"^\s+\[\d+/\d+\]\s+via\s+(.*)$", line)
        if m and cur:
            gw, itf = _via(m.group(1))
            rows.append({"code": cur[0], "destination": cur[1], "gateway": gw, "interface": itf})
    return rows


def parse_arp(text):
    rows = []
    for m in re.finditer(rf"^\s*({IP})\s+\d+\s+([0-9a-fA-F:]{{17}})\s+(\S+)", text, re.M):
        rows.append({"arp_ip": m.group(1), "mac": m.group(2).lower(), "interface": m.group(3)})
    return rows


def parse_ospf(text):
    rows = []
    for m in re.finditer(rf"^\s*({IP})\s+(\d+)\s+(\S+(?:/\s*\S+)?)\s+(\S+)\s+({IP})\s+(\S.*?)\s*$", text, re.M):
        rows.append({"neigh_id": m.group(1), "priority": m.group(2), "state": re.sub(r"\s+", "", m.group(3)),
                     "dead_time": m.group(4), "address": m.group(5), "local_interface": m.group(6)})
    return rows


def parse_ipsec(text):
    rows = []
    for m in re.finditer(rf"^'([^']+)'\s+({IP}|[\w.:-]+?)(?::\d+)?\s+selectors\(total,up\):\s*(\d+)/(\d+)"
                         r"(?:\s+rx\(pkt,err\):\s*(\d+)/(\d+))?(?:\s+tx\(pkt,err\):\s*(\d+)/(\d+))?", text, re.M):
        tot, up = int(m.group(3)), int(m.group(4))
        rows.append({"name": m.group(1), "remote": m.group(2), "sel_total": tot, "sel_up": up,
                     "rx": int(m.group(5) or 0), "tx": int(m.group(7) or 0), "tx_err": int(m.group(8) or 0),
                     "state": "up" if up > 0 else "down"})
    return rows


def parse_sdwan(text):
    rows, hc = [], None
    for line in text.splitlines():
        h = re.match(r"^\s*Health Check\(([^)]+)\)", line)
        if h:
            hc = h.group(1)
            continue
        m = re.match(r"^\s*Seq\((\d+)\s+([^)]+)\):\s*state\((\w+)\)(.*)$", line)
        if m and hc:
            rest = m.group(4)
            num = lambda k: (re.search(k + r"\(([\d.]+)", rest) or [None, None])[1]
            rows.append({"hc": hc, "seq": int(m.group(1)), "member": m.group(2).strip(), "state": m.group(3),
                         "loss": num("packet-loss"), "latency": num("latency"), "jitter": num("jitter")})
    return rows


def poll_firewall(ip, cred, log=lambda *a, **k: None, want_config=False):
    t0 = time.time()
    ssh, shell = live_poll.connect(ip, cred)
    log("info", f"SSH login OK as {cred['user']} ({time.time() - t0:.1f}s)")
    out = {}
    config = None
    try:
        for k, c in COMMANDS.items():
            t1 = time.time()
            out[k] = run(shell, c, timeout=SLOW.get(k, 60))
            log("cmd", f"{c}  ->  {len(out[k].splitlines())} lines, {time.time() - t1:.1f}s")
        if want_config and parse_status(out["status"])["host"]:
            config = live_poll.fetch_config(shell, CONFIG_EXTRA, log)
    finally:
        try:
            ssh.close()
        except Exception:
            pass
    st = parse_status(out["status"])
    if not st["host"]:
        # logged in, but the CLI refuses the commands (FortiOS 7.4 profiles have cli-get / cli-show / cli-diagnose off)
        # - fail the firewall instead of storing empty tables over its last good data
        hint = "Unknown action" in out["status"] and "; FortiOS 7.4: enable cli-get, cli-show and cli-diagnose in its admin profile"
        raise RuntimeError("logged in but the CLI refused the commands" + (hint or f": {out['status'].strip()[:120]}"))
    ifs = parse_interfaces(out["intf"], out["phys"])
    tag = lambda rows: [{"ip": ip, **r} for r in rows]
    rec = {"device": {"ip": ip, "host": st["host"], "device_type": st["device_type"]},
           "version": st["version"], "config": config,
           "interfaces": tag(ifs),
           "routes": tag(parse_routes(out["routes"])),
           "arp": tag(parse_arp(out["arp"])),
           "ospf_neighbors": tag(parse_ospf(out["ospf"])),
           "ipsec": tag(parse_ipsec(out["ipsec"])),
           "sdwan": tag(parse_sdwan(out["sdwan"]))}
    # link state of the real ports, in the shape the Events page compares
    rec["ports"] = [{"port": i["name"], "status": i["link"], "speed": i.get("speed", ""), "desc": ""}
                    for i in ifs if i.get("link")]
    return rec


class FwPoller(live_poll.Poller):
    """The switch poller's log, lock and login back-off, with firewall targets and a 2-hour cycle."""

    def __init__(self, server):
        super().__init__(server)
        self.state.update(interval_min=INTERVAL_MIN, kind="firewalls")

    def status(self):
        c = load_fw_creds()
        paused = bool(getattr(self.s, "POLL_PAUSED", False))
        st = {**self.state, "paused": paused, "configured": bool(c), "user": c["user"] if c else None}
        if paused and not st.get("running"):
            st["next"] = "paused"
        return st

    def targets(self, con):
        known = {r["ip"]: r["host"] for r in con.execute("SELECT ip, host FROM devices")}
        fw = {r["ip"] for r in con.execute("SELECT ip FROM devices WHERE role='firewall'")}
        return [(ip, known.get(ip) or ip) for ip in sorted(fw) if re.match(rf"^{IP}$", ip)]

    def _loop(self):
        # carry on the 2-hour rhythm across restarts instead of polling every firewall at each start
        with self.s.db() as con:
            last = con.execute("SELECT MAX(at) FROM imports WHERE scan_name=?", (SCAN_NAME,)).fetchone()[0]
        wait = 90
        if last:
            due = datetime.strptime(last, "%Y-%m-%d %H:%M:%S") + timedelta(minutes=INTERVAL_MIN)
            wait = max(90, (due - datetime.now()).total_seconds())
            self.state["last_end"] = last
        self.state["next"] = "paused" if getattr(self.s, "POLL_PAUSED", False) else (datetime.now() + timedelta(seconds=wait)).strftime("%Y-%m-%d %H:%M:%S")
        self.wake.wait(wait)
        self.wake.clear()
        while True:
            paused = bool(getattr(self.s, "POLL_PAUSED", False))
            if paused and not self.force_config:
                self.state["next"] = "paused"
            elif load_fw_creds():
                self.cycle()
            if getattr(self.s, "POLL_PAUSED", False):
                self.state["next"] = "paused"
            else:
                self.state["next"] = (datetime.now() + timedelta(minutes=INTERVAL_MIN)).strftime("%Y-%m-%d %H:%M:%S")
            self.wake.wait(INTERVAL_MIN * 60)
            self.wake.clear()

    def cycle(self):
        is_manual = bool(self.force_config)
        if not is_manual and getattr(self.s, "POLL_PAUSED", False):
            return
        if not self.lock.acquire(blocking=False):
            return
        self.stop_req.clear()
        try:
            cred = load_fw_creds()
            tag = live_poll.cred_tag(cred)
            force, self.force_config = self.force_config, False
            with self.s.db() as con:
                targets = self.targets(con)
                cfg_due = live_poll.config_due(con, [ip for ip, _ in targets], force)
            self.state.update(running=True, last_start=self.s.now(), error=None)
            c0 = time.time()
            self.log("cycle", f"Firewall poll started: {len(targets)} FortiGates as {cred['user']}, {WORKERS} at a time")

            def one(t):
                ip, host = t
                L = lambda lvl, m: self.log(lvl, m, ip, host)
                if self.stop_req.is_set():
                    return ip, {"ok": False, "host": host, "error": "poll stopped", "stopped": True}
                if self.auth_blocked.get(ip) == tag:
                    L("warn", "Skipped: login was refused earlier with these credentials (avoids account lockout)")
                    return ip, {"ok": False, "host": host, "auth_skipped": True,
                                "error": "login refused earlier with these credentials; "
                                "not retried so the account is not locked out"}
                t0 = time.time()
                L("info", f"Connecting to {ip}")
                try:
                    rec = poll_firewall(ip, cred, L, want_config=ip in cfg_due)
                    counts = {"intf": len(rec["interfaces"]), "routes": len(rec["routes"]), "arp": len(rec["arp"]),
                              "ospf": len(rec["ospf_neighbors"]), "ipsec": len(rec["ipsec"]),
                              "ipsec_down": sum(1 for t in rec["ipsec"] if t["state"] != "up"),
                              "sla_dead": sum(1 for s in rec["sdwan"] if s["state"] != "alive")}
                    secs = round(time.time() - t0, 1)
                    L("ok", f"Done in {secs}s: {counts['intf']} interfaces, {counts['routes']} routes, {counts['arp']} ARP, "
                            f"{counts['ospf']} OSPF, {counts['ipsec']} IPsec ({counts['ipsec_down']} down), "
                            f"{counts['sla_dead']} SD-WAN members dead")
                    return ip, {"ok": True, "host": rec["device"]["host"] or host, "rec": rec, "secs": secs, "counts": counts}
                except Exception as e:
                    if type(e).__name__ == "AuthenticationException":   # by name, see live_poll.Poller.cycle
                        self.auth_blocked[ip] = tag
                        L("error", f"Login refused for {cred['user']}; this firewall is paused until credentials change")
                    else:
                        L("error", f"Failed after {time.time() - t0:.1f}s: {str(e)[:200]}")
                    return ip, {"ok": False, "host": host, "error": str(e)[:200], "secs": round(time.time() - t0, 1)}

            results = {}
            with concurrent.futures.ThreadPoolExecutor(WORKERS) as ex:
                for ip, r in ex.map(one, targets):
                    results[ip] = r
            if self.stop_req.is_set():
                done = sum(1 for r in results.values() if not r.get("stopped"))
                self.state["skipped"] = "Firewall poll stopped"
                self.log("cycle", f"Firewall poll stopped by request after {done}/{len(results)} FortiGates - nothing stored")
                return
            ok = [r["rec"] for r in results.values() if r["ok"]]
            if ok:
                doc = {"scan_name": SCAN_NAME, "exported_at": self.s.now(), "devices": [r["device"] for r in ok]}
                for cat in ("interfaces", "routes", "arp", "ospf_neighbors", "ipsec", "sdwan"):
                    doc[cat] = [x for r in ok for x in r[cat]]
                doc["device_backups"] = [{"ip": r["device"]["ip"], "config": r["config"]} for r in ok if r["config"]]
                self.s.import_export(doc, f"firewall poll ({cred['user']})")
            ev_results = {ip: r for ip, r in results.items() if not r.get("auth_skipped")}
            if ev_results:
                try:
                    import events
                    with self.s._lock, self.s.db() as con:
                        n_ev = events.record(con, self.s.now(), ev_results, self.s.sfp_health)
                    self.log("cycle", f"Firewall events: {n_ev} state changes since the previous poll")
                except Exception as e:  # noqa: BLE001  (events must never break the poll)
                    self.log("error", f"Firewall events not recorded: {str(e)[:200]}")
            if ok and hasattr(self.s, "after_poll"):
                self.s.after_poll("firewall")
            self.state["devices"] = {ip: {k: v for k, v in r.items() if k not in ("rec", "auth_skipped")} for ip, r in results.items()}
            self.state["last_end"] = self.s.now()
            self.log("cycle", f"Firewall poll finished: {len(ok)}/{len(results)} FortiGates OK in {time.time() - c0:.0f}s"
                     + ("" if len(ok) == len(results) else f", {len(results) - len(ok)} failed"))
        except Exception as e:
            self.state["error"] = str(e)[:300]
            self.log("error", f"Firewall poll cycle error: {str(e)[:300]}")
        finally:
            self.state["running"] = False
            self.lock.release()
