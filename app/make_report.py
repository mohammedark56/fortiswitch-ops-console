"""Network health report from the latest data in netdash.db.

    python make_report.py                  # both reports: reports/network-report-... and reports/fiber-report-...
    python make_report.py --kind fiber     # one of them (network | fiber); add --no-pdf to skip the PDF

Covers: VLANs allowed on only one end of a trunk, OSPF problems (cost differs per
direction, adjacency not formed, neighbour not Full), and fibre with no light
(inter-switch links, plus ports whose description points at another site).
Read-only: it only reads the database the dashboard already holds.
"""
import datetime
import html
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
from paths import DATA  # noqa: E402
REPORTS = os.path.join(DATA, "reports")
NAME_RE = re.compile(r"^(network|fiber)-report-\d{8}-\d{4,6}\.(html|pdf)$")
KINDS = {"network": "Network report", "fiber": "Fibre report"}
EDGE = next((p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                         r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                         r"C:\Program Files\Google\Chrome\Application\chrome.exe") if os.path.exists(p)), None)

E = html.escape


def los(s):
    return bool(s and (s.get("rx_los") or any(x.get("rx_los") for x in (s.get("lanes") or []))))


def low(s):
    return bool(s and s.get("health") == "bad" and not los(s))


def rx_text(s):
    if not s:
        return "no optics data"
    if los(s):
        return "no light (LOS)"
    if s.get("rx") is None:
        return "no reading"
    return f"{float(s['rx']):.2f} dBm" + (" (low)" if low(s) else "")


def collect(con, server):
    d = server.diagram(con)
    devs = {r["ip"]: dict(r) for r in con.execute("SELECT ip, host, updated_at, source, role FROM devices")}
    # the report is about the switch poll: firewalls have their own 2-hour poll and are not counted here
    sw = {ip: v for ip, v in devs.items() if (v["role"] or "") != "firewall"}

    class _Names(dict):
        # a link can end on a node that is not a switch card (e.g. a firewall such as 192.0.2.201):
        # fall back to the device table, then to the id itself, instead of crashing the whole report
        def __missing__(self, k):
            return (devs.get(k) or {}).get("host") or str(k)

    H = _Names({n["id"]: n["host"] for n in d["nodes"]})
    live = [l for l in d["links"] if l["kind"] != "doc"]
    # the last SWITCH poll. Taking the newest import of any kind made every switch look "not polled" as
    # soon as a firewall poll or a file import finished after it.
    last = (con.execute("SELECT at FROM imports WHERE scan_name='Live poll' ORDER BY id DESC LIMIT 1").fetchone()
            or con.execute("SELECT at FROM imports ORDER BY id DESC LIMIT 1").fetchone())
    poll_at = (last[0] if last else None) or "unknown"
    stale = [dict(host=v["host"] or ip, ip=ip, at=v["updated_at"]) for ip, v in sw.items()
             if v["updated_at"] and v["updated_at"] < poll_at[:16]]

    vlan, oneside = [], []
    for l in live:
        a, b = H[l["a"]], H[l["b"]]
        if l["vlan_check"] == "mismatch":
            vlan.append(dict(a=a, b=b, ta=l["trunk_a"], tb=l["trunk_b"],
                             only_a=server.vlan_ranges(l["vlan_only_a"]), only_b=server.vlan_ranges(l["vlan_only_b"])))
        elif l["vlan_check"] == "one-side":
            oneside.append(dict(a=a, b=b, t=l["trunk_a"] or l["trunk_b"],
                                side=a if l["trunk_a"] else b, plain=b if l["trunk_a"] else a))

    def stp_block(l):
        """Ends where spanning tree keeps the trunk out of forwarding (ALTERNATIVE / BACKUP / DISCARDING)."""
        out = []
        for e in ("a", "b"):
            st = (l.get("stp_" + e) or "").upper()
            if l.get("trunk_" + e) and st and "FORWARD" not in st and "N/A" not in st and not st.startswith("DISABLED"):
                out.append({"host": H[l[e]], "trunk": l["trunk_" + e], "state": l["stp_" + e]})
        return out
    stp = [dict(a=H[l["a"]], b=H[l["b"]], ends=stp_block(l), vlans=server.vlan_ranges(sorted(server.vlan_set(l.get("vlans") or ""))),
                ospf=[o for o in l.get("ospf", [])]) for l in live if stp_block(l)]
    ospf = []
    for l in live:
        for o in l.get("ospf", []):
            if not o["state"]:
                ospf.append(dict(kind="down", a=H[l["a"]], b=H[l["b"]], trunk=l["trunk_a"] or l["trunk_b"], stp=stp_block(l), **o))
            elif o["a_cost"] != o["b_cost"]:
                ospf.append(dict(kind="cost", a=H[l["a"]], b=H[l["b"]], trunk=l["trunk_a"] or l["trunk_b"], **o))
    nbr = []
    for ip, data in con.execute("SELECT ip, data FROM records WHERE category='ospf_neighbors'"):
        n = json.loads(data)
        if not str(n.get("state", "")).startswith("Full"):
            nbr.append(dict(host=H.get(ip, ip), neigh=H.get(n.get("neigh_id"), n.get("neigh_id")), state=n.get("state"),
                            iface=n.get("local_interface")))

    # fibre: members of inter-switch links with no light at either end
    links_dark = []
    for l in live:
        rows = []
        for m in l["members"]:
            sa, sb = m["a_sfp"], m["b_sfp"]
            if los(sa) or los(sb) or low(sa) or low(sb):
                both = (los(sa) or not sa) and (los(sb) or not sb)
                rows.append(dict(pa=m["a_port"] or "-", pb=m["b_port"] or "-", ra=rx_text(sa), rb=rx_text(sb),
                                 missing=bool(m.get("missing")),
                                 verdict="no light either way: fibre cut or not patched" if both and los(sa) and los(sb)
                                 else f"light lost towards {H[l['b']] if (los(sb) or low(sb)) else H[l['a']]} only: one strand / optic"
                                 if (sa and sb) else "no light at the end with optics data"))
        if rows:
            up = sum(1 for m in l["members"] if not m.get("missing"))
            links_dark.append(dict(a=H[l["a"]], b=H[l["b"]], trunk=l["trunk_a"] or l["trunk_b"], rows=rows,
                                   up=up, total=len(l["members"])))

    # ports with a module and no light that are not on an inventoried link: grouped by what the description points at
    used = {(l["a"], m["a_port"]) for l in live for m in l["members"]} | {(l["b"], m["b_port"]) for l in live for m in l["members"]}
    groups = {}
    for ip, data in con.execute("SELECT ip, data FROM records WHERE category='sfp'"):
        s = json.loads(data)
        if (ip, s["port"]) in used or not los(s):
            continue
        desc = (s.get("description") or "").strip()
        dl = desc.lower()
        kind = ("Backbone uplinks (description names a core / distribution switch)" if ("core" in dl or "dis" in dl)
                else "Access links" if "access" in dl
                else "Unlabelled ports (no description, likely spare)" if not desc
                else "Links to other sites")
        groups.setdefault(kind, []).append(dict(host=H.get(ip, ip), port=s["port"], desc=desc or "-",
                                                tx=("off" if s.get("tx_off") or s.get("tx") is None else f"{float(s['tx']):.2f} dBm"),
                                                status=s.get("status") or ""))
    for v in groups.values():
        v.sort(key=lambda r: (r["host"], int("".join(ch for ch in r["port"] if ch.isdigit()) or 0)))
    order = ["Backbone uplinks (description names a core / distribution switch)", "Links to other sites",
             "Access links", "Unlabelled ports (no description, likely spare)"]
    loose = [(k, groups[k]) for k in order if k in groups]
    ok = sum(1 for v in sw.values() if v["updated_at"] and v["updated_at"] >= poll_at[:16])
    pc_down = []
    for ip, data in con.execute("SELECT ip, data FROM records WHERE category='trunks'"):
        t = json.loads(data)
        if str(t.get("stp_state") or "").upper().startswith("DISABLED"):
            pc_down.append(dict(host=H.get(ip, ip), trunk=t.get("name"), ports=t.get("active_ports") or "",
                                blocked=t.get("blocked_ports") or "", state=t.get("stp_state")))
    pc_down.sort(key=lambda x: (x["host"], x["trunk"]))
    cuts, since = [], None
    try:
        import history
        hist = history.build(con, server, 24 * 7)
        since = hist["recording_since"]
        for l in hist["links"]:
            for c in l["cuts"]:
                cuts.append({**c, "a": l["a"], "b": l["b"], "trunk": l["trunk"]})
        cuts.sort(key=lambda c: c["start"], reverse=True)
    except Exception:  # noqa: BLE001  (no history tables yet)
        pass
    return dict(poll_at=poll_at, polled=ok, total=len(sw), stale=stale, vlan=vlan, oneside=oneside,
                ospf=ospf, nbr=nbr, links_dark=links_dark, loose=loose, cuts=cuts, hist_since=since, stp=stp, pc_down=pc_down)


CSS = """
:root{--bg:#f6f7f9;--panel:#fff;--line:#e2e6eb;--text:#151a21;--muted:#5f6b7a;--bad:#c4302b;--bad-bg:#fdecea;--warn:#a8650b;--warn-bg:#fdf3e1;--ok:#17834a;--accent:#2b63c9}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0f1216;--panel:#171b21;--line:#2a3039;--text:#e6e9ee;--muted:#8a94a3;--bad:#f06363;--bad-bg:#3a1d20;--warn:#e0a83c;--warn-bg:#352a17;--ok:#3cc47a;--accent:#6ea8ff}}
:root[data-theme="dark"]{--bg:#0f1216;--panel:#171b21;--line:#2a3039;--text:#e6e9ee;--muted:#8a94a3;--bad:#f06363;--bad-bg:#3a1d20;--warn:#e0a83c;--warn-bg:#352a17;--ok:#3cc47a;--accent:#6ea8ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.5 "Segoe UI",system-ui,sans-serif}
main{max-width:1100px;margin:0 auto;padding:32px 20px 60px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:19px;margin:36px 0 10px}h3{font-size:15px;margin:22px 0 8px;color:var(--muted)}
.sub{color:var(--muted);margin:0 0 20px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:18px 0}
.kpi{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px}.kpi b{display:block;font-size:28px;line-height:1.1}
.kpi span{color:var(--muted);font-size:13px}.kpi.bad b{color:var(--bad)}.kpi.warn b{color:var(--warn)}
.note{background:var(--warn-bg);border-left:3px solid var(--warn);padding:10px 14px;border-radius:0;margin:12px 0;font-size:13.5px}
table{width:100%;border-collapse:collapse;background:var(--panel);border:1px solid var(--line);border-radius:12px;overflow:hidden;font-size:13.5px}
th{text-align:left;font-weight:600;color:var(--muted);padding:9px 12px;border-bottom:1px solid var(--line);font-size:12.5px}
td{padding:8px 12px;border-top:1px solid var(--line);vertical-align:top}tr:first-child td{border-top:0}
.mono{font-family:Consolas,"Courier New",monospace;font-size:12.5px}.bad{color:var(--bad);font-weight:600}.warn{color:var(--warn);font-weight:600}.muted{color:var(--muted)}
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin:12px 0}
.card h4{margin:0 0 4px;font-size:15px}.pill{display:inline-block;border-radius:99px;padding:1px 9px;font-size:12px;font-weight:600}
.pill.bad{background:var(--bad-bg)}.pill.warn{background:var(--warn-bg)}
.fix{margin:8px 0 0;font-size:13px;color:var(--muted)}
footer{margin-top:40px;color:var(--muted);font-size:12.5px}
@page{size:A4;margin:14mm 12mm}
@media print{:root:not(#print-light){--bg:#fff;--panel:#fff;--line:#d9dee5;--text:#151a21;--muted:#5f6b7a;--bad:#b42318;--bad-bg:#fdecea;--warn:#9a5b06;--warn-bg:#fdf3e1;--ok:#17834a;--accent:#2b63c9}
  body{background:#fff;-webkit-print-color-adjust:exact;print-color-adjust:exact;font-size:12px}main{padding:0;max-width:none}
  .kpi,.card,tr,.note{break-inside:avoid}h2{break-after:avoid}h3{break-after:avoid}}
"""


def render(r, kind="network"):
    P = []
    a = P.append
    gen = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    cuts_members = sum(len(x["rows"]) for x in r["links_dark"])
    backbone = next((v for k, v in r["loose"] if k.startswith("Backbone")), [])
    a(f"<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
      f"<title>{KINDS[kind]}</title><style>{CSS}</style></head><body><main>")
    a(f"<h1>{KINDS[kind]}</h1><p class='sub'>From the live poll at <b>{E(r['poll_at'])}</b>, "
      f"{r['polled']} of {r['total']} switches answered. Generated {gen}.</p>")
    for s in r["stale"]:
        a(f"<div class='note'><b>{E(s['host'])}</b> ({E(s['ip'])}) was not polled this time; its data is from {E(s['at'] or 'unknown')}. "
          "Its login was refused on an earlier poll, so the poller does not retry it (to avoid an account lockout).</div>")
    if kind == "fiber":
        sites = next((v for k, v in r["loose"] if k.startswith("Links to other")), [])
        a("<div class='kpis'>"
          f"<div class='kpi bad'><b>{cuts_members}</b><span>inter-switch link members with no light</span></div>"
          f"<div class='kpi bad'><b>{len(backbone)}</b><span>other backbone uplinks with no light</span></div>"
          f"<div class='kpi warn'><b>{len(sites)}</b><span>links to other sites with no light</span></div>"
          f"<div class='kpi warn'><b>{len(r['cuts'])}</b><span>cuts recorded in the last 7 days</span></div></div>")
        render_fiber(r, a)
        a("<footer>Generated by make_report.py from netdash.db. Read-only: no device was contacted to build this report.</footer></main></body></html>")
        return "".join(P)
    a("<div class='kpis'>"
      f"<div class='kpi warn'><b>{len(r['vlan'])}</b><span>trunks with VLANs on one end only</span></div>"
      f"<div class='kpi warn'><b>{len([o for o in r['ospf'] if o['kind']=='cost'])}</b><span>OSPF links with a different cost each way</span></div>"
      f"<div class='kpi bad'><b>{len([o for o in r['ospf'] if o['kind']=='down'])+len(r['nbr'])}</b><span>OSPF adjacencies not up</span></div>"
      f"<div class='kpi'><b>{len(r['oneside'])}</b><span>trunks that cannot be compared</span></div></div>")

    # VLAN
    a("<h2>1. VLAN mismatches</h2><p class='sub'>A VLAN allowed on only one end of a trunk cannot cross that link.</p>")
    if r["vlan"]:
        a("<table><tr><th>Link</th><th>Trunk (each end)</th><th>Allowed on one end only</th><th>Fix (either)</th></tr>")
        for v in r["vlan"]:
            only = []
            fix = []
            if v["only_a"]:
                only.append(f"<span class='warn mono'>{E(v['only_a'])}</span> only on {E(v['a'])}")
                fix.append(f"add {E(v['only_a'])} on {E(v['b'])} {E(v['tb'])}, or remove it from {E(v['a'])}")
            if v["only_b"]:
                only.append(f"<span class='warn mono'>{E(v['only_b'])}</span> only on {E(v['b'])}")
                fix.append(f"add {E(v['only_b'])} on {E(v['a'])} {E(v['ta'])}, or remove it from {E(v['b'])}")
            a(f"<tr><td><b>{E(v['a'])}</b> to <b>{E(v['b'])}</b></td><td class='mono'>{E(v['ta'])}<br>{E(v['tb'])}</td>"
              f"<td>{'<br>'.join(only)}</td><td class='muted'>{'<br>'.join(fix)}</td></tr>")
        a("</table>")
    else:
        a("<p>None. Every trunk carries the same VLANs on both ends.</p>")
    if r["oneside"]:
        a("<h3>Links that cannot be compared</h3><p class='sub'>One end is a port-channel, the other plain ports, so there is no trunk VLAN list on that end.</p>"
          "<table><tr><th>Link</th><th>Port-channel end</th><th>Plain-port end</th></tr>")
        for v in r["oneside"]:
            a(f"<tr><td>{E(v['a'])} to {E(v['b'])}</td><td class='mono'>{E(v['side'])}: {E(v['t'])}</td><td>{E(v['plain'])}</td></tr>")
        a("</table>")

    # OSPF
    a("<h2>2. OSPF mismatches</h2>")
    down = [o for o in r["ospf"] if o["kind"] == "down"]
    cost = [o for o in r["ospf"] if o["kind"] == "cost"]
    a("<h3>Adjacency not formed</h3>")
    if down or r["nbr"]:
        a("<table><tr><th>Link</th><th>VLAN / subnet</th><th>Interfaces</th><th>Finding</th></tr>")
        for o in down:
            if o.get("stp"):
                why = ("<span class='bad'>Spanning tree blocks this trunk</span> on " + ", ".join(
                    f"{E(x['host'])} ({E(x['trunk'])}: {E(x['state'])})" for x in o["stp"]) +
                    f". VLAN {E(str(o['vlan']))} cannot cross a discarding trunk, so the two switches never hear each other's OSPF hellos. "
                    "This trunk is the STP backup path. If this routed link should be up, keep its VLAN off spanning tree for this trunk "
                    "(or carry it on a forwarding path), or accept that OSPF uses the other route until STP fails over.")
            else:
                why = ("<span class='bad'>No OSPF neighbour</span> on either switch for this subnet, while the trunk forwards and the VLAN is "
                       "allowed on both ends. Check OSPF on these interfaces: network / area statement, hello and dead timers, MTU, "
                       "authentication, passive-interface.")
            a(f"<tr><td><b>{E(o['a'])}</b> to <b>{E(o['b'])}</b><br><span class='muted mono'>{E(o['trunk'])}</span></td>"
              f"<td class='mono'>VLAN {E(str(o['vlan']))}<br>{E(o['subnet'])}</td><td class='mono'>{E(o['a_if'])}<br>{E(o['b_if'])}</td>"
              f"<td>{why}</td></tr>")
        for n in r["nbr"]:
            a(f"<tr><td>{E(n['host'])} to {E(str(n['neigh']))}</td><td></td><td class='mono'>{E(n['iface'] or '')}</td>"
              f"<td class='bad'>State {E(n['state'] or '')}</td></tr>")
        a("</table>")
    else:
        a("<p>All expected OSPF adjacencies are Full.</p>")
    a("<h3>Cost differs in each direction</h3><p class='sub'>Traffic may take a different path each way (asymmetric routing).</p>")
    if cost:
        a("<table><tr><th>Link</th><th>VLAN / subnet</th><th>Cost on each end</th><th>State</th></tr>")
        for o in cost:
            a(f"<tr><td><b>{E(o['a'])}</b> to <b>{E(o['b'])}</b><br><span class='muted mono'>{E(o['trunk'])}</span></td>"
              f"<td class='mono'>VLAN {E(str(o['vlan']))}<br>{E(o['subnet'])}</td>"
              f"<td><span class='warn mono'>{E(str(o['a_cost']))}</span> on {E(o['a'])} ({E(o['a_if'])})<br>"
              f"<span class='warn mono'>{E(str(o['b_cost']))}</span> on {E(o['b'])} ({E(o['b_if'])})</td><td class='mono'>{E(o['state'])}</td></tr>")
        a("</table>")
    else:
        a("<p>None.</p>")
    a("<div class='note'>OSPF costs come from the last full export of each switch; the 15-minute poll refreshes the neighbour states, not the costs.</div>")
    a("<h2>3. Trunks blocked by spanning tree</h2><p class='sub'>A trunk in ALTERNATIVE / DISCARDING carries no traffic until STP fails over to it. "
      "Every VLAN on it, including routed OSPF links, is down on this path.</p>")
    if r["stp"]:
        a("<table><tr><th>Link</th><th>Blocked on</th><th>VLANs on the trunk</th><th>OSPF on this trunk</th></tr>")
        for x in r["stp"]:
            a(f"<tr><td><b>{E(x['a'])}</b> to <b>{E(x['b'])}</b></td><td>" +
              "<br>".join(f"{E(e['host'])} <span class='mono'>{E(e['trunk'])}</span>: <span class='warn'>{E(e['state'])}</span>" for e in x["ends"]) +
              f"</td><td class='mono'>{E(x['vlans'] or '-')}</td><td>" +
              ("<br>".join(f"VLAN {E(str(o['vlan']))} {E(o['subnet'])}: " + ("<span class='ok'>" + E(o['state']) + "</span>" if o['state'] else "<span class='bad'>no adjacency</span>")
                           for o in x["ospf"]) or "-") + "</td></tr>")
        a("</table>")
    else:
        a("<p>None. Every trunk is forwarding.</p>")
    a("<footer>Generated by make_report.py from netdash.db. Read-only: no device was contacted to build this report.</footer></main></body></html>")
    return "".join(P)


def _dur(a, b):
    try:
        m = (datetime.datetime.strptime(b, "%Y-%m-%d %H:%M:%S") - datetime.datetime.strptime(a, "%Y-%m-%d %H:%M:%S")).total_seconds() / 60
    except (TypeError, ValueError):
        return ""
    return f"{int(m)} min" if m < 60 else f"{int(m // 60)} h {int(m % 60)} min" if m < 1440 else f"{int(m // 1440)} d {int(m % 1440 // 60)} h"


def render_fiber(r, a):
    a("<h2>1. Port-channels completely down</h2><p class='sub'>Spanning tree reports these trunks as DISABLED: no member port has link, "
      "so nothing crosses them. Usually every fibre of the path is dark (cut or unpatched) or the far end is off.</p>")
    if r["pc_down"]:
        a("<table><tr><th>Switch</th><th>Port-channel</th><th>Member ports</th><th>STP</th></tr>")
        for x in r["pc_down"]:
            a(f"<tr><td>{E(x['host'])}</td><td class='mono'>{E(x['trunk'])}</td><td class='mono'>{E(x['ports'] or x['blocked'] or '-')}</td>"
              f"<td class='bad'>{E(x['state'])}</td></tr>")
        a("</table>")
    else:
        a("<p>None.</p>")
    a("<h2>2. Inter-switch links with no light now</h2>")
    if r["links_dark"]:
        for x in r["links_dark"]:
            a(f"<div class='card'><h4>{E(x['a'])} to {E(x['b'])} <span class='muted mono'>{E(x['trunk'])}</span></h4>"
              f"<span class='pill bad'>{len(x['rows'])} member{'s' if len(x['rows'])>1 else ''} dark</span> "
              f"<span class='muted'>{x['up']} of {x['total']} configured members are up (seen by LLDP)</span>"
              f"<table style='margin-top:10px'><tr><th>{E(x['a'])}</th><th>Rx there</th><th>{E(x['b'])}</th><th>Rx there</th><th>Reading</th></tr>")
            for m in x["rows"]:
                a(f"<tr><td class='mono'>{E(m['pa'])}</td><td class='{'bad' if 'LOS' in m['ra'] or 'low' in m['ra'] else ''}'>{E(m['ra'])}</td>"
                  f"<td class='mono'>{E(m['pb'])}</td><td class='{'bad' if 'LOS' in m['rb'] or 'low' in m['rb'] else ''}'>{E(m['rb'])}</td><td>{E(m['verdict'])}</td></tr>")
            a("</table><p class='fix'>Port pairing between the two ends is by port order where LLDP does not see the member; confirm on the patch panel.</p></div>")
    else:
        a("<p>None. Every inter-switch link member has light.</p>")
    a("<h2>3. Cuts recorded (last 7 days)</h2>")
    a(f"<p class='sub'>From the optics history recorded on every 15-minute poll"
      f"{', since ' + E(r['hist_since']) if r.get('hist_since') else ''}. A cut started between <i>light last seen</i> and "
      "<i>cut detected</i>; members already dark when recording began show <i>before recording</i>.</p>")
    if r["cuts"]:
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        a("<table><tr><th>Link</th><th>Member</th><th>No light at</th><th>Light last seen</th><th>Cut detected</th><th>Restored</th><th>Down for</th></tr>")
        for c in r["cuts"]:
            d = _dur(c["start"], c["end"] or now)
            a(f"<tr><td>{E(c['a'])} to {E(c['b'])}<br><span class='muted mono'>{E(c['trunk'] or '')}</span></td>"
              f"<td class='mono'>{E(c['a_port'] or '-')} / {E(c['b_port'] or '-')}</td><td>{E(', '.join(c['ends']))}</td>"
              f"<td>{E(c['last_light'] or 'before recording')}</td><td class='bad'>{E(c['start'])}</td>"
              f"<td>{E(c['end']) if c['end'] else '<span class=bad>still dark</span>'}</td>"
              f"<td>{d if (c['end'] or c['last_light']) else 'at least ' + d}</td></tr>")
        a("</table>")
    else:
        a("<p>No cuts recorded yet.</p>")
    a("<h2>4. Other ports with no light</h2><p class='sub'>Ports not on an inventoried inter-switch link, grouped by what their description points at.</p>")
    for k, rows in r["loose"]:
        a(f"<h3>{E(k)} ({len(rows)})</h3><table><tr><th>Switch</th><th>Port</th><th>Description</th><th>Tx</th><th>Switch status</th></tr>")
        for s in rows:
            a(f"<tr><td>{E(s['host'])}</td><td class='mono'>{E(s['port'])}</td><td>{E(s['desc'])}</td><td class='mono'>{E(s['tx'])}</td>"
              f"<td class='muted'>{E(s['status'])}</td></tr>")
        a("</table>")


def summary(r):
    return {"poll_at": r["poll_at"], "polled": r["polled"], "total": r["total"], "stale": r["stale"],
            "vlan": len(r["vlan"]), "vlan_oneside": len(r["oneside"]),
            "ospf_cost": len([o for o in r["ospf"] if o["kind"] == "cost"]),
            "ospf_down": len([o for o in r["ospf"] if o["kind"] == "down"]) + len(r["nbr"]), "stp_blocked": len(r["stp"]), "pc_down": len(r["pc_down"]),
            "dark_links": len(r["links_dark"]), "dark_members": sum(len(x["rows"]) for x in r["links_dark"]),
            "dark_ports": {k.split(" (")[0]: len(v) for k, v in r["loose"]}, "cuts_7d": len(r["cuts"]),
            "cuts_open": len([c for c in r["cuts"] if not c["end"]]), "hist_since": r.get("hist_since")}


def to_pdf(html_path, pdf_path):
    """Print the report with headless Edge (installed on every Windows box). It uses its own profile folder,
    so an Edge window you have open is not touched. Edge's launcher returns before the print is written,
    so wait for the file to appear and stop growing."""
    import time
    if not EDGE:
        raise RuntimeError("Microsoft Edge / Chrome not found, cannot print a PDF")
    prof = os.path.join(tempfile.gettempdir(), "netdash-pdf-profile")
    if os.path.exists(pdf_path):
        os.remove(pdf_path)
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={prof}",
                    "--no-pdf-header-footer", f"--print-to-pdf={pdf_path}", "file:///" + html_path.replace("\\", "/")],
                   capture_output=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    last, t0 = -1, time.time()
    while time.time() - t0 < 60:
        size = os.path.getsize(pdf_path) if os.path.exists(pdf_path) else -1
        if size > 1000 and size == last:
            return pdf_path
        last = size
        time.sleep(0.5)
    raise RuntimeError("PDF printing failed (Edge did not write the file)")


def save(con, server, kind="network", pdf=False):
    """Build one report from the database, write reports/<kind>-report-<stamp>.html (and .pdf)."""
    r = collect(con, server)
    os.makedirs(REPORTS, exist_ok=True)
    stem = os.path.join(REPORTS, f"{kind}-report-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    with open(stem + ".html", "w", encoding="utf-8") as fh:
        fh.write(render(r, kind))
    return {"html": stem + ".html", "pdf": to_pdf(stem + ".html", stem + ".pdf") if pdf else None, "summary": summary(r)}


def saved():
    if not os.path.isdir(REPORTS):
        return []
    out = [{"name": f, "size": os.path.getsize(os.path.join(REPORTS, f)),
            "at": datetime.datetime.fromtimestamp(os.path.getmtime(os.path.join(REPORTS, f))).strftime("%Y-%m-%d %H:%M")}
           for f in os.listdir(REPORTS) if NAME_RE.match(f)]
    return sorted(out, key=lambda x: x["name"], reverse=True)


def main():
    sys.path.insert(0, HERE)
    import server  # noqa: E402  (only when run on its own; the web server passes itself in)
    con = sqlite3.connect(os.path.join(DATA, "netdash.db"), timeout=30)
    con.row_factory = sqlite3.Row
    i = sys.argv.index("--kind") + 1 if "--kind" in sys.argv else 0
    kinds = [sys.argv[i]] if 0 < i < len(sys.argv) else list(KINDS)
    if any(k not in KINDS for k in kinds):
        sys.exit("--kind must be one of: " + ", ".join(KINDS))
    for kind in kinds:
        out = save(con, server, kind, pdf="--no-pdf" not in sys.argv)
        r = out["summary"]
        print(out["html"])
        if out["pdf"]:
            print(out["pdf"])
    print(f"VLAN mismatches: {r['vlan']}  OSPF cost differs: {r['ospf_cost']}  OSPF down: {r['ospf_down']}  "
          f"dark inter-switch members: {r['dark_members']}  " + "  ".join(f"{k}: {v}" for k, v in r["dark_ports"].items()))


if __name__ == "__main__":
    main()
