"""State-change events between network scans.

Every live poll stores one compact snapshot per switch (table scans): port link state,
port-channel members, STP state of each trunk, OSPF neighbours, LLDP neighbours, VRRP,
and optic health. Each new scan is compared with the last good snapshot of the same
switch and every difference becomes a row in table events. Any two scans can also be
compared on demand (compare()).

Severity: down (something broke), warning (degraded or changed), up (recovered), info.
"""
import json
import re
import zlib

SCAN_DAYS = 30      # snapshots kept (about 1 KB per switch per scan, compressed)
EVENT_DAYS = 180

HRANK = {"bad": 3, "warn": 2, "ok": 1, "na": 0}


_ready = False


def init(con):
    """Create the tables once per process (server.init_db calls this at start). It used to run on every
    page request: CREATE ... IF NOT EXISTS still takes the write lock, so the Events page failed with
    "database is locked" whenever a poll was writing."""
    global _ready
    if _ready:
        return
    con.executescript("""
        CREATE TABLE IF NOT EXISTS scans(at TEXT, ip TEXT, host TEXT, ok INTEGER, error TEXT, data BLOB,
                                         PRIMARY KEY(at, ip));
        CREATE INDEX IF NOT EXISTS scans_ip ON scans(ip, at);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, at TEXT, prev_at TEXT, ip TEXT, host TEXT,
                                          name TEXT, sev TEXT, obj TEXT, old TEXT, new TEXT, msg TEXT);
        CREATE INDEX IF NOT EXISTS events_at ON events(at);
        CREATE INDEX IF NOT EXISTS events_ip ON events(ip, at);
    """)
    _ready = True


def _num(p):
    m = re.search(r"(\d+)$", str(p))
    return int(m.group(1)) if m else 0


def snapshot(rec, health):
    """Compact state of one polled switch (rec = live_poll.poll_switch output)."""
    s = {"port": {}, "desc": {}, "trunk": {}, "member": {}, "ospf": {}, "lldp": {}, "vrrp": {}, "sfp": {}}
    for p in rec.get("ports", []):
        s["port"][p["port"]] = [p["status"], p.get("speed", "")]
        if p.get("desc"):
            s["desc"][p["port"]] = p["desc"]
    for x in rec.get("sfp", []):
        s["sfp"][x["port"]] = [health(x.get("status")), x.get("rx"), x.get("module", "")]
        if x.get("description") and x["port"] not in s["desc"]:
            s["desc"][x["port"]] = x["description"]
    for t in rec.get("trunks", []):
        s["trunk"][t["name"]] = t.get("stp_state") or ""
        for p in filter(None, (t.get("active_ports") or "").split(",")):
            s["member"][f"{t['name']}|{p.strip()}"] = "active"
        for b in filter(None, (t.get("blocked_ports") or "").split(",")):
            m = re.match(r"\s*([^()\s]+)\s*\(?([^)]*)\)?", b)
            if m:
                s["member"][f"{t['name']}|{m.group(1)}"] = m.group(2) or "not active"
    for o in rec.get("ospf_neighbors", []):
        s["ospf"][f"{o['neigh_id']}|{o.get('local_interface', '')}"] = o.get("state", "")
    for n in rec.get("lldp_neighbors", []):
        if n.get("local_port"):
            s["lldp"][n["local_port"]] = f"{n.get('neighbor_host', '')} {n.get('neighbor_port', '')}".strip()
    for v in rec.get("vrrp", []):
        s["vrrp"][f"{v.get('interface', '')}|{v.get('vrid', '')}"] = v.get("state", "")
    # firewalls (fw_poll): IPsec tunnels and SD-WAN health-check members
    if rec.get("ipsec") is not None:
        s["ipsec"] = {t["name"]: t["state"] for t in rec["ipsec"]}
    if rec.get("sdwan") is not None:
        s["sla"] = {f"{x['hc']}|{x['member']}": x["state"] for x in rec["sdwan"]}
    return s


def _pack(s):
    return zlib.compress(json.dumps(s, separators=(",", ":")).encode(), 9)


def _unpack(b):
    return json.loads(zlib.decompress(b)) if b else None


def _ospf_up(state):
    st = (state or "").split("/")[0].strip().lower()
    return st in ("full", "2-way")


def diff(old, new, host, names=None):
    """Events between two snapshots of one switch. names: neighbour router-id -> hostname."""
    names = names or {}
    ev = []
    desc = {**old.get("desc", {}), **new.get("desc", {})}
    lab = lambda p: f"{host} - {desc[p]} · {p}" if desc.get(p) else f"{host} · {p}"

    def add(name, sev, obj, o, n, msg):
        ev.append({"name": name, "sev": sev, "obj": obj, "old": o, "new": n, "msg": msg})

    # interfaces: link up / down
    op, np_ = old.get("port", {}), new.get("port", {})
    for p in sorted(set(op) & set(np_), key=_num):
        a, b = op[p][0], np_[p][0]
        if a == "up" and b != "up":
            add("Interface Down", "down", p, a, b, f"{lab(p)} Down")
        elif a != "up" and b == "up":
            add("Interface Up", "up", p, a, b, f"{lab(p)} Up ({np_[p][1]})" if np_[p][1] else f"{lab(p)} Up")
        elif a == b == "up" and op[p][1] != np_[p][1] and op[p][1] and np_[p][1]:
            add("Interface Speed Changed", "warning", p, op[p][1], np_[p][1], f"{lab(p)} speed {op[p][1]} → {np_[p][1]}")

    # port-channel members joining / leaving the bundle
    om, nm = old.get("member", {}), new.get("member", {})
    for k in sorted(set(om) | set(nm)):
        tr, p = k.split("|", 1)
        a, b = om.get(k), nm.get(k)
        if a == "active" and b != "active":
            add("Port-channel Member Down", "down", k, a, b or "removed",
                f"{host} - {tr} · {p} left the bundle" + (f" ({b})" if b else " (no longer in the trunk)"))
        elif a and a != "active" and b == "active":
            add("Port-channel Member Up", "up", k, a, b, f"{host} - {tr} · {p} back in the bundle")

    # spanning tree role / state of each trunk
    ot, nt = old.get("trunk", {}), new.get("trunk", {})
    for t in sorted(set(ot) & set(nt)):
        a, b = ot[t], nt[t]
        if a != b:
            fwd = "FORWARD" in b.upper()
            add("STP State Changed", "up" if fwd and "FORWARD" not in a.upper() else "info" if fwd else "warning",
                t, a, b, f"{host} - {t}: STP {a} → {b}")
    for t in sorted(set(ot) - set(nt)):
        add("Trunk Removed", "warning", t, ot[t], "", f"{host} - {t} no longer configured")
    for t in sorted(set(nt) - set(ot)):
        add("Trunk Added", "info", t, "", nt[t], f"{host} - {t} configured ({nt[t]})")

    # OSPF neighbours
    oo, no = old.get("ospf", {}), new.get("ospf", {})
    for k in sorted(set(oo) | set(no)):
        nid, ifc = k.split("|", 1)
        who = f"{names.get(nid, nid)}" + (f" ({nid})" if names.get(nid) else "")
        a, b = oo.get(k), no.get(k)
        if a is not None and _ospf_up(a) and (b is None or not _ospf_up(b)):
            add("OSPF Neighbor Down", "down", k, a, b or "gone", f"{host} - OSPF neighbour {who} on {ifc}: {a} → {b or 'gone'}")
        elif b is not None and _ospf_up(b) and (a is None or not _ospf_up(a)):
            add("OSPF Neighbor Up", "up", k, a or "", b, f"{host} - OSPF neighbour {who} on {ifc}: {b}")
        elif a and b and a != b and a.split("/")[0] != b.split("/")[0]:
            add("OSPF State Changed", "warning", k, a, b, f"{host} - OSPF neighbour {who} on {ifc}: {a} → {b}")

    # LLDP neighbours
    ol, nl = old.get("lldp", {}), new.get("lldp", {})
    for p in sorted(set(ol) | set(nl), key=_num):
        a, b = ol.get(p), nl.get(p)
        if a and not b:
            add("LLDP Neighbor Lost", "warning", p, a, "", f"{lab(p)}: neighbour {a} no longer seen")
        elif b and not a:
            add("LLDP Neighbor New", "info", p, "", b, f"{lab(p)}: new neighbour {b}")
        elif a and b and a != b:
            add("LLDP Neighbor Changed", "warning", p, a, b, f"{lab(p)}: neighbour {a} → {b}")

    # VRRP
    ov, nv = old.get("vrrp", {}), new.get("vrrp", {})
    for k in sorted(set(ov) & set(nv)):
        if ov[k] != nv[k]:
            ifc, vrid = k.split("|", 1)
            add("VRRP State Changed", "warning", k, ov[k], nv[k], f"{host} - {ifc} VRID {vrid}: {ov[k]} → {nv[k]}")

    # optics
    os_, ns = old.get("sfp", {}), new.get("sfp", {})
    for p in sorted(set(os_) | set(ns), key=_num):
        a, b = os_.get(p), ns.get(p)
        if a and not b:
            add("Transceiver Removed", "warning", p, a[2], "", f"{lab(p)}: {a[2] or 'module'} removed")
        elif b and not a:
            add("Transceiver Inserted", "info", p, "", b[2], f"{lab(p)}: {b[2] or 'module'} inserted")
        elif a and b and a[0] != b[0]:
            rx = lambda x: "LOS" if x[1] is None else f"{x[1]:.2f} dBm"
            worse = HRANK.get(b[0], 0) > HRANK.get(a[0], 0)
            if worse and b[0] == "bad":
                add("Optic Rx Low / LOS", "down", p, a[0], b[0], f"{lab(p)}: Rx {rx(a)} → {rx(b)}")
            elif worse:
                add("Optic Rx High", "warning", p, a[0], b[0], f"{lab(p)}: Rx {rx(a)} → {rx(b)} (above the module's HIGH threshold)")
            else:
                add("Optic Recovered", "up", p, a[0], b[0], f"{lab(p)}: Rx {rx(a)} → {rx(b)}")

    # IPsec tunnels (firewalls)
    oi, ni = old.get("ipsec", {}), new.get("ipsec", {})
    for t in sorted(set(oi) & set(ni)):
        if oi[t] == "up" and ni[t] != "up":
            add("IPsec Tunnel Down", "down", t, oi[t], ni[t], f"{host} - IPsec tunnel {t} down")
        elif oi[t] != "up" and ni[t] == "up":
            add("IPsec Tunnel Up", "up", t, oi[t], ni[t], f"{host} - IPsec tunnel {t} up")
    for t in sorted(set(ni) - set(oi)):
        add("IPsec Tunnel Added", "info", t, "", ni[t], f"{host} - new IPsec tunnel {t} ({ni[t]})")
    for t in sorted(set(oi) - set(ni)):
        add("IPsec Tunnel Removed", "warning", t, oi[t], "", f"{host} - IPsec tunnel {t} no longer configured")

    # SD-WAN health-check members (firewalls)
    oq, nq = old.get("sla", {}), new.get("sla", {})
    for k in sorted(set(oq) & set(nq)):
        hc, mem = k.split("|", 1)
        if oq[k] == "alive" and nq[k] != "alive":
            add("SD-WAN Member Dead", "down", k, oq[k], nq[k], f"{host} - SD-WAN {mem} failed health check {hc}")
        elif oq[k] != "alive" and nq[k] == "alive":
            add("SD-WAN Member Alive", "up", k, oq[k], nq[k], f"{host} - SD-WAN {mem} passes health check {hc} again")
    return ev


def _router_names(con):
    """OSPF router-id (the loopback, also our device key) -> hostname."""
    return {r["ip"]: r["host"] for r in con.execute("SELECT ip, host FROM devices") if r["host"]}


def record(con, at, results, health):
    """Store this scan's snapshots and the events against each switch's previous scan.
    results: ip -> {"ok", "host", "rec" | "error"} from the poller."""
    init(con)
    names = _router_names(con)
    out = []
    for ip, r in results.items():
        host = r.get("host") or ip
        prev = con.execute("SELECT at, ok FROM scans WHERE ip=? ORDER BY at DESC LIMIT 1", (ip,)).fetchone()
        last_ok = con.execute("SELECT at, data FROM scans WHERE ip=? AND ok=1 ORDER BY at DESC LIMIT 1", (ip,)).fetchone()
        if r.get("ok"):
            snap = snapshot(r["rec"], health)
            con.execute("INSERT OR REPLACE INTO scans(at, ip, host, ok, error, data) VALUES(?,?,?,?,?,?)",
                        (at, ip, host, 1, None, _pack(snap)))
            if prev is not None and not prev["ok"]:
                out.append({"ip": ip, "host": host, "prev_at": prev["at"], "name": "Node Reachable", "sev": "up", "obj": "node",
                            "old": "unreachable", "new": "reachable", "msg": f"{host} answers the poll again"})
            if last_ok is not None:
                for e in diff(_unpack(last_ok["data"]), snap, host, names):
                    out.append({"ip": ip, "host": host, "prev_at": last_ok["at"], **e})
        else:
            con.execute("INSERT OR REPLACE INTO scans(at, ip, host, ok, error, data) VALUES(?,?,?,?,?,?)",
                        (at, ip, host, 0, (r.get("error") or "")[:300], None))
            if prev is None or prev["ok"]:
                out.append({"ip": ip, "host": host, "prev_at": prev["at"] if prev else None, "name": "Node Unreachable",
                            "sev": "down", "obj": "node", "old": "reachable", "new": "unreachable",
                            "msg": f"{host} did not answer the poll: {(r.get('error') or 'no reply')[:160]}"})
    con.executemany("INSERT INTO events(at, prev_at, ip, host, name, sev, obj, old, new, msg) VALUES(?,?,?,?,?,?,?,?,?,?)",
                    [(at, e["prev_at"], e["ip"], e["host"], e["name"], e["sev"], e["obj"], e["old"], e["new"], e["msg"]) for e in out])
    # snapshots older than SCAN_DAYS / events older than EVENT_DAYS are pruned once a day by server.maintain()
    return len(out)


def scans(con, limit=None):
    """Every recorded scan, newest first: time, switches answered / polled (index scans_at_ok)."""
    init(con)
    return [dict(r) for r in con.execute(
        "SELECT at, SUM(ok) AS ok, COUNT(*) AS total FROM scans GROUP BY at ORDER BY at DESC"
        + (f" LIMIT {int(limit)}" if limit else ""))]


def recent(con, hours=24, limit=2000):
    init(con)
    rows = con.execute(f"SELECT * FROM events WHERE at >= datetime('now', 'localtime', '-{int(hours)} hours') "
                       "ORDER BY at DESC, id ASC LIMIT ?", (limit,))
    return {"events": [dict(r) for r in rows], "scans": scans(con, 1), "first_scan": (con.execute(
        "SELECT MIN(at) FROM scans").fetchone() or [None])[0]}


def count(con, ip):
    """Events stored for one device (up to EVENT_DAYS back): the device page's Events tab badge."""
    init(con)
    return con.execute("SELECT COUNT(*) FROM events WHERE ip=?", (ip,)).fetchone()[0]


def device(con, ip, hours=168, limit=5000):
    """One device's events for its page, newest first: the last `hours` (at most `limit` rows), a per-day
    count by severity for the activity strip, and how far back its history goes."""
    init(con)
    since = f"-{int(hours)} hours"
    rows = [dict(r) for r in con.execute(
        "SELECT * FROM events WHERE ip=? AND at >= datetime('now', 'localtime', ?) ORDER BY at DESC, id ASC LIMIT ?",
        (ip, since, int(limit) + 1))]
    days = {}
    for d, sev, n in con.execute(
            "SELECT substr(at, 1, 10), sev, COUNT(*) FROM events WHERE ip=? AND at >= datetime('now', 'localtime', ?) "
            "GROUP BY 1, 2", (ip, since)):
        days.setdefault(d, {"day": d, "down": 0, "warning": 0, "up": 0, "info": 0})[sev] = n
    stored, oldest = con.execute("SELECT COUNT(*), MIN(at) FROM events WHERE ip=?", (ip,)).fetchone()
    nscan, first_scan = con.execute("SELECT COUNT(*), MIN(at) FROM scans WHERE ip=?", (ip,)).fetchone()
    return {"events": rows[:limit], "truncated": len(rows) > limit, "hours": int(hours),
            "days": [days[k] for k in sorted(days)], "stored": stored, "oldest": oldest,
            "keep_days": EVENT_DAYS, "device_scans": nscan, "first_scan": first_scan}


def to_csv(rows):
    """Events as CSV text (Excel-friendly: BOM, CRLF)."""
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["time", "previous scan", "device", "ip", "event", "severity", "object", "old", "new", "message"])
    for r in rows:
        w.writerow([r.get("at"), r.get("prev_at") or "", r.get("host"), r.get("ip"), r.get("name"), r.get("sev"),
                    r.get("obj"), r.get("old"), r.get("new"), r.get("msg")])
    return "﻿" + buf.getvalue()


def compare(con, a, b):
    """Changes between scan a (older) and scan b (newer), per switch: each switch's last good
    snapshot at or before each time. Nothing is stored."""
    init(con)
    if a > b:
        a, b = b, a
    names = _router_names(con)
    out = []
    for (ip,) in con.execute("SELECT DISTINCT ip FROM scans WHERE at <= ?", (b,)).fetchall():
        sa = con.execute("SELECT at, ok, host FROM scans WHERE ip=? AND at<=? ORDER BY at DESC LIMIT 1", (ip, a)).fetchone()
        sb = con.execute("SELECT at, ok, host, error FROM scans WHERE ip=? AND at<=? ORDER BY at DESC LIMIT 1", (ip, b)).fetchone()
        if not sb:
            continue
        host = sb["host"] or ip
        if sa and sa["ok"] and not sb["ok"]:
            out.append({"ip": ip, "host": host, "name": "Node Unreachable", "sev": "down", "obj": "node", "old": "reachable",
                        "new": "unreachable", "msg": f"{host} did not answer the poll: {(sb['error'] or 'no reply')[:160]}"})
        elif sa and not sa["ok"] and sb["ok"]:
            out.append({"ip": ip, "host": host, "name": "Node Reachable", "sev": "up", "obj": "node", "old": "unreachable",
                        "new": "reachable", "msg": f"{host} answers the poll again"})
        oa = con.execute("SELECT data FROM scans WHERE ip=? AND ok=1 AND at<=? ORDER BY at DESC LIMIT 1", (ip, a)).fetchone()
        ob = con.execute("SELECT data FROM scans WHERE ip=? AND ok=1 AND at<=? ORDER BY at DESC LIMIT 1", (ip, b)).fetchone()
        if oa and ob:
            out += [{"ip": ip, "host": host, **e} for e in diff(_unpack(oa["data"]), _unpack(ob["data"]), host, names)]
    rank = {"down": 0, "warning": 1, "up": 2, "info": 3}
    out.sort(key=lambda e: (rank.get(e["sev"], 9), e["host"], e["name"]))
    for e in out:
        e["at"] = b
    return {"from": a, "to": b, "events": out}
