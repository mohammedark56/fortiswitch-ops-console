"""Export page: everything the site shows, as one JSON file.

GET /api/export/info                     what can be exported, with record counts (for the page)
GET /api/export?parts=a,b&devices=ip,ip&hours=168
    parts   any of PARTS (default: the ones marked default)
    devices limit per-device data to these IPs (default: all)
    hours   time range for events and history (default 168)

The inventory + per-device tables + config backups use the *_ai_context.json layout, so an export
with those parts can be imported back into NetDash (Devices > Import JSON) or into the GUI.
Config backups hold the switches' full configuration (encrypted passwords, SNMP communities):
they are only included when asked for.
"""
import json

# key: (label, description, on by default)
PARTS = {
    "devices":   ("Inventory", "Every device: IP, host name, model, site, role, notes, record counts.", True),
    "records":   ("Device tables", "Per device: interfaces, VLANs, trunks, OSPF interfaces and neighbours, ARP, routes, VRRP, LLDP, SFP optics.", True),
    "vlans":     ("VLAN summary", "Each VLAN, its names, and which switch carries it under which name.", True),
    "topology":  ("Switch map", "The topology as drawn on the map: switches, links, port-channel members, optics per member, OSPF per link.", True),
    "findings":  ("Findings", "Automatic checks: OSPF, STP-blocked trunks, VRRP conflicts, duplicate IPs, optics alarms.", True),
    "events":    ("Events", "State changes between scans in the chosen time range, and the scan list.", True),
    "history":   ("Link history", "Fibre cuts per link and the Rx readings over the chosen time range.", False),
    "poll":      ("Live poll status", "Last and next poll, per-switch result of the last cycle.", False),
    "backups":   ("Config backups", "Full configuration of each device. Contains encrypted passwords and SNMP settings.", False),
}


def info(con, srv):
    cnt = {r["category"]: r["n"] for r in con.execute("SELECT category, COUNT(*) n FROM records GROUP BY category")}
    devs = [{"ip": d["ip"], "host": d["host"], "role": d["role"], "site": d["site"]} for d in srv.device_list(con)]
    n_ev = con.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='events'").fetchone()[0] and \
        con.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    return {"parts": [{"key": k, "label": v[0], "desc": v[1], "default": v[2]} for k, v in PARTS.items()],
            "devices": devs, "counts": {
                "devices": len(devs), "records": sum(cnt.values()), "by_category": cnt,
                "backups": con.execute("SELECT COUNT(*) FROM backups").fetchone()[0], "events": n_ev}}


def build(con, srv, parts=None, ips=None, hours=168):
    parts = [p for p in (parts or [k for k, v in PARTS.items() if v[2]]) if p in PARTS]
    keep = (lambda ip: ip in ips) if ips else (lambda ip: True)
    doc = {"scan_name": "NetDash export", "exported_at": srv.now(), "parts": parts,
           "filter": {"devices": sorted(ips) if ips else "all", "hours": hours}}
    if "devices" in parts:
        doc["devices"] = [{k: d.get(k) for k in ("ip", "host", "device_type", "site", "role", "vendor", "notes",
                                                  "source", "updated_at", "counts", "has_backup")}
                          for d in srv.device_list(con) if keep(d["ip"])]
    if "records" in parts:
        for c in srv.CATEGORIES:
            doc[c] = [r for r in srv.records(con, c) if keep(r.get("ip"))]
    if "backups" in parts:
        doc["device_backups"] = [{"ip": r[0], "config": r[1], "at": r[2]}
                                 for r in con.execute("SELECT ip, config, at FROM backups") if keep(r[0])]
    if "vlans" in parts:
        doc["vlan_summary"] = [v for v in srv.vlan_summary(con) if not ips or any(o["ip"] in ips for o in v["on"])]
    if "topology" in parts:
        g = srv.diagram(con)
        mine = {n["id"] for n in g["nodes"] if n.get("known") and keep(n["id"])}
        links = [l for l in g["links"] if l["a"] in mine or l["b"] in mine] if ips else g["links"]
        ids = mine | {x for l in links for x in (l["a"], l["b"])} if ips else {n["id"] for n in g["nodes"]}
        doc["switch_map"] = {"nodes": [n for n in g["nodes"] if n["id"] in ids], "links": links,
                             "diagram_file": g.get("diagram_file")}
    if "findings" in parts:
        doc["findings"] = [f for f in srv.findings(con) if keep(f.get("ip"))]
    if "events" in parts:
        import events
        r = events.recent(con, hours, limit=20000)
        doc["events"] = [e for e in r["events"] if keep(e.get("ip"))]
        doc["scans"] = events.scans(con)
    if "history" in parts:
        import history
        h = history.build(con, srv, hours)
        if ips:   # history names links by host
            hosts = {r["host"] for r in con.execute("SELECT ip, host FROM devices") if r["ip"] in ips}
            h["links"] = [l for l in h["links"] if l.get("a") in hosts or l.get("b") in hosts]
        doc["link_history"] = h
    if "poll" in parts:
        st = dict(srv.POLLER.status()) if srv.POLLER else {}
        st.pop("user", None)   # the SSH account name stays out of exports
        doc["poll"] = st
    return doc


def dumps(doc):
    return json.dumps(doc, indent=1, ensure_ascii=False, default=str)
