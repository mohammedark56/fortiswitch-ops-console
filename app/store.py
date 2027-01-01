"""Store tab: part numbers installed in the network (device models + SFP / QSFP optics, from the polls)
next to the operator's own stock (store_items table, added by hand on the Store page).

GET    /api/store            {installed: [...], items: [...], parts: [...]}
POST   /api/store            add an item        (JSON body, see clean())
PUT    /api/store/<id>       change an item
DELETE /api/store/<id>       remove an item
"""
import json

STATUSES = ["In stock", "Reserved", "Faulty / RMA", "Ordered", "Installed"]
KINDS = ["SFP / optic", "Switch", "Firewall", "Router / radio", "Cable / patch", "Power / PSU", "Other"]
FIELDS = ("part", "kind", "description", "qty", "serials", "location", "status", "notes")

DDL = """CREATE TABLE IF NOT EXISTS store_items(
    id INTEGER PRIMARY KEY, part TEXT NOT NULL, kind TEXT, description TEXT, qty INTEGER NOT NULL DEFAULT 1,
    serials TEXT, location TEXT, status TEXT, notes TEXT, added_at TEXT, updated_at TEXT)"""


def init(con):
    con.execute(DDL)


def clean(d):
    """Validate one item from the page; raises ValueError with a message the page shows."""
    if not isinstance(d, dict):
        raise ValueError("item must be an object")
    out = {}
    for k in FIELDS:
        v = d.get(k, "")
        out[k] = ("" if v is None else str(v)).strip()[:2000 if k in ("serials", "notes") else 200]
    if not out["part"]:
        raise ValueError("part number is required")
    try:
        out["qty"] = int(out["qty"] or 1)
    except ValueError:
        raise ValueError("quantity must be a whole number")
    if not 0 <= out["qty"] <= 100000:
        raise ValueError("quantity must be 0 - 100000")
    if out["status"] not in STATUSES:
        out["status"] = "In stock"
    if out["kind"] not in KINDS:
        out["kind"] = "Other"
    return out


def installed(con):
    """part number -> where it is installed. Devices by model; optics by part number, one per port
    (a QSFP reports one row per lane)."""
    host = {}
    site = {}
    parts = {}

    def add(part, kind, desc, where):
        p = parts.setdefault(part, {"part": part, "kind": kind, "description": desc, "count": 0, "where": []})
        p["count"] += 1
        p["where"].append(where)
        if desc and not p["description"]:
            p["description"] = desc

    for r in con.execute("SELECT ip, host, device_type, site, role FROM devices"):
        host[r["ip"]] = r["host"]
        site[r["ip"]] = r["site"] or "Unknown"
        if r["device_type"]:
            kind = "Firewall" if (r["role"] == "firewall" or "FortiGate" in r["device_type"]) else "Switch"
            add(r["device_type"], kind, "", {"host": r["host"], "ip": r["ip"], "site": r["site"] or "Unknown", "port": ""})
    seen = set()
    for (data,) in con.execute("SELECT data FROM records WHERE category='sfp'"):
        x = json.loads(data)
        part = (x.get("part") or "").strip()
        key = (x.get("ip"), x.get("port"))
        if not part or key in seen:
            continue
        seen.add(key)
        add(part, "SFP / optic", (x.get("module") or "").strip(),
            {"host": host.get(x.get("ip"), x.get("ip")), "ip": x.get("ip"), "port": x.get("port") or "",
             "site": site.get(x.get("ip"), "Unknown"), "label": (x.get("description") or "").strip(), "health": x.get("health") or ""})
    for p in parts.values():
        p["where"].sort(key=lambda w: (w["host"] or "", w["port"]))
    return sorted(parts.values(), key=lambda p: (p["kind"], -p["count"], p["part"]))


def items(con):
    return [dict(r) for r in con.execute("SELECT * FROM store_items ORDER BY part, id")]


def build(con):
    init(con)
    inst, its = installed(con), items(con)
    stock = {}
    for it in its:
        s = stock.setdefault(it["part"].upper(), {"in_stock": 0, "reserved": 0, "faulty": 0, "ordered": 0})
        k = {"In stock": "in_stock", "Reserved": "reserved", "Faulty / RMA": "faulty", "Ordered": "ordered"}.get(it["status"])
        if k:
            s[k] += it["qty"]
    for p in inst:
        p.update(stock.get(p["part"].upper(), {"in_stock": 0, "reserved": 0, "faulty": 0, "ordered": 0}))
    return {"installed": inst, "items": its, "statuses": STATUSES, "kinds": KINDS}


def add(con, d, now):
    init(con)
    v = clean(d)
    cur = con.execute("INSERT INTO store_items(part, kind, description, qty, serials, location, status, notes, added_at,"
                      " updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (*[v[k] for k in FIELDS], now, now))
    return cur.lastrowid


def update(con, item_id, d, now):
    init(con)
    v = clean(d)
    cur = con.execute("UPDATE store_items SET part=?, kind=?, description=?, qty=?, serials=?, location=?, status=?,"
                      " notes=?, updated_at=? WHERE id=?", (*[v[k] for k in FIELDS], now, int(item_id)))
    return cur.rowcount


def delete(con, item_id):
    init(con)
    return con.execute("DELETE FROM store_items WHERE id=?", (int(item_id),)).rowcount
