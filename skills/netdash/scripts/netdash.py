"""Read NetDash from the command line (used by the NetDash skill). Read-only: it sends GET requests to the local NetDash.

    python netdash.py status | problems | devices | device | where | vlan | events | fibre | search      (-h for details)
"""
import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

URL = os.environ.get("NETDASH_URL", "http://127.0.0.1:8088").rstrip("/")
if urllib.parse.urlparse(URL).hostname not in ("127.0.0.1", "localhost", "::1"):
    sys.exit("NETDASH_URL must be this computer (127.0.0.1): NetDash is not meant to be reached over the network")
LIMIT = 60
SECTIONS = {"ports": "ports", "interfaces": "interfaces", "vlans": "vlans", "trunks": "trunks", "lldp": "lldp_neighbors",
            "ospf": "ospf_neighbors", "vrrp": "vrrp", "optics": "sfp", "mac": "mac", "events": None}


def get(path, **q):
    u = f"{URL}{path}" + ("?" + urllib.parse.urlencode(q) if q else "")
    try:
        with urllib.request.urlopen(u, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("error")
        except ValueError:
            msg = None
        sys.exit(f"NetDash answered: {msg or e}")
    except OSError:
        sys.exit(f"NetDash is not running at {URL}. Start it with: python app/server.py   (or the demo: python demo/run_demo.py)")


def show(rows, keys=None, limit=LIMIT):
    """One compact JSON object per line, empty fields left out."""
    rows = list(rows)
    for r in rows[:limit]:
        print(json.dumps({k: r.get(k) for k in (keys or r) if r.get(k) not in (None, "", [], {})}, ensure_ascii=False))
    if len(rows) > limit:
        print(f"... {len(rows) - limit} more. Narrow it down with a filter.")
    if not rows:
        print("none")


def find(name):
    devs, q = get("/api/devices"), name.lower()
    hit = [d for d in devs if q in (d["ip"], (d["host"] or "").lower())] or [d for d in devs if q in (d["host"] or "").lower()]
    if len(hit) == 1:
        return hit[0]
    sys.exit(f"{len(hit)} devices match '{name}'" + (": " + ", ".join(d["host"] or d["ip"] for d in hit[:20]) if hit else ". Try: devices"))


def status(a):
    for label, path in (("switches", "/api/poll"), ("firewalls", "/api/fw-poll")):
        s = get(path)
        devs = s.get("devices") or {}
        bad = [{"device": d.get("host") or ip, "ip": ip, "error": d.get("error")} for ip, d in devs.items() if not d.get("ok")]
        print(f"{label}: " + ("no account saved yet" if not s.get("configured") else "polling now" if s.get("running") else
              "polling is stopped" if s.get("paused") else f"last poll {s.get('last_end') or 'never'}, next {s.get('next') or '-'}")
              + (f", {len(devs) - len(bad)}/{len(devs)} answered" if devs else ""))
        if bad:
            show(bad)


def problems(a):
    f = [x for x in get("/api/summary")["findings"] if a.all or not x.get("ack")]
    print(f"{len(f)} findings")
    show(f, ("sev", "kind", "host", "ip", "msg", "since", "ack"))


def devices(a):
    q = (a.text or "").lower()
    show((d for d in get("/api/devices") if q in " ".join(str(d.get(k) or "") for k in ("ip", "host", "device_type", "site", "role", "notes")).lower()),
         ("host", "ip", "device_type", "site", "role", "notes", "updated_at"), 300)


def device(a):
    bad = [s for s in a.sections if s not in SECTIONS]
    if bad:
        sys.exit(f"No section called {', '.join(bad)}. Sections: {', '.join(SECTIONS)}")
    d = find(a.name)
    D = get("/api/device/" + urllib.parse.quote(d["ip"]))
    show([D["device"]], ("host", "ip", "device_type", "site", "role", "notes", "updated_at"))
    print("records:", json.dumps({k: len((D.get(v) or {}).get("rows", []) if k == "mac" else D.get(v) or []) for k, v in SECTIONS.items() if v}))
    for s in a.sections:
        print(f"\n[{s}]")
        if s == "events":
            show(get(f"/api/device/{urllib.parse.quote(d['ip'])}/events", hours=168)["events"], ("at", "sev", "name", "msg"))
        elif s == "ports":
            show((p for p in D.get("ports") or [] if p.get("status") == "up" or p.get("desc")), ("port", "status", "speed", "desc"), 120)
        elif s == "mac":
            show((D.get("mac") or {}).get("rows", []), ("port", "mac", "vlan", "ips"))
        elif s == "optics":
            show(D.get("sfp") or [], ("port", "description", "module", "rx", "tx", "rx_los", "temp", "status"))
        else:
            show([{k: v for k, v in r.items() if k != "ip"} for r in D.get(SECTIONS[s]) or []])


def where(a):
    L = get("/api/locate", q=a.address)
    for i in L["interfaces"]:
        print(f"{L['query']} is an address of a device itself: {i['ip']} interface {i['name']}")
    if not L["macs"] and not L["interfaces"]:
        print(f"{L['query']} is not in any stored ARP or MAC table ({L['switches_with_tables']} switches have one)")
    hosts = {d["ip"]: d["host"] for d in get("/api/devices")}
    for m in L["macs"]:
        print(f"{m['mac']}  {', '.join(m['ips'])}")
        for s in sorted(m["seen"], key=lambda s: not s.get("likely"))[:8]:
            print(f"  {'PLUGGED INTO' if s.get('likely') else 'also seen on'} {hosts.get(s['ip']) or s['ip']} {s['port']}, VLAN {s['vlan']}, "
                  f"{s['on_port']} address(es) on that port, seen {s['at']}" + (f", {s['desc']}" if s.get("desc") else ""))
        if not m["seen"]:
            print("  not learned on an access port of a polled switch")


def vlan(a):
    v = next((v for v in get("/api/vlans") if str(v["vlanid"]) == str(a.id)), None)
    if not v:
        sys.exit(f"No polled switch has VLAN {a.id}")
    print(f"VLAN {a.id}: {' / '.join(v['names']) or 'no name'}, on {len(v['devices'])} switches" + (" (names differ)" if len(v["names"]) > 1 else ""))
    show(v.get("on") or [{"host": h} for h in v["devices"]], ("host", "ip", "name"), 300)
    show([f for f in get("/api/summary")["findings"] if f["kind"] == "VLAN" and re.search(rf"\b{int(a.id)}\b", f["msg"])], ("sev", "host", "msg"))


def events(a):
    q = (a.text or "").lower()
    show((e for e in get("/api/events", hours=a.hours)["events"] if q in f"{e.get('host')} {e.get('name')} {e.get('msg')}".lower()), ("at", "sev", "name", "host", "msg"), 100)


def fibre(a):
    names = {d["ip"]: d["host"] for d in get("/api/devices")}
    H = get("/api/history", hours=a.hours)
    L = H["links"]
    bad = [x for x in L if x.get("cuts") or x.get("dark_now")]
    print(f"{len(bad)} of {len(L)} links went dark in the last {a.hours} hours")
    for x in bad[:LIMIT]:
        print(f"{x.get('a_host') or names.get(x.get('a'), x.get('a'))} <-> {x.get('b_host') or names.get(x.get('b'), x.get('b'))}: "
              f"{len(x.get('cuts') or [])} cut(s){', DARK NOW' if x.get('dark_now') else ''}")
        for c in (x.get("cuts") or [])[:5]:
            print(f"    {c.get('a_port')} - {c.get('b_port')}: dark from {c['start']} " + (f"to {c['end']}" if c.get("end") else "until now"))
    if H.get("other_events"):
        print("\nPorts outside the mapped links that changed:")
        show(H["other_events"], ("at", "host", "port", "description", "state_from", "state_to", "rx"), 20)
    print("\nOptics outside limits now:")
    show([{**s, "host": names.get(s["ip"])} for s in get("/api/sfp") if s.get("health") in ("bad", "warn")], ("host", "port", "description", "rx", "tx", "status"))


def search(a):
    R = get("/api/search", q=a.text, facets=1)
    print(f"{R['total']} matches: {json.dumps(R['categories'])}")
    show({"type": h["category"], "host": h["host"], **{k: v for k, v in h["data"].items() if k != "counts"}} for h in R["hits"])


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="Read NetDash (read-only)")
    sp = p.add_subparsers(dest="cmd", required=True)
    sp.add_parser("status").set_defaults(f=status)
    c = sp.add_parser("problems"); c.add_argument("--all", action="store_true"); c.set_defaults(f=problems)
    c = sp.add_parser("devices"); c.add_argument("text", nargs="?"); c.set_defaults(f=devices)
    c = sp.add_parser("device"); c.add_argument("name"); c.add_argument("sections", nargs="*", help=", ".join(SECTIONS)); c.set_defaults(f=device)
    c = sp.add_parser("where"); c.add_argument("address"); c.set_defaults(f=where)
    c = sp.add_parser("vlan"); c.add_argument("id", type=int); c.set_defaults(f=vlan)
    c = sp.add_parser("events"); c.add_argument("hours", nargs="?", type=int, default=24); c.add_argument("text", nargs="?"); c.set_defaults(f=events)
    c = sp.add_parser("fibre", aliases=["fiber"]); c.add_argument("hours", nargs="?", type=int, default=24); c.set_defaults(f=fibre)
    c = sp.add_parser("search"); c.add_argument("text"); c.set_defaults(f=search)
    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
