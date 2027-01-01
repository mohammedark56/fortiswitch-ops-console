"""MAC address tables: which switch port a device is plugged into.

Each switch poll runs `diagnose switch mac-address list` (read-only) and stores one compressed row per
switch: how many addresses every port / trunk has learned, and the addresses themselves for the ports that
have learned few of them. A port with thousands of addresses is an uplink - the device is somewhere behind
it - so those lists are not kept (a core switch alone reports 13 000 entries); a port with a handful is
where the device sits.

locate() answers "where is this IP or MAC": IP -> MAC from the ARP tables (FortiGate poll and imported
scans), MAC -> every polled switch port that has learned it, the port with the fewest addresses first.
"""
import json
import re
import zlib

EDGE_MAX = 48      # ports that learned more addresses than this are treated as uplinks: counted, not listed
_LINE = re.compile(r"MAC:\s*([0-9a-fA-F:]{17})\s+VLAN:\s*(\d+)\s+(?:Port|Trunk):\s*([^\s(]+)")
_cache = {}        # ip -> (at, parsed)


def init(con):
    con.execute("CREATE TABLE IF NOT EXISTS mac_tables(ip TEXT PRIMARY KEY, at TEXT, total INTEGER, data BLOB)")


def parse(text):
    """`diagnose switch mac-address list` -> {"total", "counts": {port: n}, "ports": {port: [[mac, vlan], ...]}}"""
    by = {}
    for m in _LINE.finditer(text or ""):
        by.setdefault(m.group(3), []).append([m.group(1).lower(), int(m.group(2))])
    return {"total": sum(len(v) for v in by.values()), "counts": {p: len(v) for p, v in by.items()},
            "ports": {p: v for p, v in by.items() if len(v) <= EDGE_MAX}}


def store(con, per_ip, at):
    for ip, t in per_ip.items():
        if not t or not t.get("total"):
            continue      # refused or empty output: keep the last good table
        con.execute("INSERT OR REPLACE INTO mac_tables(ip, at, total, data) VALUES(?,?,?,?)",
                    (ip, at, t["total"], zlib.compress(json.dumps({"counts": t["counts"], "ports": t["ports"]},
                                                                  separators=(",", ":")).encode(), 6)))


def table(con, ip):
    r = con.execute("SELECT at, total, data FROM mac_tables WHERE ip=?", (ip,)).fetchone()
    if not r:
        return None
    hit = _cache.get(ip)
    if not hit or hit[0] != r[0]:
        hit = _cache[ip] = (r[0], json.loads(zlib.decompress(r[2])))
    return {"at": r[0], "total": r[1], **hit[1]}


def norm_mac(s):
    h = re.sub(r"[^0-9a-fA-F]", "", s or "")
    return ":".join(h[i:i + 2] for i in range(0, 12, 2)).lower() if len(h) == 12 else None


def arp_maps(con):
    """mac -> {ip}, ip -> [(mac, device ip, interface)] from every stored ARP table."""
    by_mac, by_ip = {}, {}
    for (data,) in con.execute("SELECT data FROM records WHERE category='arp'"):
        a = json.loads(data)
        mac, ip = (a.get("mac") or "").lower(), a.get("arp_ip")
        if mac and ip:
            by_mac.setdefault(mac, set()).add(ip)
            by_ip.setdefault(ip, []).append((mac, a.get("ip"), a.get("interface")))
    return by_mac, by_ip


def device_rows(con, ip):
    """Device page, MAC table tab: the listed (edge) ports with their addresses, and the uplinks as counts."""
    t = table(con, ip)
    if not t:
        return None
    by_mac, _ = arp_maps(con)
    rows = [{"port": p, "mac": mac, "vlan": vlan, "ips": sorted(by_mac.get(mac, ())), "on_port": t["counts"].get(p, 0)}
            for p, lst in t["ports"].items() for mac, vlan in lst]
    return {"at": t["at"], "total": t["total"], "rows": rows,
            "uplinks": sorted(({"port": p, "count": n} for p, n in t["counts"].items() if p not in t["ports"]),
                              key=lambda x: -x["count"])}


def locate(con, q, hosts, lldp, descs):
    """q: an IPv4 address or a MAC in any notation. hosts: ip -> host name. lldp: (switch ip, port) ->
    neighbour text. descs: (switch ip, port) -> port description."""
    q = (q or "").strip()
    by_mac, by_ip = arp_maps(con)
    mac = None if re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", q) else norm_mac(q)
    out = {"query": q, "kind": "mac" if mac else "ip", "macs": [], "interfaces": []}
    if mac:
        macs = [mac]
    else:
        macs = list(dict.fromkeys(m for m, _, _ in by_ip.get(q, [])))
        for (data,) in con.execute("SELECT data FROM records WHERE category='interfaces'"):
            i = json.loads(data)
            if i.get("ip_addr") == q:      # the address belongs to a managed device itself
                out["interfaces"].append({"ip": i["ip"], "host": hosts.get(i["ip"]) or i["ip"], "name": i.get("name")})
    polled = [r[0] for r in con.execute("SELECT ip FROM mac_tables")]
    out["switches_with_tables"] = len(polled)
    for m in macs:
        seen = []
        for sw in polled:
            t = table(con, sw)
            for port, lst in t["ports"].items():
                for mac_, vlan in lst:
                    if mac_ == m:
                        seen.append({"ip": sw, "host": hosts.get(sw) or sw, "port": port, "vlan": vlan,
                                     "on_port": t["counts"].get(port, len(lst)), "at": t["at"],
                                     "desc": descs.get((sw, port), ""), "lldp": lldp.get((sw, port), "")})
        seen.sort(key=lambda s: (s["on_port"], s["host"]))
        if seen:      # the port that learned the fewest addresses is where it is plugged in
            seen[0]["likely"] = True
        arps = [{"device": d, "host": hosts.get(d) or d, "interface": itf, "ip": ip}
                for ip in sorted(by_mac.get(m, ())) for mm, d, itf in by_ip.get(ip, []) if mm == m]
        out["macs"].append({"mac": m, "ips": sorted(by_mac.get(m, ())), "arp": arps, "seen": seen})
    return out
