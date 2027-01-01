"""NetDash - network inventory dashboard for FortiSwitch and FortiGate networks.

Stdlib only (http.server + sqlite3), plus paramiko for the SSH poll. Data lives in the data folder (paths.py).

    python server.py                      serve on http://127.0.0.1:8088
    python server.py --port 9000
    python server.py --no-poll            serve the stored data without contacting any device
    python server.py --import FILE        import a NetDash JSON export
"""
import argparse
import base64
import csv
import gzip
import html
import io
import json
import os
import re
import shutil
import sqlite3
import ipaddress
import subprocess
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape as xesc
import zlib

import alerts
import confhist
import fw_poll
import live_poll
import mactable

HERE = os.path.dirname(os.path.abspath(__file__))
from paths import DATA  # noqa: E402
DB_PATH = os.path.join(DATA, "netdash.db")
STATIC = os.path.join(HERE, "static")


# Per-device tables carried by the *_ai_context.json exports.
CATEGORIES = ["interfaces", "vlans", "trunks", "ospf_interfaces", "ospf_neighbors",
              "arp", "routes", "vrrp", "lldp_neighbors", "sfp", "ipsec", "sdwan"]

# first part of a hostname -> site name, e.g. WH-ACC-SW-01 -> Warehouse. Change it to match your names.
SITE_NAMES = {"HQ": "Headquarters", "WH": "Warehouse", "PLT": "Plant", "BR": "Branch"}

_lock = threading.Lock()
POLLER = None
FW_POLLER = None  # FortiGates, every 2 hours (fw_poll.py)
PORT = 8088       # the port this server listens on
NO_POLL = False   # started with --no-poll: the pages say "live poll off" instead of waiting for a poll
POLL_PAUSED = False   # "Stop polling" button: pauses timed polls
MANUAL_POLL = False   # --manual-poll: no timer, 'Poll now' polls once
_ping = {}  # ip -> {"up": bool, "rtt": str|None, "at": str}


# ---------------------------------------------------------------- response cache
# Every write goes through db() (see Conn.__exit__) and bumps _GEN, so a cached page is reused only while
# nothing it was built from has changed. CACHE_TTL covers what a counter cannot see: time windows
# ("last 24 hours") and writes by another process (python server.py --import ...).
_GEN = [0]
_cache = {}            # request path + query -> (generation, expires, body, content type)
_cache_lock = threading.Lock()
CACHE_TTL = 60
CACHE_MAX = 64
CACHED_PATHS = {"/api/devices", "/api/summary", "/api/diagram", "/api/sitemap", "/api/firewalls", "/api/history",
                "/api/report/summary", "/api/vlans", "/api/sfp", "/api/topology", "/api/events", "/api/events/scans",
                "/api/events/compare", "/api/export/info", "/api/search", "/api/locate", "/api/config/versions", "/api/config/diff"}


def bump():
    """Stored data (or a ping result) changed: cached pages are rebuilt on their next request."""
    _GEN[0] += 1


def cache_get(key):
    with _cache_lock:
        hit = _cache.get(key)
        if hit and hit[0] == _GEN[0] and hit[1] > time.time():
            return hit
        if hit:
            _cache.pop(key, None)
    return None


def cache_put(key, gen, body, ctype):
    with _cache_lock:
        if gen != _GEN[0]:      # the data changed while this page was being built
            return
        if len(_cache) >= CACHE_MAX:
            for k in sorted(_cache, key=lambda k: _cache[k][1])[:CACHE_MAX // 4]:
                _cache.pop(k, None)
        _cache[key] = (gen, time.time() + CACHE_TTL, body, ctype)


class Conn(sqlite3.Connection):
    """`with db() as con:` commits (or rolls back) AND closes, so no connection is left holding the WAL
    open, and a committed write invalidates the response cache. quiet = poll-log lines, which no cached
    page shows."""
    quiet = False

    def __exit__(self, et, ev, tb):
        wrote = self.in_transaction
        try:
            super().__exit__(et, ev, tb)
        finally:
            self.close()
        if wrote and et is None and not self.quiet:
            bump()
        return False


def db(quiet=False):
    # a poll's import rewrites thousands of rows: wait for it instead of failing with "database is locked"
    con = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30, factory=Conn)
    con.row_factory = sqlite3.Row
    con.quiet = quiet
    con.execute("PRAGMA synchronous=NORMAL")   # WAL: still crash-safe, one fsync per checkpoint instead of per commit
    con.execute("PRAGMA cache_size=-16000")    # 16 MB page cache per connection
    con.execute("PRAGMA temp_store=MEMORY")
    return con


SCHEMA_VERSION = 2
SAMPLES_DDL = ("CREATE TABLE {}(ip TEXT NOT NULL, port TEXT NOT NULL, at TEXT NOT NULL,"
               " state TEXT, rx REAL, tx REAL, PRIMARY KEY(ip, port, at)) WITHOUT ROWID")


def init_db():
    import events
    con = db()
    con.isolation_level = None   # explicit transactions in migrate()
    try:
        con.execute("PRAGMA journal_mode=WAL")  # stored in the file: pages keep reading while a poll writes
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='optics_samples'").fetchone():
            # one row per port per poll: the table that grows fastest, so it is stored as its own index
            con.execute(SAMPLES_DDL.format("optics_samples"))
        _create_tables(con)
        events.init(con)
        confhist.init(con)
        mactable.init(con)
        alerts.init(con)
        con.executescript("""
            CREATE TABLE IF NOT EXISTS finding_acks(key TEXT PRIMARY KEY, note TEXT, at TEXT);
            CREATE TABLE IF NOT EXISTS finding_seen(key TEXT PRIMARY KEY, first_seen TEXT);
        """)
        migrate(con)
        con.execute("BEGIN")
        n = confhist.seed(con)     # first start with config history: today's backups become version 1
        con.execute("COMMIT")
        if n:
            print(f"config history started: {n} device configs stored as their first version")
        keep_open()
    finally:
        con.close()


_KEEPER = None


def keep_open():
    """One connection stays open for the life of the server. Every request and every poll-log line opens
    and closes its own connection; whenever such a connection happened to be the only one, SQLite flushed
    the whole write-ahead log to the database and synced the disk as it closed. On this server's disk that
    made one log line cost about 220 ms instead of 16 ms, and saving anything during a poll queued behind
    them for seconds. A connection that merely stays open (it holds no transaction) prevents that."""
    global _KEEPER
    if _KEEPER is None:
        _KEEPER = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
        _KEEPER.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()


def migrate(con):
    """One-time schema upgrades, tracked in PRAGMA user_version."""
    if con.execute("PRAGMA user_version").fetchone()[0] >= SCHEMA_VERSION:
        return
    t0 = time.time()
    sql = con.execute("SELECT sql FROM sqlite_master WHERE name='optics_samples'").fetchone()[0]
    rebuilt = "WITHOUT ROWID" not in sql.upper()
    con.execute("BEGIN IMMEDIATE")
    try:
        if rebuilt:
            # was: a rowid table + two indexes (about 150 bytes a row). Now the table IS the (ip, port, at)
            # index every history query uses, at well under half the size.
            con.execute(SAMPLES_DDL.format("optics_samples_new"))
            con.execute("INSERT OR REPLACE INTO optics_samples_new(ip, port, at, state, rx, tx) "
                        "SELECT ip, IFNULL(port, ''), at, state, rx, tx FROM optics_samples "
                        "WHERE ip IS NOT NULL AND at IS NOT NULL ORDER BY ip, port, at")
            con.execute("DROP TABLE optics_samples")
            con.execute("ALTER TABLE optics_samples_new RENAME TO optics_samples")
        # latest good snapshot of a switch (port view, events) without walking its failed polls
        con.execute("CREATE INDEX IF NOT EXISTS scans_ok ON scans(ip, at) WHERE ok=1")
        # the scan list (answered / polled per scan) straight from the index, never touching the snapshots
        con.execute("CREATE INDEX IF NOT EXISTS scans_at_ok ON scans(at, ok)")
        # "was this port seen before" and per-port event lookups
        con.execute("CREATE INDEX IF NOT EXISTS ix_oe_port ON optics_events(ip, port, at)")
        con.execute("DROP TABLE IF EXISTS _test_write")
        con.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    con.execute("ANALYZE")
    if rebuilt:
        con.execute("VACUUM")   # hand the space of the old table and its indexes back to the disk
    print(f"database upgraded to schema {SCHEMA_VERSION} in {time.time() - t0:.1f}s")


BACKUP_DIR = os.path.join(DATA, "backups")
BACKUP_KEEP = 14
_BACKUP_RE = re.compile(r"^netdash-\d{4}-\d\d-\d\d\.db\.gz$")


def backup_db(force=False):
    """One compressed copy of the database per day in ./backups; the newest BACKUP_KEEP are kept. The copy is
    taken with SQLite's backup API, so it is consistent even while a poll is writing. Returns the file name,
    or None when today's copy already exists."""
    os.makedirs(BACKUP_DIR, exist_ok=True)
    name = os.path.join(BACKUP_DIR, f"netdash-{datetime.now():%Y-%m-%d}.db.gz")
    if os.path.exists(name) and not force:
        return None
    tmp = name[:-3] + ".tmp"
    src, dst = sqlite3.connect(DB_PATH, timeout=60), sqlite3.connect(tmp)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    with open(tmp, "rb") as fi, gzip.open(name + ".part", "wb", compresslevel=6) as fo:
        shutil.copyfileobj(fi, fo, 1 << 20)
    os.replace(name + ".part", name)
    os.remove(tmp)
    for f in sorted(f for f in os.listdir(BACKUP_DIR) if _BACKUP_RE.match(f))[:-BACKUP_KEEP]:
        os.remove(os.path.join(BACKUP_DIR, f))
    return name


def last_backup():
    try:
        fs = sorted(f for f in os.listdir(BACKUP_DIR) if _BACKUP_RE.match(f))
    except OSError:
        return None
    if not fs:
        return None
    st = os.stat(os.path.join(BACKUP_DIR, fs[-1]))
    return {"file": fs[-1], "at": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M:%S"), "size": st.st_size,
            "count": len(fs), "dir": BACKUP_DIR}


def maintain():
    """Retention and housekeeping, at start and once a day: old samples / snapshots / events go, the query
    planner's statistics are refreshed, the WAL file is folded back into the database and the daily
    backup is taken."""
    import events
    try:
        f = backup_db()
        if f:
            print(f"database backup written: {f}")
    except Exception as e:  # noqa: BLE001 - a failed backup must not stop the housekeeping
        sys.stderr.write(f"[backup] {e}\n")
    try:
        with _lock, db(quiet=True) as con:
            con.execute("DELETE FROM optics_samples WHERE at < datetime('now', 'localtime', ?)", (f"-{HISTORY_DAYS} days",))
            con.execute("DELETE FROM scans WHERE at < datetime('now', 'localtime', ?)", (f"-{events.SCAN_DAYS} days",))
            con.execute("DELETE FROM events WHERE at < datetime('now', 'localtime', ?)", (f"-{events.EVENT_DAYS} days",))
            con.execute("DELETE FROM poll_log WHERE id <= (SELECT MAX(id) FROM poll_log) - 3000")
        con = db()
        try:
            con.execute("PRAGMA optimize")
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            con.close()
    except Exception as e:  # noqa: BLE001 - housekeeping must never stop the server
        sys.stderr.write(f"[maintain] {e}\n")


def _maintain_loop():
    while True:
        maintain()
        time.sleep(24 * 3600)


def _create_tables(con):
        con.executescript("""
        CREATE TABLE IF NOT EXISTS devices(
            ip TEXT PRIMARY KEY, host TEXT, device_type TEXT, site TEXT, role TEXT,
            vendor TEXT, notes TEXT, source TEXT, added_at TEXT, updated_at TEXT);
        CREATE TABLE IF NOT EXISTS records(
            id INTEGER PRIMARY KEY, category TEXT, ip TEXT, data TEXT);
        CREATE INDEX IF NOT EXISTS ix_rec ON records(category, ip);
        CREATE TABLE IF NOT EXISTS backups(ip TEXT PRIMARY KEY, config TEXT, at TEXT);
        CREATE TABLE IF NOT EXISTS imports(
            id INTEGER PRIMARY KEY, scan_name TEXT, exported_at TEXT, file TEXT,
            devices INTEGER, at TEXT);
        CREATE TABLE IF NOT EXISTS kv(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS poll_log(id INTEGER PRIMARY KEY, at TEXT, level TEXT, ip TEXT, host TEXT, msg TEXT);
        CREATE TABLE IF NOT EXISTS optics_events(id INTEGER PRIMARY KEY, at TEXT, ip TEXT, port TEXT,
            state_from TEXT, state_to TEXT, rx REAL, description TEXT);
        CREATE INDEX IF NOT EXISTS ix_oe ON optics_events(at);
        """)


def kv_get(con, key, default=None):
    r = con.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    return json.loads(r[0]) if r else default


def kv_set(con, key, value):
    con.execute("INSERT OR REPLACE INTO kv VALUES(?,?)", (key, json.dumps(value)))


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def guess_site(host):
    h = (host or "").upper()
    return SITE_NAMES.get(h.split("-")[0], h.split("-")[0].title() if h else "")


def guess_role(host, dtype):
    h, t = (host or "").upper(), (dtype or "").upper()
    if "FORTIGATE" in t or "FGT" in h or "FTG" in h:
        return "firewall"
    if "CORE" in h:
        return "core"
    if "DIS" in h:
        return "distribution"
    if "ACC" in h:
        return "access"
    return "switch" if "SWITCH" in t else "other"


def guess_vendor(dtype):
    t = (dtype or "").lower()
    for v in ("forti", "mikrotik", "cisco", "mimosa", "ubiquiti", "huawei", "aruba"):
        if v in t:
            return {"forti": "Fortinet"}.get(v, v.title())
    return ""


# the field every page relies on, per table: a row without it is dropped at import instead of
# breaking the Overview / maps / report later
REQUIRED = {"sfp": "port", "vlans": "vlanid", "trunks": "name", "interfaces": "name", "ospf_interfaces": "name",
            "ospf_neighbors": "neigh_id", "routes": "destination"}


def clean_rows(cat, rows):
    """Rows of one category as the pages expect them (hand-edited or foreign exports can be incomplete)."""
    out = []
    for r in rows:
        if not isinstance(r, dict) or not isinstance(r.get("ip"), str) or not r["ip"]:
            continue
        need = REQUIRED.get(cat)
        if need and r.get(need) in (None, ""):
            continue
        if cat == "sfp":
            r = {"description": "", "status": "", "rx": None, "tx": None, "lane": "-", **r}
            r["description"] = r["description"] or ""
            r["health"] = r.get("health") or sfp_health(r.get("status"))
        elif cat == "vlans":
            if str(r["vlanid"]).isdigit():
                r = {**r, "vlanid": int(r["vlanid"])}
            if r.get("description") is not None:
                r = {**r, "description": str(r["description"])}
        elif cat == "trunks":
            r = {**r, "active_ports": r.get("active_ports") or "", "blocked_ports": r.get("blocked_ports") or ""}
        out.append(r)
    return out


def import_export(doc, filename="upload", merge_newest=False):
    """Merge an *_ai_context.json export. Each device in the file has its
    per-category records replaced; devices not in the file are untouched, and
    manual edits (site/role/notes) survive a re-import.
    merge_newest=True: keeps the newest per-device updated_at and
    never overwrites fuller/newer local device tables with empty or older data."""
    doc = dict(doc)
    doc["devices"] = [d for d in doc.get("devices") or []
                      if isinstance(d, dict) and isinstance(d.get("ip"), str) and d["ip"].strip()]
    for cat in CATEGORIES:
        if doc.get(cat) is not None:
            doc[cat] = clean_rows(cat, doc[cat])
    devs = doc.get("devices") or []
    dev_by_ip = {d["ip"]: d for d in devs if d.get("ip")}
    ips = set(dev_by_ip)
    for cat in CATEGORIES:  # devices referenced only by records still count
        ips |= {r["ip"] for r in doc.get(cat) or [] if r.get("ip")}
    ts = now()
    with _lock, db() as con:
        tombstones = (kv_get(con, "deleted_devices") or {}) if merge_newest else {}
        if tombstones:
            def _is_dead(ip, upd=""):
                t = tombstones.get(ip)
                if not t:
                    return False
                rep = t.get("replaced_by")
                if rep and con.execute("SELECT 1 FROM devices WHERE ip=?", (rep,)).fetchone():
                    return True
                return not upd or str(t.get("at") or "") >= str(upd)[:19]
            devs = [d for d in devs if not _is_dead(d.get("ip"), d.get("updated_at") or doc.get("exported_at"))]
            dev_by_ip = {d["ip"]: d for d in devs if d.get("ip")}
            dead_ips = {ip for ip in ips if _is_dead(ip, doc.get("exported_at"))}
            if dead_ips:
                for cat in CATEGORIES:
                    if doc.get(cat) is not None:
                        doc[cat] = [r for r in doc[cat] if r.get("ip") not in dead_ips]
                if doc.get("device_backups"):
                    doc["device_backups"] = [b for b in doc["device_backups"] if b.get("ip") not in dead_ips]
                ips -= dead_ips
        local_upd = {r["ip"]: str(r["updated_at"] or "") for r in con.execute("SELECT ip, updated_at FROM devices")} if merge_newest else {}
        for d in devs:
            ip = d.get("ip")
            if not ip:
                continue
            row = con.execute("SELECT * FROM devices WHERE ip=?", (ip,)).fetchone()
            host, dtype = str(d.get("host") or ""), str(d.get("device_type") or "")
            if merge_newest:
                inc_upd = str(d.get("updated_at") or doc.get("exported_at") or "").replace("T", " ")[:19]
                if row:
                    cur_upd = str(row["updated_at"] or "")
                    newer = not cur_upd or (inc_upd and inc_upd >= cur_upd)
                    best_upd = max(cur_upd, inc_upd) if (cur_upd or inc_upd) else ts
                    nhost = (host if newer and host else row["host"]) or host
                    ndtype = (dtype if newer and dtype else row["device_type"]) or dtype
                    nsite = row["site"] or str(d.get("site") or "") or guess_site(nhost)
                    nrole = row["role"] or str(d.get("role") or "") or guess_role(nhost, ndtype)
                    nvendor = row["vendor"] or str(d.get("vendor") or "") or guess_vendor(ndtype)
                    nnotes = (str(d.get("notes") or "") if (newer and d.get("notes")) else "") or row["notes"] or str(d.get("notes") or "")
                    nsrc = filename if (inc_upd and inc_upd > cur_upd) else (row["source"] or filename)
                    if (nhost, ndtype, nsite, nrole, nvendor, nnotes, nsrc, best_upd) != (
                        row["host"], row["device_type"], row["site"], row["role"], row["vendor"], row["notes"], row["source"], row["updated_at"]
                    ):
                        con.execute("UPDATE devices SET host=?, device_type=?, site=?, role=?, vendor=?, notes=?, source=?, updated_at=? WHERE ip=?",
                                    (nhost, ndtype, nsite, nrole, nvendor, nnotes, nsrc, best_upd, ip))
                else:
                    added = str(d.get("added_at") or inc_upd or ts).replace("T", " ")[:19]
                    con.execute("INSERT INTO devices VALUES(?,?,?,?,?,?,?,?,?,?)",
                                (ip, host, dtype, str(d.get("site") or "") or guess_site(host),
                                 str(d.get("role") or "") or guess_role(host, dtype),
                                 str(d.get("vendor") or "") or guess_vendor(dtype),
                                 str(d.get("notes") or ""), filename, added, inc_upd or ts))
            elif row:
                con.execute("UPDATE devices SET host=?, device_type=?, source=?, updated_at=?,"
                            " vendor=COALESCE(NULLIF(vendor,''),?) WHERE ip=?",
                            (host or row["host"], dtype or row["device_type"], filename, ts,
                             guess_vendor(dtype), ip))
            else:
                con.execute("INSERT INTO devices VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (ip, host, dtype, guess_site(host), guess_role(host, dtype),
                             guess_vendor(dtype), "", filename, ts, ts))
        for cat in CATEGORIES:
            rows = doc.get(cat)
            if rows is None:
                continue
            if merge_newest:
                by_ip = {}
                for r in rows:
                    if r.get("ip"):
                        by_ip.setdefault(r["ip"], []).append(r)
                have_cnt = dict(con.execute("SELECT ip, COUNT(*) FROM records WHERE category=? GROUP BY ip", (cat,)).fetchall())
                cur_rows_cache = {}
                for ip, rlist in by_ip.items():
                    inc_upd = str((dev_by_ip.get(ip) or {}).get("updated_at") or doc.get("exported_at") or "").replace("T", " ")[:19]
                    cur_upd = local_upd.get(ip, "")
                    # Never replace newer local records with an older device snapshot, and skip rewriting identical rows
                    if have_cnt.get(ip, 0) == 0 or not cur_upd or (inc_upd and inc_upd >= cur_upd):
                        existing = [json.loads(x[0]) for x in con.execute("SELECT data FROM records WHERE category=? AND ip=?", (cat, ip))]
                        if existing != rlist:
                            con.execute("DELETE FROM records WHERE category=? AND ip=?", (cat, ip))
                            con.executemany("INSERT INTO records(category, ip, data) VALUES(?,?,?)",
                                            [(cat, ip, json.dumps(r)) for r in rlist])
            else:
                touched = {r.get("ip") for r in rows} | ips
                con.executemany("DELETE FROM records WHERE category=? AND ip=?",
                                [(cat, ip) for ip in touched])
                con.executemany("INSERT INTO records(category, ip, data) VALUES(?,?,?)",
                                [(cat, r.get("ip"), json.dumps(r)) for r in rows])
        # newest backup wins: re-importing an older scan never replaces a newer config (live poll or import)
        fb_map = kv_get(con, "parsed_cfg_fallback") or {}
        fb_dirty = False
        for b in doc.get("device_backups") or []:
            if isinstance(b, dict) and b.get("ip") and isinstance(b.get("config"), str) and b["config"]:
                at = str(b.get("at") or doc.get("exported_at") or ts).replace("T", " ")[:19]
                con.execute("INSERT INTO backups VALUES(?,?,?) ON CONFLICT(ip) DO UPDATE SET"
                            " config=excluded.config, at=excluded.at WHERE excluded.at >= IFNULL(backups.at, '')",
                            (b["ip"], b["config"], at))
                if b["ip"] in fb_map:
                    fb_map.pop(b["ip"], None)
                    fb_dirty = True
                cur = con.execute("SELECT at FROM backups WHERE ip=?", (b["ip"],)).fetchone()
                ch = confhist.store(con, b["ip"], b["config"], at) if cur and cur[0] == at else None
                if ch and not ch["first"]:      # a real change since the previous backup: it goes to Events (and alerts)
                    host = (con.execute("SELECT host FROM devices WHERE ip=?", (b["ip"],)).fetchone() or [None])[0] or b["ip"]
                    con.execute("INSERT INTO events(at, prev_at, ip, host, name, sev, obj, old, new, msg) VALUES(?,?,?,?,?,?,?,?,?,?)",
                                (ts, None, b["ip"], host, "Config Changed", "warning", "config", "", f"+{ch['added']} -{ch['removed']}",
                                 f"{host} - configuration changed: {ch['added']} line(s) added, {ch['removed']} removed"))
        if fb_dirty:
            kv_set(con, "parsed_cfg_fallback", fb_map)
        con.execute("INSERT INTO imports(scan_name, exported_at, file, devices, at) VALUES(?,?,?,?,?)",
                    (doc.get("scan_name"), doc.get("exported_at"), filename, len(devs), ts))
        # a 15-minute / 2-hour poll would grow the import log forever; keep the last few of each
        for sn in ("Live poll", fw_poll.SCAN_NAME):
            con.execute("DELETE FROM imports WHERE scan_name=? AND id NOT IN "
                        "(SELECT id FROM imports WHERE scan_name=? ORDER BY id DESC LIMIT 5)", (sn, sn))
    return {"devices": len(devs), "scan_name": doc.get("scan_name"),
            "records": {c: len(doc.get(c) or []) for c in CATEGORIES}}


def records(con, cat, ip=None):
    q, a = "SELECT data FROM records WHERE category=?", [cat]
    if ip:
        q += " AND ip=?"
        a.append(ip)
    return [json.loads(r[0]) for r in con.execute(q, a)]


def vlan_summary(con):
    """Each VLAN: its names, the switches that have it, and each switch's own name for it."""
    hosts = {r["ip"]: r["host"] for r in con.execute("SELECT ip, host FROM devices")}
    agg = {}
    for v in records(con, "vlans"):
        if v.get("vlanid") is None or not v.get("ip"):   # a half-filled row in an imported file
            continue
        a = agg.setdefault(v["vlanid"], {"vlanid": v["vlanid"], "names": set(), "devices": [], "on": []})
        if v.get("description"):
            a["names"].add(str(v["description"]))
        host = hosts.get(v["ip"]) or v["ip"]
        a["devices"].append(host)
        a["on"].append({"host": host, "ip": v["ip"], "name": v.get("description") or ""})
    # imports may carry the id as text ("20"): sort by number, never compare int with str
    return sorted(({**a, "names": sorted(a["names"])} for a in agg.values()),
                  key=lambda a: (not str(a["vlanid"]).isdigit(), int(a["vlanid"]) if str(a["vlanid"]).isdigit() else 0,
                                 str(a["vlanid"])))


def device_list(con):
    counts = {}
    for r in con.execute("SELECT ip, category, COUNT(*) n FROM records GROUP BY ip, category"):
        counts.setdefault(r["ip"], {})[r["category"]] = r["n"]
    bk = {r[0] for r in con.execute("SELECT ip FROM backups")}
    out = []
    for d in con.execute("SELECT * FROM devices"):
        d = dict(d)
        d["counts"] = counts.get(d["ip"], {})
        d["has_backup"] = d["ip"] in bk
        d["ping"] = _ping.get(d["ip"])
        out.append(d)
    out.sort(key=lambda d: tuple(int(x) if x.isdigit() else 0 for x in d["ip"].split(".")))
    return out


def _dbm(v):
    try:
        return f"{float(v):.2f} dBm"
    except (TypeError, ValueError):
        return "no reading"


def findings(con):
    hosts = {r["ip"]: r["host"] for r in con.execute("SELECT ip, host FROM devices")}
    f = []
    for n in records(con, "ospf_neighbors"):
        if not str(n.get("state", "")).startswith("Full"):
            f.append({"sev": "high", "ip": n["ip"], "kind": "OSPF",
                      "obj": f"{n.get('neigh_id')}|{str(n.get('local_interface') or '').split(':')[0]}",
                      "msg": f"Neighbor {n.get('neigh_id')} via {n.get('local_interface')} is {n.get('state')}"})
    for t in records(con, "trunks"):
        if t.get("blocked_ports"):
            f.append({"sev": "med", "ip": t["ip"], "kind": "STP", "obj": t["name"],
                      "msg": f"Trunk {t['name']} has blocked ports: {t['blocked_ports']} ({t.get('stp_state')})"})
        if not t.get("active_ports"):
            f.append({"sev": "high", "ip": t["ip"], "kind": "Trunk", "obj": t["name"],
                      "msg": f"Trunk {t['name']} has no active members"})
    groups = {}
    for v in records(con, "vrrp"):
        groups.setdefault((v.get("vrid"), v.get("vrip")), []).append(v)
    for (vrid, vrip), members in groups.items():
        masters = [m for m in members if str(m.get("state")).upper() == "MASTER"]
        names = ", ".join(f"{hosts.get(m['ip'], m['ip'])}={m.get('state')}" for m in members)
        if len(masters) > 1:
            f.append({"sev": "high", "ip": masters[0]["ip"], "kind": "VRRP", "obj": f"{vrid}|{vrip}",
                      "msg": f"VRID {vrid} {vrip}: {len(masters)} masters (split-brain?) — {names}"})
        elif not masters:
            f.append({"sev": "high", "ip": members[0]["ip"], "kind": "VRRP", "obj": f"{vrid}|{vrip}",
                      "msg": f"VRID {vrid} {vrip}: no master — {names}"})
    seen = {}
    for i in records(con, "interfaces"):
        a = i.get("ip_addr")
        if a and a != "0.0.0.0":
            seen.setdefault(a, []).append(i)
    vrips = {v.get("vrip") for v in records(con, "vrrp")}
    for a, lst in seen.items():
        devs = {x["ip"] for x in lst}
        if len(devs) > 1 and a not in vrips:
            f.append({"sev": "med", "ip": lst[0]["ip"], "kind": "IP", "obj": a,
                      "msg": f"{a} configured on {len(devs)} devices: "
                             + ", ".join(f"{hosts.get(x['ip'], x['ip'])}/{x['name']}" for x in lst)})
    linked = {(n["ip"], n.get("local_port")) for n in records(con, "lldp_neighbors")}
    for t in records(con, "trunks"):
        for prt in re.findall(r"port\d+", (t.get("active_ports") or "") + "," + (t.get("blocked_ports") or "")):
            linked.add((t["ip"], prt))
    for o in records(con, "sfp"):
        # LOS on an SFP in an unused, undescribed port is just an empty fibre slot — skip it
        in_use = (o["ip"], o.get("port")) in linked
        health = o.get("health") or sfp_health(o.get("status"))   # imported rows may lack the computed field
        if health == "bad" and (in_use or o.get("description")):
            f.append({"sev": "high" if in_use else "med",
                      "ip": o["ip"], "kind": "Optics", "obj": o.get("port"),
                      # two decimals, and "no reading" where the module reports none (was "Rx None dBm",
                      # "Rx -22.839966 dBm")
                      "msg": f"{o.get('port')} {o.get('description') or ''} Rx {_dbm(o.get('rx'))} / "
                             f"Tx {_dbm(o.get('tx'))} — {o.get('status')}"})
    try:
        D = diagram(con)
        names = {n["id"]: n["host"] for n in D["nodes"]}
        for l in D["links"]:
            if l.get("vlan_check") == "mismatch":
                parts = []
                if l["vlan_only_a"]:
                    parts.append(f"only on {names.get(l['a'])} {l['trunk_a']}: {vlan_ranges(l['vlan_only_a'])}")
                if l["vlan_only_b"]:
                    parts.append(f"only on {names.get(l['b'])} {l['trunk_b']}: {vlan_ranges(l['vlan_only_b'])}")
                f.append({"sev": "med", "ip": l["a"], "kind": "VLAN", "obj": f"{l['b']}|{l['trunk_a']}|{l['trunk_b']}",
                          "msg": f"Trunk to {names.get(l['b'])} carries different VLANs on each end. " + "; ".join(parts)})
    except Exception:  # noqa: BLE001 - the other findings still stand; the reason goes to the log
        sys.stderr.write("[findings] VLAN check skipped: " + traceback.format_exc(limit=3))
    for ip, p in list(_ping.items()):
        if not p["up"] and ip in hosts:   # only inventory devices
            f.append({"sev": "high", "ip": ip, "kind": "Reach", "obj": "ping", "msg": f"No ping reply (checked {p['at']})"})
    acks = {r[0]: (r[1], r[2]) for r in con.execute("SELECT key, note, at FROM finding_acks")}
    first = dict(con.execute("SELECT key, first_seen FROM finding_seen").fetchall())
    for x in f:
        x["host"] = hosts.get(x["ip"]) or str(x["ip"])   # a device saved without a host name sorts by its IP
        # the key names the object, not the reading: "Rx -22.84 dBm" changes every poll, the port does not.
        # An acknowledgement therefore stays on a known dark port and a new problem still shows as open.
        x["key"] = f"{x['kind']}|{x['ip']}|{x.pop('obj', '')}"
        if x["key"] in acks:
            x["ack"] = {"note": acks[x["key"]][0], "at": acks[x["key"]][1]}
        x["since"] = first.get(x["key"]) or ""
    order = {"high": 0, "med": 1, "low": 2}
    return sorted(f, key=lambda x: (order[x["sev"]], x["kind"], x["host"]))


def note_findings(con):
    """After each poll: remember when every finding was first seen (the page marks the new ones) and forget
    the ones that are gone, so a problem that comes back counts as new again."""
    keys = {x["key"] for x in findings(con)}
    have = {r[0] for r in con.execute("SELECT key FROM finding_seen")}
    ts = now() if have else ""     # the very first run cannot know how old anything is
    con.executemany("INSERT OR IGNORE INTO finding_seen VALUES(?,?)", [(k, ts) for k in keys - have])
    con.executemany("DELETE FROM finding_seen WHERE key=?", [(k,) for k in have - keys])


def after_poll(kind):
    """A poll cycle has stored its data: first-seen times of the findings and alerts.
    Runs in its own thread so a slow mail server never delays the next poll."""
    me = sys.modules[__name__]

    def work():
        for name, fn in (("findings", lambda: _note()), ("alerts", lambda: alerts.process(me)),
                         ):
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                sys.stderr.write(f"[after_poll {name}] {type(e).__name__}: {e}\n")

    def _note():
        with _lock, db() as con:
            note_findings(con)

    threading.Thread(target=work, daemon=True, name="netdash-after-poll").start()


def set_poll_paused(paused):
    """Stop / resume automatic background polling.
    Stopping also aborts any running switch or firewall poll."""
    global POLL_PAUSED
    POLL_PAUSED = bool(paused)
    with _lock, db() as con:
        kv_set(con, "poll_paused", POLL_PAUSED)
    stopped = False
    for P in (POLLER, FW_POLLER):
        if not P:
            continue
        if POLL_PAUSED:
            if P.lock.locked() or P.state.get("running"):
                P.stop_req.set()
                stopped = True
            P.wake.clear()
            P.state["next"] = "paused"
        else:
            from datetime import timedelta
            P.stop_req.clear()
            iv = int(P.state.get("interval_min") or 15)
            P.state["next"] = (datetime.now() + timedelta(minutes=iv)).strftime("%Y-%m-%d %H:%M:%S")
            if P is POLLER:
                P.wake.set()
    if POLL_PAUSED:
        if POLLER:
            POLLER.log("warn", "Automatic polling stopped on this PC")
    elif POLLER:
        POLLER.log("cycle", "Automatic polling resumed on this PC")
    return {"ok": True, "paused": POLL_PAUSED, "stopped_running": stopped}


def store_mac(per_ip):
    """per_ip: {switch ip: mactable.parse(...)} from the switch poll."""
    with _lock, db() as con:
        mactable.store(con, per_ip, now())


def search_filtered(con, q, cats=(), site="", dev=""):
    """Search with filters. The counts per record type and per site are taken BEFORE the filters, so the
    page can show what else matched; the rows (at most 400 per kind) are the ones the filters keep."""
    q = q.strip().lower()
    out = {"hits": [], "categories": {}, "sites": {}, "total": 0, "capped": False}
    if not q:
        return out
    devs = {r["ip"]: dict(r) for r in con.execute("SELECT * FROM devices")}
    site_of = lambda ip: (devs.get(ip) or {}).get("site") or "Unassigned"
    host_of = lambda ip: (devs.get(ip) or {}).get("host") or ip
    keep = lambda cat, ip: (not cats or cat in cats) and (not dev or ip == dev) and (not site or site_of(ip) == site)

    def count(cat, ip, n=1):
        out["categories"][cat] = out["categories"].get(cat, 0) + n
        out["sites"][site_of(ip)] = out["sites"].get(site_of(ip), 0) + n

    pat = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    for d in con.execute("SELECT * FROM devices WHERE lower(ip||' '||IFNULL(host,'')||' '||IFNULL(site,'')||' '"
                         "||IFNULL(notes,'')||' '||IFNULL(device_type,'')||' '||IFNULL(role,'')) LIKE ? ESCAPE '\\'", (pat,)):
        count("device", d["ip"])
        if keep("device", d["ip"]):
            out["hits"].append({"category": "device", "ip": d["ip"], "host": d["host"], "data": dict(d)})
    for cat, ip, n in con.execute("SELECT category, ip, COUNT(*) FROM records WHERE lower(data) LIKE ? ESCAPE '\\' "
                                  "GROUP BY category, ip", (pat,)):
        count(cat, ip, n)
    sql, args = "SELECT category, ip, data FROM records WHERE lower(data) LIKE ? ESCAPE '\\'", [pat]
    ips = [dev] if dev else [ip for ip in devs if site_of(ip) == site] if site else None
    if cats:
        sql += f" AND category IN ({','.join('?' * len(cats))})"
        args += list(cats)
    if ips is not None:
        sql += f" AND ip IN ({','.join('?' * len(ips))})"
        args += ips
    rows = con.execute(sql + " LIMIT 401", args).fetchall() if (ips is None or ips) else []
    out["capped"] = len(rows) > 400
    out["hits"] += [{"category": r["category"], "ip": r["ip"], "host": host_of(r["ip"]), "data": json.loads(r["data"])} for r in rows[:400]]
    # MAC tables (which switch port has learned an address): matched on the hex digits, any notation
    hexq = re.sub(r"[^0-9a-f]", "", q)
    if len(hexq) >= 4 and re.fullmatch(r"[0-9a-f:.\- ]+", q):
        n = 0
        for (sw,) in con.execute("SELECT ip FROM mac_tables").fetchall():
            t = mactable.table(con, sw)
            for port, lst in t["ports"].items():
                for mac, vlan in lst:
                    if hexq in mac.replace(":", ""):
                        count("mac", sw)
                        if keep("mac", sw) and n < 400:
                            n += 1
                            out["hits"].append({"category": "mac", "ip": sw, "host": host_of(sw),
                                                "data": {"mac": mac, "port": port, "vlan": vlan, "addresses_on_port": t["counts"].get(port)}})
    out["total"] = sum(out["categories"].values())
    return out


def topology(con, include_external):
    devs = {r["ip"]: dict(r) for r in con.execute("SELECT ip, host, role, site, device_type FROM devices")}
    by_host = {d["host"].lower(): ip for ip, d in devs.items() if d["host"]}
    nodes = {ip: {"id": ip, "label": d["host"] or ip, "role": d["role"], "site": d["site"],
                  "known": True} for ip, d in devs.items()}
    links = {}

    def add(a, b, kind, label):
        key = tuple(sorted((a, b))) + (kind,)
        l = links.setdefault(key, {"source": key[0], "target": key[1], "kind": kind, "ports": set()})
        l["ports"].add(label)

    for n in records(con, "lldp_neighbors"):
        nh = (n.get("neighbor_host") or "").strip()
        peer = by_host.get(nh.lower())
        if not peer:
            if not include_external or not nh:
                continue
            peer = "ext:" + nh
            nodes.setdefault(peer, {"id": peer, "label": nh, "role": "external", "site": "", "known": False})
        if peer != n["ip"]:
            add(n["ip"], peer, "lldp", f"{n.get('local_port')}↔{n.get('neighbor_port')}")
    for n in records(con, "ospf_neighbors"):
        if n.get("neigh_id") in devs and n["neigh_id"] != n["ip"]:
            add(n["ip"], n["neigh_id"], "ospf", n.get("local_interface", ""))
    out = []
    for l in links.values():
        l["ports"] = sorted(l["ports"])
        out.append(l)
    return {"nodes": list(nodes.values()), "links": out}


def search(con, q):
    q = q.strip().lower()
    if not q:
        return []
    hosts = {r["ip"]: r["host"] for r in con.execute("SELECT ip, host FROM devices")}
    hits = []
    # % and _ typed by the user are text, not wildcards ("port_1", "100%")
    pat = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    for r in con.execute("SELECT category, ip, data FROM records WHERE lower(data) LIKE ? ESCAPE '\\' LIMIT 400",
                         (pat,)):
        hits.append({"category": r["category"], "ip": r["ip"], "host": hosts.get(r["ip"]) or r["ip"],
                     "data": json.loads(r["data"])})
    # IFNULL on every column: one NULL (a device added without a host name) used to blank the whole row
    for d in con.execute("SELECT * FROM devices WHERE lower(ip||' '||IFNULL(host,'')||' '||IFNULL(site,'')||' '"
                         "||IFNULL(notes,'')||' '||IFNULL(device_type,'')||' '||IFNULL(role,'')) LIKE ? ESCAPE '\\'",
                         (pat,)):
        hits.insert(0, {"category": "device", "ip": d["ip"], "host": d["host"], "data": dict(d)})
    return hits


def ping_one(ip, remember=True):
    """remember=False: answer only nothing kept in the device ping cache."""
    flag = "-n" if os.name == "nt" else "-c"
    wait = ["-w", "1000"] if os.name == "nt" else ["-W", "1"]
    try:
        p = subprocess.run(["ping", flag, "1", *wait, ip], capture_output=True, text=True, timeout=5,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out = p.stdout
        up = p.returncode == 0 and "TTL=" in out.upper()
        m = re.search(r"time[=<]\s*(\d+(?:\.\d+)?\s*ms)", out)    # Windows "time=4ms", Linux / Android "time=4.12 ms"
        rtt = m.group(1).replace(" ", "") if m else None
    except Exception:
        up, rtt = False, None
    res = {"up": up, "rtt": rtt, "at": now()}
    if remember:
        _ping[ip] = res
    return ip, res


def ping_all(ips, remember=True):
    ips = list(ips)
    if not ips:
        return {}
    with ThreadPoolExecutor(32) as ex:
        out = dict(ex.map(lambda ip: ping_one(ip, remember), ips))
    if remember:
        bump()   # device lists and maps show the ping state
    return out


# ---------------------------------------------------------------- optics (SFP DDM)

def sfp_health(status):
    s = (status or "").upper()
    if "NO DDM" in s:
        return "na"
    if "LOS" in s or "LOW" in s:
        return "bad"
    if "HIGH" in s:
        return "warn"
    return "ok" if s.startswith("OK") else ("warn" if s else "na")


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def import_sfp_csv(text, filename="sfp.csv"):
    """Switch Name,Port,Module Type,Description,Lane,Temp (C),Voltage (V),Tx Bias (mA),
    Tx Power (dBm),Rx Power (dBm),Status,Part Number — one row per transceiver."""
    rows = list(csv.DictReader(io.StringIO(text.lstrip("﻿"))))
    if not rows or "Switch Name" not in rows[0] or "Port" not in rows[0]:
        raise ValueError("Not an SFP DDM CSV (needs 'Switch Name' and 'Port' columns)")
    with _lock, db() as con:
        host2ip = {r["host"].lower(): r["ip"] for r in con.execute("SELECT ip, host FROM devices") if r["host"]}
        recs, unknown = [], set()
        for r in rows:
            ip = host2ip.get((r.get("Switch Name") or "").strip().lower())
            if not ip:
                unknown.add(r.get("Switch Name"))
                continue
            st = (r.get("Status") or "").strip()
            recs.append({"ip": ip, "port": r["Port"].strip(), "module": r.get("Module Type", ""),
                         "description": "" if r.get("Description") in ("-", None) else r["Description"],
                         "lane": r.get("Lane", "-"), "temp": _num(r.get("Temp (C)")),
                         "voltage": _num(r.get("Voltage (V)")), "bias": _num(r.get("Tx Bias (mA)")),
                         "tx": _num(r.get("Tx Power (dBm)")), "rx": _num(r.get("Rx Power (dBm)")),
                         "status": st, "health": sfp_health(st), "part": r.get("Part Number", "")})
        ips = {x["ip"] for x in recs}
        con.executemany("DELETE FROM records WHERE category='sfp' AND ip=?", [(i,) for i in ips])
        con.executemany("INSERT INTO records(category, ip, data) VALUES('sfp',?,?)",
                        [(x["ip"], json.dumps(x)) for x in recs])
        con.execute("INSERT INTO imports(scan_name, exported_at, file, devices, at) VALUES(?,?,?,?,?)",
                    ("SFP optics", None, filename, len(ips), now()))
    return {"rows": len(recs), "switches": len(ips), "unknown_switches": sorted(u for u in unknown if u)}


HISTORY_DAYS = 90   # samples older than this are pruned; state-change events are kept


def optic_state(x):
    """dark = no light (LOS on the port or any lane); else the health word: ok / warn (high) / bad (low) / na."""
    lanes = x.get("lanes") or []
    if x.get("rx_los") or any(l.get("rx_los") for l in lanes):
        return "dark"
    return sfp_health(x.get("status"))


def _worst_rx(x):
    vals = [l.get("rx") for l in (x.get("lanes") or []) if l.get("rx") is not None] or ([x["rx"]] if x.get("rx") is not None else [])
    return min(vals) if vals else None


def record_optics_history(con, per_ip):
    """One sample per port per poll; an event whenever a port changes state (first sighting = baseline event)."""
    at = now()
    prev = {}
    for ip in per_ip:
        for (data,) in con.execute("SELECT data FROM records WHERE category='sfp' AND ip=?", (ip,)):
            o = json.loads(data)
            prev[(ip, o.get("port"))] = optic_state(o)
    seen = set()   # ports that already have an event, only for the switches in this poll (index ix_oe_port)
    for ip in per_ip:
        seen |= {(ip, r[0]) for r in con.execute("SELECT DISTINCT port FROM optics_events WHERE ip=?", (ip,))}
    samples, events = [], []
    for ip, rows in per_ip.items():
        for x in rows:
            st, rx, port = optic_state(x), _worst_rx(x), x.get("port") or ""
            samples.append((at, ip, port, st, rx, x.get("tx")))
            before = prev.get((ip, x.get("port")))
            if (ip, port) not in seen or (before is not None and before != st):
                events.append((at, ip, port, before if (ip, port) in seen else None, st, rx, x.get("description", "")))
    # (ip, port, at) is the table's key: a second reading in the same second replaces the first
    con.executemany("INSERT OR REPLACE INTO optics_samples(at, ip, port, state, rx, tx) VALUES(?,?,?,?,?,?)", samples)
    con.executemany("INSERT INTO optics_events(at, ip, port, state_from, state_to, rx, description) VALUES(?,?,?,?,?,?,?)", events)
    # samples older than HISTORY_DAYS are pruned once a day by maintain(), not on every poll


def store_sfp(per_ip, source):
    """per_ip: {mgmt ip: [ {port, module, description, temp, voltage, bias, tx, rx, status, part} ]}"""
    with _lock, db() as con:
        if str(source).startswith("live"):
            record_optics_history(con, per_ip)
        con.executemany("DELETE FROM records WHERE category='sfp' AND ip=?", [(i,) for i in per_ip])
        con.executemany("INSERT INTO records(category, ip, data) VALUES('sfp',?,?)",
                        [(ip, json.dumps({**x, "ip": ip, "lane": "-", "health": sfp_health(x.get("status"))}))
                         for ip, rows in per_ip.items() for x in rows])
    return sum(len(v) for v in per_ip.values())


# ---------------------------------------------------------------- draw.io diagram

def _cell_text(v):
    v = re.sub(r"<br\s*/?>", "\n", html.unescape(v or ""), flags=re.I)
    return [l.strip() for l in re.sub(r"<[^>]+>", "", v).split("\n") if l.strip()]


def parse_drawio(xml_text):
    root = ET.fromstring(xml_text)
    model = root if root.tag == "mxGraphModel" else root.find(".//mxGraphModel")
    if model is None:  # compressed diagram: base64(deflate(urlencode(xml)))
        d = root.find(".//diagram")
        raw = zlib.decompress(base64.b64decode(d.text.strip()), -15).decode()
        model = ET.fromstring(unquote(raw))
    cells = list(model.iter("mxCell"))
    nodes, edges, labels = {}, {}, {}
    for c in cells:
        g = c.find("mxGeometry")
        if c.get("edge") == "1":
            m = re.search(r"strokeColor=(#[0-9a-fA-F]{6})", c.get("style") or "")
            edges[c.get("id")] = {"src": c.get("source"), "dst": c.get("target"), "text": _cell_text(c.get("value")),
                                  "color": m.group(1).lower() if m else ""}
        elif c.get("vertex") == "1" and g is not None:
            if c.get("parent") not in ("0", "1", None):  # label riding on an edge
                labels.setdefault(c.get("parent"), []).append((float(g.get("x") or 0), _cell_text(c.get("value"))))
                continue
            txt = _cell_text(c.get("value"))
            if not txt:
                continue
            raw = html.unescape(c.get("value") or "")
            b = re.search(r"<b>(.*?)</b>", raw, re.S)
            mg = re.search(r"Mgmt:\s*([\d.]+)", raw)
            nodes[c.get("id")] = {"host": re.sub(r"<[^>]+>", "", b.group(1)).strip() if b else txt[0],
                                  "mgmt": mg.group(1) if mg else "",
                                  "x": float(g.get("x") or 0), "y": float(g.get("y") or 0),
                                  "w": float(g.get("width") or 160), "h": float(g.get("height") or 50)}
    links = []
    for eid, e in edges.items():
        if e["src"] not in nodes or e["dst"] not in nodes:
            continue
        a_port = b_port = ""
        for x, t in labels.get(eid, []):
            if x < 0:
                a_port = " ".join(t)
            else:
                b_port = " ".join(t)
        name = e["text"][0] if e["text"] else ""
        vl = next((t.split(":", 1)[1].strip() for t in e["text"] if t.lower().startswith("vlans")), "")
        links.append({"a": nodes[e["src"]]["host"], "b": nodes[e["dst"]]["host"], "a_port": a_port,
                      "b_port": b_port, "name": name, "vlans": vl,
                      "kind": "trunk" if name.upper().startswith("PO") or e["color"] == "#4fd1c5" else "single"})
    return {"nodes": list(nodes.values()), "links": links}


def import_drawio(xml_text, filename="diagram.drawio"):
    d = parse_drawio(xml_text)
    d["file"] = filename
    with _lock, db() as con:
        kv_set(con, "diagram", d)
        kv_set(con, "layout", {})  # positions now come from the imported diagram
    return {"nodes": len(d["nodes"]), "links": len(d["links"])}


def vlan_set(text):
    """'20,21,1000-1003' -> {20, 21, 1000, 1001, 1002, 1003}"""
    out = set()
    for part in str(text or "").replace(" ", "").split(","):
        if "-" in part:
            lo, _, hi = part.partition("-")
            if lo.isdigit() and hi.isdigit():
                out.update(range(int(lo), int(hi) + 1))
        elif part.isdigit():
            out.add(int(part))
    return out


def vlan_ranges(vs):
    vs, out = sorted(vs), []
    for v in vs:
        if out and v == out[-1][1] + 1:
            out[-1][1] = v
        else:
            out.append([v, v])
    return ",".join(str(a) if a == b else f"{a}-{b}" for a, b in out)


def _portnum(p):
    m = re.search(r"(\d+)$", p or "")
    return int(m.group(1)) if m else 0


ACCESS_ROLES = ("access", "switch")   # access tier: drawn on the per-site tabs (HQ ...), not on the Core map


def lkeys(site=""):
    """kv keys of a map: the Core map uses diagram / layout / edges, a site tab its own copies."""
    site = re.sub(r"[^a-z0-9-]", "", (site or "").lower())
    return ("diagram", "layout", "edges") if not site else (f"diagram:{site}", f"layout:{site}", f"edges:{site}")


def site_q(path):
    return (parse_qs(urlparse(path).query).get("site") or [""])[0]


def diagram(con, tier=None, site=""):
    """Nodes placed as in the imported draw.io, links rebuilt from current LLDP + trunk
    data with SFP readings on each member port. Switches only in the drawing (not in
    the inventory) come back as documented-only nodes with their drawn links."""
    devs = {r["ip"]: dict(r) for r in con.execute("SELECT ip, host, role, site, device_type FROM devices")}
    # one switch listed under several IPs (its VLAN addresses): draw it once, at
    # the address that is polled / the core management one, and resolve LLDP neighbours to that address
    polled = {r[0] for r in con.execute(
        "SELECT DISTINCT ip FROM records WHERE category IN ('lldp_neighbors','trunks','sfp','vlans')")}
    host2ip, alias = {}, set()
    for ip, d in sorted(devs.items(), key=lambda kv: (kv[0] not in polled, kv[1]["role"] not in ("core", "distribution"),
                                                     kv[0])):
        k = (d["host"] or "").lower()
        if not k:
            continue
        if k in host2ip:
            alias.add(ip)
        else:
            host2ip[k] = ip
    in_use = {(n["ip"], n.get("local_port")) for n in records(con, "lldp_neighbors")}
    for t in records(con, "trunks"):
        for prt in re.findall(r"port\d+", (t.get("active_ports") or "") + "," + (t.get("blocked_ports") or "")):
            in_use.add((t["ip"], prt))
    mgmt = {r["ip"]: r["ip_addr"] for r in records(con, "interfaces") if str(r.get("name", "")).lower() == "mgmt"}
    trunks = {}
    for t in records(con, "trunks"):
        trunks.setdefault(t["ip"], []).append(t)
    sfp = {(s["ip"], s.get("port")): s for s in records(con, "sfp")}
    K = lkeys(site)
    diag = kv_get(con, K[0], {"nodes": [], "links": []})
    layout = kv_get(con, K[1], {})
    dpos = {n["host"].lower(): n for n in diag["nodes"]}
    only, auto = None, {}
    if site:   # a site tab (HQ): its access switches + the core / distribution switches they connect to
        sm = site_map(con, site)
        only = {n["id"] for n in sm["nodes"]} - alias
        auto = {n["id"]: {"x": n["x"] * 1.1, "y": n["y"] * 1.1} for n in sm["nodes"]}
    elif not diag["nodes"]:   # no drawing imported yet: cores on top, distribution switches in rows under them
        for y, want in ((0, True), (420, False)):
            row = sorted((ip for ip, d in devs.items() if ip not in alias and d["role"] in ("core", "distribution")
                          and (d["role"] == "core") == want), key=lambda ip: (devs[ip]["site"] or "", devs[ip]["host"] or ip))
            for i, ip in enumerate(row):
                cols = min(8, len(row))
                auto[ip] = {"x": (i % 8 - (cols - 1) / 2) * 360, "y": y + i // 8 * 260}

    def trunk_of(ip, port):
        if not port:   # LLDP gave no port for this end: an empty name used to match the first blocked trunk
            return None, False
        for t in trunks.get(ip, []):
            if port in (t.get("active_ports") or "").split(","):
                return t, False
            if re.search(rf"\b{re.escape(port)}\b", t.get("blocked_ports") or ""):
                return t, True
        return None, False

    nodes = []
    pstate = port_states(con)
    pvl = port_vlans_all(con)   # ip -> port -> VLAN text (native + allowed + untagged) from the saved config
    for ip, d in devs.items():
        if d["role"] == "firewall":   # firewalls are not drawn on the switch map
            continue
        if tier == "core" and d["role"] in ACCESS_ROLES:
            continue
        if only is not None and ip not in only:
            continue
        if ip in alias:
            continue
        h = (d["host"] or ip)
        pos = layout.get(h.lower()) or dpos.get(h.lower()) or auto.get(ip)
        nodes.append({"id": ip, "host": h, "mgmt": mgmt.get(ip, ""), "role": d["role"], "site": d["site"],
                      "known": True, "ping": _ping.get(ip), "model": d["device_type"],
                      "x": pos["x"] if pos else None, "y": pos["y"] if pos else None,
                      # optics health on ports that actually carry a link (empty SFP slots ignored)
                      "optics": {h: sum(1 for (i, prt), s in sfp.items()
                                        if i == ip and (i, prt) in in_use and s.get("health") == h)
                                 for h in ("ok", "warn", "bad")},
                      "sfp_total": sum(1 for (i, _) in sfp if i == ip),
                      # port number -> [up/down, speed, description] from the latest poll (front panels)
                      "ports": {re.sub(r"^port", "", p): [v["status"], v["speed"], v["desc"],
                                                          (pvl.get(ip) or {}).get(p, "")]
                                for p, v in (pstate.get(ip) or {}).get("ports", {}).items() if p.startswith("port")}})
    for n in diag["nodes"]:
        if n["host"].lower() not in host2ip:
            pos = layout.get(n["host"].lower()) or n
            nodes.append({"id": "doc:" + n["host"], "host": n["host"], "mgmt": n["mgmt"], "role": "documented",
                          "site": "", "known": False, "x": pos["x"], "y": pos["y"]})

    seen, groups = set(), {}
    for n in records(con, "lldp_neighbors"):
        a, b = n["ip"], host2ip.get((n.get("neighbor_host") or "").strip().lower())
        if not b or b == a:
            continue
        ap, bp = n.get("local_port", ""), n.get("neighbor_port", "")
        key = frozenset([(a, ap), (b, bp)])
        if key in seen:
            continue
        seen.add(key)
        if a > b:
            a, b, ap, bp = b, a, bp, ap
        ta, blk_a = trunk_of(a, ap)
        tb, blk_b = trunk_of(b, bp)
        gk = (a, b, (ta or tb or {}).get("name") or "single:" + ap)
        g = groups.setdefault(gk, {"a": a, "b": b, "kind": "trunk" if (ta or tb) else "single",
                                   "trunk_a": ta["name"] if ta else "", "trunk_b": tb["name"] if tb else "",
                                   "vlans": (ta or tb or {}).get("allowed_vlans", ""),
                                   "vlans_a": ta.get("allowed_vlans", "") if ta else None,
                                   "vlans_b": tb.get("allowed_vlans", "") if tb else None,
                                   "stp_a": ta.get("stp_state", "") if ta else "",
                                   "stp_b": tb.get("stp_state", "") if tb else "", "members": []})
        g["members"].append({"a_port": ap, "b_port": bp, "blocked": blk_a or blk_b,
                             "a_sfp": sfp.get((a, ap)), "b_sfp": sfp.get((b, bp))})
    links = []
    for i, g in enumerate(groups.values()):
        # VLAN consistency: a VLAN allowed on only one end's trunk cannot cross this link
        if g["vlans_a"] is not None and g["vlans_b"] is not None:
            va, vb = vlan_set(g["vlans_a"]), vlan_set(g["vlans_b"])
            g["vlan_only_a"], g["vlan_only_b"] = sorted(va - vb), sorted(vb - va)
            g["vlan_check"] = "match" if va == vb else "mismatch"
        else:
            g["vlan_only_a"] = g["vlan_only_b"] = []
            g["vlan_check"] = "one-side" if g["kind"] == "trunk" else "n/a"
        if g["kind"] == "single" and not g["vlans"]:
            # plain port link: the VLANs that pass are the ones both port configs carry (native + allowed + untagged)
            sa = set().union(*[vlan_set((pvl.get(g["a"]) or {}).get(m["a_port"], "")) for m in g["members"]] or [set()])
            sb = set().union(*[vlan_set((pvl.get(g["b"]) or {}).get(m["b_port"], "")) for m in g["members"]] or [set()])
            both = sa & sb if sa and sb else sa or sb
            g["vlans"] = vlan_ranges(both) if both else ""
        add_missing_members(g, trunks, sfp)
        g["members"].sort(key=lambda m: _portnum(m["a_port"] or m["b_port"]))
        g["id"] = f"l{i}"
        links.append(g)
    attach_ospf(con, links)
    attach_vrrp(con, links, devs)
    for i, l in enumerate(diag["links"]):
        ka, kb = host2ip.get(l["a"].lower()), host2ip.get(l["b"].lower())
        if ka and kb:
            # both ends inventoried: live LLDP wins. Keep a drawn link only if LLDP shows
            # nothing equivalent (trunk: any trunk on the pair; single: its port in use)
            pair = [g for g in groups.values() if {g["a"], g["b"]} == {ka, kb}]
            if l["kind"] == "trunk" and any(g["kind"] == "trunk" for g in pair):
                continue
            used = {(g["a"], m["a_port"]) for g in pair for m in g["members"]} |                    {(g["b"], m["b_port"]) for g in pair for m in g["members"]}
            if (ka, l["a_port"]) in used or (kb, l["b_port"]) in used:
                continue
        links.append({"id": f"d{i}", "a": ka or "doc:" + l["a"], "b": kb or "doc:" + l["b"], "kind": "doc",
                      "trunk_a": l["name"], "trunk_b": "", "vlans": l["vlans"], "doc_kind": l["kind"],
                      "members": [{"a_port": l["a_port"], "b_port": l["b_port"], "blocked": False,
                                   "a_sfp": sfp.get((ka, l["a_port"])) if ka else None,
                                   "b_sfp": sfp.get((kb, l["b_port"])) if kb else None}],
                      "unconfirmed": bool(ka and kb)})
    if tier == "core" or site:
        ids = {n["id"] for n in nodes}
        links = [l for l in links if l["a"] in ids and l["b"] in ids]
    return {"nodes": nodes, "links": links, "diagram_file": diag.get("file") if not site else None,
            "site": site or None, "edge_layout": kv_get(con, K[2], {})}


def port_states(con, ips=None):
    """Up / down, speed and description of every port, from each switch's latest good poll snapshot
    (events.py stores one per poll: `diagnose switch physical-ports summary` + `show switch physical-port`)."""
    out = {}
    if ips is None:
        ips = [r[0] for r in con.execute("SELECT ip FROM devices")]
    for ip in ips:
        # one index seek per switch (scans_ok) instead of reading every stored snapshot of every switch;
        # a snapshot is unpacked once and reused until that switch is polled again
        r = con.execute("SELECT at FROM scans WHERE ip=? AND ok=1 ORDER BY at DESC LIMIT 1", (ip,)).fetchone()
        if not r:
            continue
        hit = _SNAP_CACHE.get(ip)
        if not hit or hit["at"] != r[0]:
            row = con.execute("SELECT data FROM scans WHERE at=? AND ip=?", (r[0], ip)).fetchone()
            try:
                snap = json.loads(zlib.decompress(row[0]))
            except Exception:  # noqa: BLE001 - a damaged snapshot just means no port view
                continue
            desc = snap.get("desc") or {}
            hit = _SNAP_CACHE[ip] = {"at": r[0], "ports": {
                p: {"status": v[0], "speed": v[1] if len(v) > 1 else "", "desc": desc.get(p, "")}
                for p, v in (snap.get("port") or {}).items()}}
        out[ip] = {"at": hit["at"], "ports": {p: dict(v) for p, v in hit["ports"].items()}}
    return out


_SNAP_CACHE = {}   # ip -> {"at", "ports"} of its latest good snapshot


def attach_vrrp(con, links, devs):
    """Gateway links (a core <-> a switch it is the VRRP gateway for): l["vrrp"] = which end is the gateway and
    whether it is the MAIN (VRRP MASTER) or BACKUP gateway for the switch's management subnet, from the core's
    latest poll. The switch's own /24 picks the VRRP group; an interface named ..._MGM wins over the others."""
    by = {}
    for r in records(con, "vrrp"):
        vip = str(r.get("vrip") or "")
        if vip.count(".") == 3:
            by.setdefault(r["ip"], []).append(r)
    if not by:
        return
    net = lambda ip: ip.rsplit(".", 1)[0]
    for l in links:
        for gw, sw in ((l["a"], l["b"]), (l["b"], l["a"])):
            if gw not in by or sw in by or sw not in devs:
                continue
            cand = [r for r in by[gw] if net(str(r["vrip"])) == net(sw)]
            if not cand:
                continue
            cand.sort(key=lambda r: ("MGM" not in str(r.get("interface", "")).upper(), str(r.get("interface", ""))))
            r = cand[0]
            st = str(r.get("state", "")).upper()
            l["vrrp"] = {"gw": gw, "sw": sw, "role": "main" if st == "MASTER" else "backup" if st == "BACKUP" else "other",
                         "state": st, "interface": r.get("interface", ""), "vrid": r.get("vrid"),
                         "priority": r.get("priority"), "vrip": r.get("vrip")}
            break


# optional, by site name in lower case: extra switches to draw on a site's map, and sites drawn together on one map
SITE_EXTRA = {}
SITE_GROUP = {}


def site_map(con, site):
    """One site's access tier (e.g. HQ): its access switches plus the core / distribution switches they
    connect to, links from LLDP (either end's report), optics from the SSH poll. Same shape as the
    Core map; laid out in tiers, access under its uplink switch."""
    devs = {r["ip"]: dict(r) for r in con.execute("SELECT ip, host, role, site, device_type FROM devices")}
    polled = {r[0] for r in con.execute(
        "SELECT DISTINCT ip FROM records WHERE category IN ('lldp_neighbors','trunks','sfp','vlans')")}
    host2ip = {}   # one IP per hostname: a polled, non-access entry wins over a second mgmt IP of the same switch
    for ip, d in sorted(devs.items(), key=lambda kv: (kv[0] in polled, kv[1]["role"] not in ACCESS_ROLES)):
        if d["host"]:
            host2ip[d["host"].lower()] = ip
    sites = SITE_GROUP.get(site.lower(), {site.lower()})
    access = {ip for ip, d in devs.items() if (d["site"] or "").lower() in sites
              and d["role"] in ACCESS_ROLES and host2ip.get((d["host"] or "").lower(), ip) == ip}
    sfp = {}
    for s in records(con, "sfp"):
        sfp[(s["ip"], str(s.get("port", "")).lower())] = {"rx": s.get("rx"), "tx": s.get("tx"), "status": s.get("status"),
                                                          "health": s.get("health") or sfp_health(s.get("status"))}
    rank = {"bad": 3, "warn": 2, "ok": 1}
    groups = {}
    lldp = list(records(con, "lldp_neighbors"))

    def take(keep):
        for n in lldp:
            a, b = n["ip"], host2ip.get((n.get("neighbor_host") or "").strip().lower())
            if not b or a == b or a not in devs or b not in devs or not keep(a, b):
                continue
            if "firewall" in (devs[a]["role"], devs[b]["role"]):
                continue
            ap, bp = n.get("local_port") or "", n.get("neighbor_port") or ""
            if a > b:
                a, b, ap, bp = b, a, bp, ap
            groups.setdefault((a, b), set()).add((ap, bp))
    take(lambda a, b: a in access or b in access)
    extra = {host2ip[h.lower()] for h in SITE_EXTRA.get(site.lower(), ()) if h.lower() in host2ip}
    if extra:
        on_map = {x for k in groups for x in k} | access
        take(lambda a, b: (a in extra and b in on_map | extra) or (b in extra and a in on_map | extra))
    links = []
    for (a, b), prs in groups.items():
        ports = sorted(prs, key=lambda x: (_portnum(x[0] or x[1]), x))
        ends = {}
        for side, ip, idx in (("a_sfp", a, 0), ("b_sfp", b, 1)):
            c = [sfp.get((ip, p[idx].lower())) for p in ports if p[idx]]
            c = [x for x in c if x]
            ends[side] = max(c, key=lambda x: rank.get(x["health"], 0)) if c else None
        links.append({"a": a, "b": b, "aif": ",".join(dict.fromkeys(p[0] for p in ports if p[0])),
                      "bif": ",".join(dict.fromkeys(p[1] for p in ports if p[1])), **ends})
    ids = set(access) | {l["a"] for l in links} | {l["b"] for l in links} | extra
    tier = lambda ip: 0 if devs[ip]["role"] == "core" else 1 if devs[ip]["role"] == "distribution" else 2
    # Block layout, no overlaps: every core / distribution switch gets the access switches that hang off it
    # in a block of up to COLS columns right underneath; the switch sits centred over its own block.
    # Steps are wide (CX x CY) because the map scales cards up when it fits a small drawing.
    CX, CY, COLS, GAP = 300, 200, 3, 140
    ups = [ip for ip in ids if tier(ip) < 2]
    ups.sort(key=lambda ip: (tier(ip), (devs[ip]["host"] or ip).lower()))

    def peers(ip):
        return [l["b"] if l["a"] == ip else l["a"] for l in links if ip in (l["a"], l["b"])]
    owner = {}
    for ip in ids:
        if tier(ip) == 2:   # uplink = its distribution switch if any, else core, else nothing (own block)
            pu = sorted((p for p in peers(ip) if p in ups), key=lambda p: (-tier(p), devs[p]["host"] or p))
            owner[ip] = pu[0] if pu else None
    blocks = [(u, sorted((a for a, o in owner.items() if o == u), key=lambda a: (devs[a]["host"] or a).lower()))
              for u in ups]
    blocks.append((None, sorted((a for a, o in owner.items() if o is None), key=lambda a: (devs[a]["host"] or a).lower())))
    pos, x0 = {}, 0.0
    y_acc = 2 * CY + 60 if any(tier(u) == 1 for u in ups) else CY + 60
    for u, kids in blocks:
        if not kids and (u is None or tier(u) == 0):
            continue
        cols = max(1, min(COLS, len(kids)))
        width = (cols - 1) * CX
        for i, a in enumerate(kids):
            r, c = divmod(i, cols)
            pos[a] = (x0 + c * CX, y_acc + r * CY)
        if u is not None:
            pos[u] = (x0 + width / 2, tier(u) * CY)
        x0 += width + CX + GAP
    cores = [u for u in ups if tier(u) == 0]
    xs = [p[0] for p in pos.values()] or [0]
    mid = (min(xs) + max(xs)) / 2
    for i, u in enumerate(cores):   # core(s) centred over the whole site
        pos[u] = (mid + (i - (len(cores) - 1) / 2) * CX * 1.5, 0)
    nodes = []
    for ip in sorted(ids, key=lambda i: ((devs[i]["host"] or i).lower(), i)):   # same order on every start
        d, pg = devs[ip], _ping.get(ip) or {}
        nodes.append({"id": ip, "caption": d["host"] or ip, "ip": ip, "machine": d["device_type"] or "",
                      "vendor": "Fortinet", "role": d["role"], "switch": True, "in_netdash": True,
                      "polled": ip in polled, "status": 1 if pg.get("up") else (2 if pg else 0),
                      "status_text": ("ping " + (pg.get("rtt") or "ok")) if pg.get("up")
                      else ("no ping reply" if pg else "not pinged yet"),
                      "x": pos[ip][0], "y": pos[ip][1]})
    dups = [{"ip": ip, "host": d["host"], "same_as": host2ip[d["host"].lower()]} for ip, d in devs.items()
            if d["host"] and host2ip.get(d["host"].lower()) not in (None, ip)]
    return {"tab": site, "local": True, "site": site, "map": site, "nodes": nodes, "links": links,
            "duplicates": dups, "at": now(), "conf": {"site": site, "map": site}, "creds": True}


def add_missing_members(g, trunks, sfp):
    """Ports configured in the trunk on either end but not reported by LLDP (link down,
    LLDP off, or STP blocked without LLDP). They are paired in port order, which LLDP
    has not confirmed, and flagged missing so the UI can call them out."""
    def cfg(ip, name):
        for t in trunks.get(ip, []):
            if t.get("name") == name:
                blk = set(re.findall(r"port\d+", t.get("blocked_ports") or ""))
                return set(re.findall(r"port\d+", (t.get("active_ports") or "") + "," + (t.get("blocked_ports") or ""))), blk
        return set(), set()
    ca, ba = cfg(g["a"], g["trunk_a"]) if g["trunk_a"] else (set(), set())
    cb, bb = cfg(g["b"], g["trunk_b"]) if g["trunk_b"] else (set(), set())
    ma = sorted(ca - {m["a_port"] for m in g["members"]}, key=_portnum)
    mb = sorted(cb - {m["b_port"] for m in g["members"]}, key=_portnum)
    for i in range(max(len(ma), len(mb))):
        pa, pb = (ma[i] if i < len(ma) else ""), (mb[i] if i < len(mb) else "")
        g["members"].append({"a_port": pa, "b_port": pb, "missing": True,
                             "blocked": pa in ba or pb in bb,
                             "a_sfp": sfp.get((g["a"], pa)) if pa else None,
                             "b_sfp": sfp.get((g["b"], pb)) if pb else None})


def attach_ospf(con, links):
    """OSPF adjacencies riding each link: the two ends' OSPF interfaces that share a subnet,
    with each side's cost, the VLAN the SVI sits on and the neighbour state."""
    vid = {(r["ip"], r["name"]): r.get("vlanid") for r in records(con, "interfaces")}
    oif = {}
    for r in records(con, "ospf_interfaces"):
        try:
            net = ipaddress.ip_interface(r["ip_addr"]).network
        except (ValueError, KeyError, TypeError):
            continue
        oif.setdefault(r["ip"], []).append((net, r))
    state = {}
    for n in records(con, "ospf_neighbors"):
        state[(n["ip"], (n.get("local_interface") or "").split(":")[0], n.get("neigh_id"))] = n.get("state", "")
    pairs = {}
    for l in links:
        pairs.setdefault(frozenset([l["a"], l["b"]]), []).append(l)
    for pair_links in pairs.values():
        a, b = pair_links[0]["a"], pair_links[0]["b"]
        for l in pair_links:
            l["ospf"] = []
        for na, ra in oif.get(a, []):
            for nb, rb in oif.get(b, []):
                if na != nb:
                    continue
                st = state.get((a, ra["name"], b)) or state.get((b, rb["name"], a)) or ""
                # transit adjacencies only: point-to-point links or an adjacency actually formed
                if not st and "POINTOPOINT" not in (ra.get("type", "") + rb.get("type", "")):
                    continue
                v = vid.get((a, ra["name"])) or vid.get((b, rb["name"]))
                adj = {"vlan": v, "subnet": str(na), "a_if": ra["name"], "b_if": rb["name"],
                       "a_cost": ra.get("cost"), "b_cost": rb.get("cost"),
                       "a_addr": ra["ip_addr"], "b_addr": rb["ip_addr"],
                       "state": st}
                # the link whose trunk carries that VLAN. A VLAN none of the pair's trunks carry
                # rides some other path (e.g. a wireless backup), so it is not this link's.
                carry = [l for l in pair_links if v is not None and v in vlan_set(l.get("vlans") or "")]
                if not carry and v is not None and any(l.get("vlans") for l in pair_links):
                    continue
                (carry or pair_links)[0]["ospf"].append(adj)


def _ports_label(ports):
    nums = sorted({_portnum(p) for p in ports if p})
    if not nums:
        return ""
    out, s, prev = [], nums[0], nums[0]
    for x in nums[1:] + [None]:
        if x is not None and x == prev + 1:
            prev = x
            continue
        out.append(f"port{s}" if s == prev else f"port{s}-{prev}")
        if x is not None:
            s = prev = x
    return ",".join(out)


def export_drawio(con):
    """Render the current diagram (positions, live links, SFP Rx) back to a .drawio file."""
    D = diagram(con)
    col = {"trunk": "#4fd1c5", "single": "#fcd34d", "doc": "#718096"}
    hcol = {"ok": "#68d391", "warn": "#f6ad55", "bad": "#fc8181"}
    cells, nid = [], {}
    x0 = 100
    for i, n in enumerate(D["nodes"]):
        if n["x"] is None:
            n["x"], n["y"] = x0 + (i % 8) * 200, 1100 + (i // 8) * 100
        nid[n["id"]] = f"n{i}"
        dash = "dashed=1;" if not n["known"] else ""
        val = (f"<b>{xesc(n['host'])}</b><br><font style='font-size:10px;color:#a3adc2;'>"
               f"Mgmt: {xesc(n['mgmt'] or '-')}</font>")
        cells.append(f'<mxCell id="n{i}" value="{xesc(val, {chr(34): "&quot;"})}" style="rounded=0;whiteSpace=wrap;'
                     f'html=1;fillColor=#16213e;strokeColor=#0f3460;strokeWidth=2;fontColor=#e2e8f0;fontSize=12;{dash}"'
                     f' vertex="1" parent="1"><mxGeometry x="{n["x"]}" y="{n["y"]}" width="160" height="50"'
                     f' as="geometry"/></mxCell>')

    def end_label(ms, side):
        ports = _ports_label([m[side + "_port"] for m in ms])
        rx = [m[side + "_sfp"] for m in ms if m.get(side + "_sfp")]
        if not rx:
            return ports, "#e2e8f0"
        worst = max(rx, key=lambda s: {"bad": 3, "warn": 2, "ok": 1}.get(s["health"], 0))
        vals = [s["rx"] for s in rx if s["rx"] is not None]
        if not vals:
            return ports, hcol.get(worst["health"], "#e2e8f0")
        rng = f"{min(vals):.1f}" if len(set(vals)) <= 1 else f"{min(vals):.1f}…{max(vals):.1f}"
        return f"{ports}<br>Rx {rng} dBm", hcol.get(worst["health"], "#e2e8f0")

    for j, l in enumerate(D["links"]):
        if l["a"] not in nid or l["b"] not in nid:
            continue
        name = l["trunk_a"] or l["trunk_b"]
        vl = l["vlans"]
        if len(vl) > 60:
            vl = vl[:57] + "…"
        val = (f"<b>{xesc(name)}</b>" if name else "") + (f"<br>VLANs: {xesc(vl)}" if vl else "")
        dash = "dashed=1;" if l["kind"] == "doc" else ""
        cells.append(f'<mxCell id="e{j}" value="{xesc(val, {chr(34): "&quot;"})}" style="edgeStyle=orthogonalEdgeStyle;'
                     f'rounded=0;html=1;strokeColor={col[l["kind"]]};strokeWidth=2;fontColor=#e2e8f0;fontSize=10;'
                     f'labelBackgroundColor=#1a1a2e;endArrow=none;{dash}" edge="1" parent="1" source="{nid[l["a"]]}"'
                     f' target="{nid[l["b"]]}"><mxGeometry relative="1" as="geometry"/></mxCell>')
        for side, x in (("a", -0.8), ("b", 0.8)):
            txt, c = end_label(l["members"], side)
            if txt:
                cells.append(f'<mxCell id="e{j}{side}" value="{xesc(txt, {chr(34): "&quot;"})}" style="edgeLabel;html=1;'
                             f'align=center;verticalAlign=middle;resizable=0;points=[];fontColor={c};fontSize=9;'
                             f'labelBackgroundColor=#1a1a2e;" vertex="1" connectable="0" parent="e{j}">'
                             f'<mxGeometry x="{x}" y="15" relative="1" as="geometry"><mxPoint as="offset"/>'
                             f'</mxGeometry></mxCell>')
    return ('<mxfile host="NetDash"><diagram name="Network Topology" id="netdash"><mxGraphModel grid="1" '
            'gridSize="10" page="1" pageWidth="3500" pageHeight="2000" background="#1a1a2e"><root>'
            '<mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(cells) +
            "</root></mxGraphModel></diagram></mxfile>")


IP_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")

# ---- device users (admin accounts + local users) from the saved config; secrets are never returned
USER_SAFE = {"accprofile", "vdom", "two-factor", "email-to", "password-expire", "comments", "remote-auth",
             "remote-group", "wildcard", "guest-auth", "type", "status", "ldap-server", "radius-server",
             "tacacs+-server", "force-password-change"}


def switch_vlan_ports(cfg):
    """FortiSwitch `config switch interface` + `config switch trunk` -> per port / trunk: type, native,
    allowed and untagged VLANs, STP (like the switch GUI's port list). Trunk members inherit the trunk's VLANs."""
    def edits(name):
        m = re.search(r"^config " + name + r"\n(.*?)^end$", cfg or "", re.M | re.S)
        return re.findall(r'^    edit "?([^"\n]+)"?\n(.*?)^    next', m.group(1), re.M | re.S) if m else []

    def val(body, key):
        m = re.search(r"^        set " + re.escape(key) + r" (.*)$", body, re.M)
        return m.group(1).strip().strip('"') if m else ""
    trunks, member_of = {}, {}
    for name, body in edits("switch trunk"):
        mm = re.search(r"^        set members (.*)$", body, re.M)
        mem = re.findall(r'"([^"]+)"', mm.group(1)) if mm else []
        trunks[name] = {"members": mem, "mode": val(body, "mode")}
        for p in mem:
            member_of[p] = name
    out = {}
    for name, body in edits("switch interface"):
        out[name] = {"type": "Trunk" if name in trunks else ("Internal" if name == "internal" else "Physical"),
                     "native": val(body, "native-vlan") or "1", "allowed": val(body, "allowed-vlans"),
                     "untagged": val(body, "untagged-vlans"), "stp": val(body, "stp-state") or "enabled",
                     "edge": val(body, "edge-port"), "description": val(body, "description"),
                     "members": trunks.get(name, {}).get("members", []), "mode": trunks.get(name, {}).get("mode", "")}
    for p, t in member_of.items():   # member ports carry the trunk's VLANs
        base = out.get(t, {})
        out[p] = {"type": "Member", "trunk": t, "native": base.get("native", "1"),
                  "allowed": base.get("allowed", ""), "untagged": base.get("untagged", ""),
                  "stp": base.get("stp", "enabled"), "edge": "", "members": [], "mode": "",
                  "description": out.get(p, {}).get("description", "")}
    return out


_PVL_CACHE = {}


def port_vlans_all(con):
    """ip -> {port: 'VLAN ranges'} for every switch with a saved config; parsed once per backup."""
    out = {}
    # only the timestamps are read here; a config (up to a few MB each) is loaded when its backup is new
    for ip, at in con.execute("SELECT ip, at FROM backups").fetchall():
        hit = _PVL_CACHE.get(ip)
        if not hit or hit[0] != at:
            cfg = (con.execute("SELECT config FROM backups WHERE ip=?", (ip,)).fetchone() or [""])[0] or ""
            m = None   # None: not a switch config (FortiGate), remembered so it is not read again
            if "config switch interface" in cfg:
                m = {}
                for p, v in switch_vlan_ports(cfg).items():
                    s = vlan_set(v.get("native") or "1") | vlan_set(v.get("allowed")) | vlan_set(v.get("untagged"))
                    m[p] = vlan_ranges(s)
            hit = _PVL_CACHE[ip] = (at, m)
        if hit[1] is not None:
            out[ip] = hit[1]
    return out


def config_users(cfg):
    out = []
    for kind, block in (("Admin", "system admin"), ("Local user", "user local")):
        m = re.search(r"^config " + block + r"\n(.*?)^end$", cfg or "", re.M | re.S)
        if not m:
            continue
        cur = None
        for line in m.group(1).splitlines():
            e = re.match(r'^    edit "?(.*?)"?$', line)
            if e:
                cur = {"kind": kind, "name": e.group(1), "trusthosts": []}
                out.append(cur)
                continue
            st = re.match(r"^        set (\S+) (.*)$", line)   # 8 spaces: the entry's own settings, not nested blocks
            if not cur or not st:
                continue
            k, v = st.group(1), st.group(2).strip()
            if "ENC " in v or (("pass" in k or "passwd" in k) and k != "password-expire") \
                    or any(x in k for x in ("key", "secret", "token", "cert", "phone")):
                continue
            if re.match(r"^(ip6-)?trusthost\d+$", k):
                if v not in ("0.0.0.0 0.0.0.0", "::/0"):
                    cur["trusthosts"].append(v)
            elif k in USER_SAFE:
                cur[k] = v.strip('"')
    return out


def qint(qs, name, default, lo=None, hi=None):
    """Whole number from the query string; a missing or malformed value gives the default, never an error."""
    try:
        v = int((qs.get(name) or [""])[0] or default)
    except (TypeError, ValueError):
        v = default
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


class BadRequest(Exception):
    pass


MAX_BODY = 512 * 1024 * 1024   # an export with every config backup is tens of MB; anything near this is a mistake
GONE = (BrokenPipeError, ConnectionAbortedError, ConnectionResetError, TimeoutError)   # the browser left
STATIC_TYPES = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
                ".mjs": "application/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
                ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png",
                ".jpg": "image/jpeg", ".ico": "image/x-icon", ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8"}


class Handler(BaseHTTPRequestHandler):
    timeout = 120   # a stalled client cannot hold a thread for ever
    _ckey = None

    def log_message(self, fmt, *a):
        pass

    def send(self, obj, code=200, ctype="application/json", extra=None):
        body = obj if isinstance(obj, (bytes, bytearray)) else json.dumps(obj, default=list).encode()
        if self._ckey and code == 200 and not extra:
            cache_put(self._ckey[0], self._ckey[1], body, ctype)
        self._ckey = None
        self._write(body, code, ctype, extra)

    def _write(self, body, code=200, ctype="application/json", extra=None):
        # compress for remote browsers only (--host 0.0.0.0): on this PC the loopback is faster than gzip
        if (len(body) > 2048 and self.client_address[0] not in ("127.0.0.1", "::1")
                and "gzip" in (self.headers.get("Accept-Encoding") or "")
                and ctype.split(";")[0] in ("application/json", "application/javascript", "text/html", "text/css",
                                           "text/plain", "application/xml", "image/svg+xml")):
            body = gzip.compress(body, 1)
            extra = {**(extra or {}), "Content-Encoding": "gzip", "Vary": "Accept-Encoding"}
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise BadRequest("bad Content-Length")
        if n < 0 or n > MAX_BODY:
            raise BadRequest("request body too large")
        return self.rfile.read(n) if n else b""

    def _run(self, fn, write):
        """Every request ends in an answer: a failure becomes a JSON error the page can show (it used to
        drop the connection and leave the page loading), and a browser that went away is not an error."""
        self._ckey = None
        try:
            return fn()
        except GONE:
            self.close_connection = True
        except BadRequest as e:
            self._fail(400, str(e))
        except json.JSONDecodeError as e:
            self._fail(400, f"invalid JSON: {e}")
        except sqlite3.OperationalError as e:
            busy = "locked" in str(e) or "busy" in str(e)
            if not busy:
                sys.stderr.write(f"[{now()}] {self.command} {self.path}\n{traceback.format_exc()}")
            self._fail(503 if busy else 500, "the database is busy, try again in a moment" if busy else f"database error: {e}")
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError) as e:
            if write:   # malformed body of a POST / PUT (wrong shape, text where a number belongs)
                self._fail(400, f"bad request: {type(e).__name__}: {e}")
            else:
                sys.stderr.write(f"[{now()}] {self.command} {self.path}\n{traceback.format_exc()}")
                self._fail(500, f"{type(e).__name__}: {e}")
        except Exception as e:  # noqa: BLE001
            sys.stderr.write(f"[{now()}] {self.command} {self.path}\n{traceback.format_exc()}")
            self._fail(500, f"{type(e).__name__}: {e}")

    def _fail(self, code, msg):
        self._ckey = None
        try:
            self._write(json.dumps({"error": msg}).encode(), code)
        except Exception:  # noqa: BLE001 - headers already sent or the socket is gone
            self.close_connection = True

    def do_GET(self):
        self._run(self._get, False)

    def do_POST(self):
        self._run(self._post, True)

    def do_PUT(self):
        self._run(self._put, True)

    def do_DELETE(self):
        self._run(self._delete, True)

    def _get(self):
        u = urlparse(self.path)
        p, qs = u.path, parse_qs(u.query)
        if p in CACHED_PATHS or p.startswith("/api/device/"):
            hit = cache_get(self.path)
            if hit:
                return self._write(hit[2], 200, hit[3])
            self._ckey = (self.path, _GEN[0])
        mc = re.match(r"^/api/console/([\w-]+)/read$", p)
        if mc:      # Console tab: long-poll for SSH output (before db(): it waits up to 15 s, no DB involved)
            import console
            if not console.allowed(self.headers, PORT):
                return self.send({"error": "console requests are only accepted from NetDash's own page"}, 403)
            try:
                s = console.get(mc.group(1))
            except KeyError as e:
                return self.send({"error": str(e.args[0]), "gone": True}, 404)
            return self.send(s.read(qint(qs, "since", 0), min(15.0, float((qs.get("wait") or ["15"])[0] or 15))))
        con = db()
        try:
            if p == "/api/state":
                # the header's live indicator, asked every few seconds by every open page: poll state plus a
                # stamp that changes whenever a poll or an import has stored new data
                def brief(P, creds):
                    s = P.state if P else {}
                    devs = (s.get("devices") or {}).values()
                    return {"running": bool(s.get("running")), "last_start": s.get("last_start"),
                            "last_end": s.get("last_end"), "next": "paused" if POLL_PAUSED else s.get("next"),
                            "interval_min": s.get("interval_min"), "paused": bool(POLL_PAUSED),
                            "ok": sum(1 for d in devs if d.get("ok")), "total": len(devs), "configured": bool(creds)}
                sw, fw = brief(POLLER, live_poll.load_creds()), brief(FW_POLLER, fw_poll.load_fw_creds())
                imp = con.execute("SELECT MAX(id) FROM imports").fetchone()[0]
                return self.send({"now": now(), "epoch": time.time(), "enabled": not NO_POLL, "paused": bool(POLL_PAUSED),
                                  "poll": sw, "fw": fw, "backup": last_backup(),
                                  "stamp": f"{imp}|{sw['last_end']}|{fw['last_end']}|{int(bool(POLL_PAUSED))}"})
            if p == "/api/config/versions":
                return self.send(confhist.versions(con, (qs.get("ip") or [""])[0]))
            if p == "/api/config/diff":
                d = confhist.diff(con, qint(qs, "a", 0), qint(qs, "b", 0))
                return self.send(d) if d else self.send({"error": "no such pair of versions"}, 404)
            if p == "/api/config/version":
                v = confhist.text(con, qint(qs, "id", 0))
                if not v:
                    return self.send({"error": "no such version"}, 404)
                host = (con.execute("SELECT host FROM devices WHERE ip=?", (v[0],)).fetchone() or [None])[0] or v[0]
                name = re.sub(r"[^\w.-]", "_", f"{host}-{v[1].replace(':', '').replace(' ', '-')}") + ".conf"
                disp = {"Content-Disposition": f'attachment; filename="{name}"'} if "dl" in qs else {}
                return self.send(v[2].encode(), ctype="text/plain; charset=utf-8", extra=disp)
            if p == "/api/locate":     # where is this IP / MAC plugged in
                hosts = {r["ip"]: r["host"] for r in con.execute("SELECT ip, host FROM devices")}
                lldp = {(n["ip"], n.get("local_port")): f"{n.get('neighbor_host') or ''} {n.get('neighbor_port') or ''}".strip()
                        for n in records(con, "lldp_neighbors")}
                descs = {(ip, port): v["desc"] for ip, t in port_states(con).items() for port, v in t["ports"].items() if v["desc"]}
                return self.send(mactable.locate(con, (qs.get("q") or [""])[0], hosts, lldp, descs))
            if p == "/api/alerts":
                return self.send(alerts.view(sys.modules[__name__], con))
            if p == "/api/devices":
                return self.send(device_list(con))
            if p == "/api/snmp":      # SNMP settings as the pages may see them: saved or not, never the community
                import snmp
                return self.send(snmp.public())
            if p in ("/api/snmp/check", "/api/snmp/test"):
                # device page, SNMP tab: what the config backup says about SNMP access for this PC (check), and
                # with test a live read-only query. Only inventoried devices: NetDash is not an SNMP scanner.
                import snmp
                ip = (qs.get("ip") or [""])[0]
                if not con.execute("SELECT 1 FROM devices WHERE ip=?", (ip,)).fetchone():
                    return self.send({"error": "not a device in the inventory"}, 404)
                bk = con.execute("SELECT config, at FROM backups WHERE ip=?", (ip,)).fetchone()
                pc = snmp.source_ip(ip)
                out = {"settings": snmp.public(), "pc_ip": pc, "backup_at": bk[1] if bk else None,
                       "readiness": snmp.readiness(bk[0], ip, pc) if bk else None}
                if p == "/api/snmp/test":
                    out["probe"] = snmp.probe(ip)
                return self.send(out)
            # state changes between scans: recent events, the scan list, and any two scans compared
            if p in ("/api/events", "/api/events/scans", "/api/events/compare"):
                import events
                if p == "/api/events/scans":
                    return self.send(events.scans(con))
                if p == "/api/events/compare":
                    a, b = (qs.get("from") or [""])[0], (qs.get("to") or [""])[0]
                    if not a or not b:
                        return self.send({"error": "from and to are scan times"}, 400)
                    return self.send(events.compare(con, a, b))
                return self.send(events.recent(con, qint(qs, "hours", 24, 1, 24 * 180)))
            # SolarWinds maps (Warehouse / Plant tabs): stored map + NetDash's own SSH poll data
            if p == "/api/scan":   # subnet auto-detect progress
                import subnet_scan
                return self.send(subnet_scan.status())
            # firewall map: FortiGate drawing + checks against the imported firewall data
            # optics history per link: cuts (dark periods) and Rx over time
            if p == "/api/history":
                import history
                return self.send(history.build(con, sys.modules[__name__], qint(qs, "hours", 24, 1, 24 * 90)))
            # network health report: VLAN / OSPF mismatches and dark fibre, built from the stored data
            if p in ("/api/report", "/api/report.pdf", "/api/report/summary", "/api/reports"):
                import make_report
                me = sys.modules[__name__]
                if p == "/api/reports":
                    return self.send(make_report.saved())
                if p == "/api/report/summary":
                    return self.send(make_report.summary(make_report.collect(con, me)))
                kind = (qs.get("kind") or ["network"])[0]
                if kind not in make_report.KINDS:
                    return self.send({"error": "kind must be network or fiber"}, 400)
                if p == "/api/report":
                    return self.send(make_report.render(make_report.collect(con, me), kind).encode(), ctype="text/html; charset=utf-8")
                try:
                    out = make_report.save(con, me, kind, pdf=True)
                except Exception as e:  # noqa: BLE001  (no Edge, print timeout)
                    return self.send({"error": str(e)}, 500)
                with open(out["pdf"], "rb") as fh:
                    data = fh.read()
                return self.send(data, ctype="application/pdf",
                                 extra={"Content-Disposition": f'attachment; filename="{os.path.basename(out["pdf"])}"'})
            m = re.match(r"^/reports/([^/]+)$", p)
            if m:
                import make_report
                name = unquote(m.group(1))
                f = os.path.join(make_report.REPORTS, name)
                if not make_report.NAME_RE.match(name) or not os.path.isfile(f):
                    return self.send({"error": "no such report"}, 404)
                with open(f, "rb") as fh:
                    data = fh.read()
                pdf = name.endswith(".pdf")
                return self.send(data, ctype="application/pdf" if pdf else "text/html; charset=utf-8",
                                 extra={"Content-Disposition": f'{"attachment" if pdf else "inline"}; filename="{name}"'})
            if p == "/api/summary":
                devs = device_list(con)
                imp = [dict(r) for r in con.execute("SELECT * FROM imports ORDER BY id DESC LIMIT 10")]
                cnt = {r["category"]: r["n"] for r in
                       con.execute("SELECT category, COUNT(*) n FROM records GROUP BY category")}
                return self.send({"devices": len(devs), "counts": cnt, "imports": imp,
                                  "findings": findings(con)})
            m = re.match(r"^/api/device/([^/]+)/events$", p)
            if m:   # device page, Events tab: this device's history (filtered in the page), or the same rows as CSV
                import events
                ip = unquote(m.group(1))
                r = events.device(con, ip, qint(qs, "hours", 168, 1, 24 * events.EVENT_DAYS), qint(qs, "limit", 5000, 1, 20000))
                if (qs.get("format") or [""])[0] == "csv":
                    host = (con.execute("SELECT host FROM devices WHERE ip=?", (ip,)).fetchone() or [None])[0] or ip
                    name = re.sub(r"[^\w.-]", "_", f"{host}-events-{r['hours']}h") + ".csv"
                    return self.send(events.to_csv(r["events"]).encode("utf-8"), ctype="text/csv; charset=utf-8",
                                     extra={"Content-Disposition": f'attachment; filename="{name}"'})
                return self.send(r)
            m = re.match(r"^/api/device/([^/]+)$", p)
            if m:
                import events
                ip = unquote(m.group(1))
                d = con.execute("SELECT * FROM devices WHERE ip=?", (ip,)).fetchone()
                if not d:
                    return self.send({"error": "not found"}, 404)
                bk = con.execute("SELECT at, config FROM backups WHERE ip=?", (ip,)).fetchone()
                fb = None if bk else (kv_get(con, "parsed_cfg_fallback") or {}).get(ip)
                out = {"device": dict(d), "ping": _ping.get(ip), "has_backup": bool(bk or fb),
                       "backup_at": bk[0] if bk else (fb.get("backup_at") if fb else None)}
                for c in CATEGORIES:
                    out[c] = records(con, c, ip)
                cf = [bk[1] or ""] if bk else None
                out["users"] = config_users(cf[0]) if cf else (fb.get("users") or [] if fb else [])
                out["swports"] = {k: dict(v) for k, v in (switch_vlan_ports(cf[0]) if cf else (fb.get("swports") or {} if fb else {})).items()}
                tr = {t.get("name"): t.get("stp_state", "") for t in out.get("trunks") or []}
                for k, v in out["swports"].items():
                    if v["type"] == "Trunk" and tr.get(k):
                        v["stp_live"] = tr[k]
                ps = port_states(con, [ip]).get(ip) or {}
                out["ports_at"] = ps.get("at")
                out["mac"] = mactable.device_rows(con, ip)
                out["config_versions"] = len(confhist.versions(con, ip))
                out["event_count"] = events.count(con, ip)
                out["ports"] = sorted(({"port": p, **v} for p, v in (ps.get("ports") or {}).items()),
                                      key=lambda x: (_portnum(x["port"]), x["port"]))
                return self.send(out)
            m = re.match(r"^/api/backup/([^/]+)$", p)
            if m:
                ip = unquote(m.group(1))
                r = con.execute("SELECT b.config, d.host FROM backups b LEFT JOIN devices d ON d.ip=b.ip"
                                " WHERE b.ip=?", (ip,)).fetchone()
                if not r:
                    return self.send({"error": "no backup"}, 404)
                name = re.sub(r"[^\w.-]", "_", r["host"] or ip) + ".conf"
                disp = {"Content-Disposition": f'attachment; filename="{name}"'} if "dl" in qs else {}
                return self.send((r["config"] or "").encode(), ctype="text/plain; charset=utf-8", extra=disp)
            if p == "/api/diagram":   # the Core page: access switches are left to their site tabs
                st = (qs.get("site") or [""])[0]
                return self.send(diagram(con, tier=None if st else (qs.get("tier") or ["core"])[0], site=st))
            if p == "/api/sitemap":    # site access tab (HQ): access switches + the switches they hang off
                return self.send(site_map(con, (qs.get("site") or ["HQ"])[0]))
            if p == "/api/diagram.drawio":
                return self.send(export_drawio(con).encode(), ctype="application/xml; charset=utf-8",
                                 extra={"Content-Disposition": 'attachment; filename="NetDash_Topology.drawio"'})
            if p == "/api/poll/log":
                since, limit = qint(qs, "since", 0, 0), qint(qs, "limit", 800, 1, 3000)
                rows = [dict(r) for r in con.execute(
                    "SELECT * FROM poll_log WHERE id > ? ORDER BY id DESC LIMIT ?", (since, limit))]
                return self.send(rows[::-1])
            if p == "/api/poll":
                return self.send(POLLER.status() if POLLER else {"configured": False, "error": "poller not loaded"})
            if p == "/api/fw-poll":
                return self.send(FW_POLLER.status() if FW_POLLER else {"configured": False, "error": "poller not loaded"})
            if p == "/api/sfp":
                hosts = {r["ip"]: r["host"] for r in con.execute("SELECT ip, host FROM devices")}
                return self.send([{**o, "host": hosts.get(o["ip"], o["ip"])} for o in records(con, "sfp")])
            if p == "/api/topology":
                return self.send(topology(con, qs.get("external", ["0"])[0] == "1"))
            if p == "/api/search" and "facets" in qs:      # the Search page: hits plus counts for its filters
                cats = [c for c in (qs.get("cat") or [""])[0].split(",") if c]
                return self.send(search_filtered(con, qs.get("q", [""])[0], cats, (qs.get("site") or [""])[0], (qs.get("dev") or [""])[0]))
            if p == "/api/search":
                return self.send(search(con, qs.get("q", [""])[0]))
            if p == "/api/vlans":
                return self.send(vlan_summary(con))
            # Store tab: installed part numbers (models + optics) next to the operator's stock
            if p == "/api/store":
                import store
                with _lock, db() as scon:   # own connection: the first call creates store_items
                    return self.send(store.build(scon))
            # Export page: choose parts / devices / time range, download one JSON file
            if p == "/api/export/info":
                import exporter
                return self.send(exporter.info(con, sys.modules[__name__]))
            if p == "/api/export" and qs.get("parts"):
                import exporter
                parts = [x for x in qs["parts"][0].split(",") if x]
                ips = {x for x in (qs.get("devices") or [""])[0].split(",") if x} or None
                hours = qint(qs, "hours", 168, 1, 24 * 180)
                doc = exporter.build(con, sys.modules[__name__], parts, ips, hours)
                stamp = now().replace("-", "").replace(":", "").replace(" ", "-")
                return self.send(exporter.dumps(doc).encode(), ctype="application/json; charset=utf-8",
                                 extra={"Content-Disposition": f'attachment; filename="netdash-export-{stamp}.json"'})
            if p == "/api/export":
                doc = {"scan_name": "NetDash export", "exported_at": now(),
                       "devices": [{k: d[k] for k in ("ip", "host", "device_type", "site", "role", "notes")}
                                   for d in device_list(con)]}
                for c in CATEGORIES:
                    doc[c] = records(con, c)
                doc["device_backups"] = [{"ip": r[0], "config": r[1], "at": r[2]} for r in
                                         con.execute("SELECT ip, config, at FROM backups")]
                return self.send(json.dumps(doc, indent=1).encode(),
                                 extra={"Content-Disposition": 'attachment; filename="netdash_export.json"'})
            return self.static(p)
        finally:
            con.close()

    def static(self, p):
        p = "/index.html" if p in ("", "/") else p
        f = os.path.normpath(os.path.join(STATIC, unquote(p).lstrip("/\\")))
        # inside ./static only (a sibling folder named "static-x" does not pass), and only known file types:
        # the .bak-* copies kept beside the pages are not served
        ctype = STATIC_TYPES.get(os.path.splitext(f)[1].lower())
        if not f.startswith(STATIC + os.sep) or not ctype or not os.path.isfile(f):
            return self.send({"error": "not found"}, 404)
        with open(f, "rb") as fh:
            self.send(fh.read(), ctype=ctype)

    def _post(self):
        p = urlparse(self.path).path
        if True:
            if p.startswith("/api/console"):   # Console tab: SSH shells (a WRITE path to the devices, see console.py)
                import console
                if not console.allowed(self.headers, PORT):
                    return self.send({"error": "console requests are only accepted from NetDash's own page"}, 403)
                d = json.loads(self.body() or b"{}")
                try:
                    if p == "/api/console/open":
                        with db() as con:
                            row = con.execute("SELECT ip, host, role FROM devices WHERE ip=?", (str(d.get("ip", "")),)).fetchone()
                        ip = str(d.get("ip", "")).strip()
                        if not row and not re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", ip):
                            return self.send({"error": "unknown device"}, 400)
                        user, pw, host = (d.get("user") or "").strip() or None, d.get("password") or None, row["host"] if row else ip
                        return self.send(console.open_session(
                            sys.modules[__name__], ip, host, row["role"] if row else "",
                            user, pw, int(d.get("cols") or 160), int(d.get("rows") or 40)))
                    m = re.match(r"^/api/console/([\w-]+)/(send|resize|sfp-power)$", p)
                    if not m:
                        return self.send({"error": "not found"}, 404)
                    if m.group(2) == "sfp-power":
                        return self.send(console.sfp_power(sys.modules[__name__], m.group(1)))
                    s = console.get(m.group(1))
                    if m.group(2) == "send":
                        s.send(str(d.get("data", "")))
                    else:
                        s.resize(d.get("cols", 160), d.get("rows", 40))
                    return self.send({"ok": True})
                except KeyError as e:
                    return self.send({"error": str(e.args[0]), "gone": True}, 404)
                except ValueError as e:
                    return self.send({"error": str(e)}, 400)
            if p == "/api/store":              # Store tab: add an item to the operator's stock
                import store
                d = json.loads(self.body() or b"{}")
                try:
                    with _lock, db() as con:
                        new_id = store.add(con, d, now())
                except ValueError as e:
                    return self.send({"error": str(e)}, 400)
                return self.send({"ok": True, "id": new_id})
            if p == "/api/import":
                raw = self.body()
                doc = json.loads(raw.decode("utf-8-sig"))
                if not isinstance(doc, dict) or "devices" not in doc:
                    return self.send({"error": "Not an *_ai_context.json export (no 'devices' key)"}, 400)
                bad = next((k for k in ["devices", "device_backups"] + CATEGORIES if doc.get(k) is not None and (
                    not isinstance(doc[k], list) or any(not isinstance(r, dict) for r in doc[k]))), None)
                if bad:   # checked before anything is written, so a broken file changes nothing
                    return self.send({"error": f"'{bad}' must be a list of objects"}, 400)
                return self.send(import_export(doc, self.headers.get("X-Filename", "upload")))
            if p == "/api/import-sfp":
                try:
                    return self.send(import_sfp_csv(self.body().decode("utf-8-sig", "replace"),
                                                    self.headers.get("X-Filename", "sfp.csv")))
                except ValueError as e:
                    return self.send({"error": str(e)}, 400)
            if p == "/api/import-drawio":
                try:
                    return self.send(import_drawio(self.body().decode("utf-8"),
                                                   self.headers.get("X-Filename", "diagram.drawio")))
                except Exception as e:
                    return self.send({"error": f"could not read draw.io file: {e}"}, 400)
            if p in ("/api/scan/start", "/api/scan/stop"):   # auto-detect FortiSwitches in a subnet
                import subnet_scan
                if p.endswith("stop"):
                    subnet_scan.stop()
                    return self.send(subnet_scan.status())
                d = json.loads(self.body() or b"{}")
                try:
                    return self.send(subnet_scan.start(sys.modules[__name__], d.get("subnets", ""), d.get("site", "")))
                except (ValueError, RuntimeError) as e:
                    return self.send({"error": str(e)}, 400)
            if p.startswith("/api/poll/accounts"):   # Polling page: extra SSH accounts (poll_accounts.py)
                import console
                import poll_accounts
                # the page on this device only, never the Tailscale or online copy: a password is sent here
                if not console.allowed(self.headers, PORT, local_only=True):
                    return self.send({"error": "Poll accounts can only be changed on the device NetDash runs on"}, 403)
                d = json.loads(self.body() or b"{}")
                try:
                    if p == "/api/poll/accounts":
                        main = live_poll.load_creds()
                        return self.send({"accounts": poll_accounts.public(), "main": main["user"] if main else None,
                                          "main_added": bool(main and main.get("name"))})
                    if p == "/api/poll/accounts/add":
                        pw, ip = str(d.get("pass") or ""), str(d.get("test_ip") or "").strip()
                        name, user, nets = poll_accounts.check_new(d.get("name"), d.get("user"), pw, d.get("networks"),
                                                                   bool(live_poll.load_creds()))
                        with db() as con:
                            row = con.execute("SELECT host, role FROM devices WHERE ip=?", (ip,)).fetchone()
                        if not row or row["role"] == "firewall":
                            return self.send({"error": "Choose a switch from the inventory to test the login on"}, 400)
                        if nets and not poll_accounts.in_networks(ip, nets):
                            return self.send({"error": f"The test switch {ip} is not in the networks you entered"}, 400)
                        try:        # one try only: a wrong password is never repeated, and never saved
                            host = live_poll.test_login(ip, {"user": user, "pass": pw})
                        except Exception as e:  # noqa: BLE001
                            why = (f"{row['host'] or ip} refused this login" if type(e).__name__ == "AuthenticationException"
                                   else f"Could not test on {row['host'] or ip}: {str(e)[:160]}")
                            return self.send({"error": why + ". The account was not saved"}, 400)
                        rows = poll_accounts.add(name, user, pw, nets, now())
                        if POLLER:
                            POLLER.log("info", f"Poll account added: {name} ({user}), {', '.join(nets) or 'all switches'}")
                        return self.send({"accounts": rows, "tested": host or row["host"] or ip})
                    if p == "/api/poll/accounts/enable":
                        return self.send({"accounts": poll_accounts.set_enabled(str(d.get("id") or ""), d.get("enabled"))})
                    if p == "/api/poll/accounts/remove":
                        return self.send({"accounts": poll_accounts.remove(str(d.get("id") or ""))})
                    return self.send({"error": "not found"}, 404)
                except ValueError as e:
                    return self.send({"error": str(e)}, 400)
            if p == "/api/poll/pause":       # Desktop "Stop polling": abort any running poll + pause timed polling
                return self.send(set_poll_paused(True))
            if p == "/api/poll/resume":      # Desktop "Resume polling": re-enable timed polling
                return self.send(set_poll_paused(False))
            if p == "/api/poll/stop":        # "Stop poll" (PC and phone): stop running switch and/or firewall poll
                d = json.loads(self.body() or b"{}")
                if d.get("pause"):
                    return self.send(set_poll_paused(True))
                sw_run = bool(POLLER and (POLLER.lock.locked() or POLLER.state.get("running")))
                fw_run = bool(FW_POLLER and (FW_POLLER.lock.locked() or FW_POLLER.state.get("running")))
                if not sw_run and not fw_run:
                    return self.send({"error": "No poll is running on this device"}, 409)
                if sw_run:
                    POLLER.stop_req.set()
                    POLLER.wake.clear()
                    POLLER.log("warn", "Stop requested: switches not started yet are skipped; open sessions finish their switch")
                if fw_run:
                    FW_POLLER.stop_req.set()
                    FW_POLLER.wake.clear()
                    FW_POLLER.log("warn", "Stop requested: firewalls not started yet are skipped; open sessions finish their firewall")
                return self.send({"ok": True, "switches": sw_run, "firewalls": fw_run})
            if p == "/api/poll/recheck":     # Recheck button: poll just these switches again, refused logins forgotten
                if not POLLER or not live_poll.load_creds():
                    return self.send({"error": "SSH credentials are not set"}, 400)
                d = json.loads(self.body() or b"{}")
                ips = [str(x) for x in (d.get("ips") or [])][:200]
                if not ips:
                    return self.send({"error": "no switch given"}, 400)
                if not POLLER.recheck(ips):
                    return self.send({"error": "A poll is running - recheck when it has finished"}, 409)
                return self.send({"ok": True, "n": len(ips)})
            if p == "/api/poll/run":
                if not POLLER or not live_poll.load_creds():
                    return self.send({"error": "No poll account yet: add one on the Polling page"}, 400)
                if MANUAL_POLL:      # no timer is running: poll once, now
                    POLLER.force_config = True
                    threading.Thread(target=POLLER.cycle, daemon=True, name="netdash-manual-poll").start()
                else:
                    POLLER.trigger()
                return self.send({"ok": True})
            if p == "/api/fw-poll/run":
                if not FW_POLLER or not fw_poll.load_fw_creds():
                    return self.send({"error": "SSH credentials are not set: run python set_credentials.py in the netdash folder"}, 400)
                if FW_POLLER.state.get("running"):
                    return self.send({"error": "a firewall poll is already running"}, 409)
                if MANUAL_POLL:
                    threading.Thread(target=FW_POLLER.cycle, daemon=True).start()
                else:
                    FW_POLLER.trigger()
                return self.send({"ok": True})
            if p == "/api/layout/commit":
                # make the current (dragged) arrangement the base layout that Reset returns to
                K = lkeys(site_q(self.path))
                with _lock, db() as con:
                    diag = kv_get(con, K[0], {"nodes": [], "links": []})
                    lay = kv_get(con, K[1], {})
                    have = {n["host"].lower() for n in diag["nodes"]}
                    for n in diag["nodes"]:
                        if n["host"].lower() in lay:
                            n["x"], n["y"] = lay[n["host"].lower()]["x"], lay[n["host"].lower()]["y"]
                    hosts = {r[0].lower(): r[0] for r in con.execute("SELECT host FROM devices") if r[0]}
                    for h, xy in lay.items():  # inventory switches that were never in the drawing
                        if h not in have and h in hosts:
                            diag["nodes"].append({"host": hosts[h], "mgmt": "", "x": xy["x"], "y": xy["y"], "w": 160, "h": 50})
                    kv_set(con, K[0], diag)
                    kv_set(con, K[1], {})
                return self.send({"ok": True, "nodes": len(diag["nodes"])})
            if p == "/api/devices":
                d = json.loads(self.body() or b"{}")
                ip = (d.get("ip") or "").strip()
                if not IP_RE.match(ip):
                    return self.send({"error": "valid IPv4 management address required"}, 400)
                host, dtype = d.get("host", "").strip(), d.get("device_type", "").strip()
                ts = now()
                with _lock, db() as con:
                    if con.execute("SELECT 1 FROM devices WHERE ip=?", (ip,)).fetchone():
                        return self.send({"error": f"{ip} already exists"}, 409)
                    con.execute("INSERT INTO devices VALUES(?,?,?,?,?,?,?,?,?,?)",
                                (ip, host, dtype, d.get("site") or guess_site(host),
                                 d.get("role") or guess_role(host, dtype),
                                 d.get("vendor") or guess_vendor(dtype), d.get("notes", ""), "manual", ts, ts))
                    tombs = kv_get(con, "deleted_devices") or {}
                    if tombs.pop(ip, None) is not None:
                        kv_set(con, "deleted_devices", tombs)
                return self.send({"ok": True, "ip": ip}, 201)
            if p == "/api/alerts/test":
                res = alerts.test(sys.modules[__name__])
                if not res:
                    return self.send({"error": "No channel is set up yet"}, 400)
                return self.send({"results": res})
            if p == "/api/ping":
                d = json.loads(self.body() or b"{}")
                ips = d.get("ips")
                if not ips:
                    with db() as con:
                        ips = [r[0] for r in con.execute("SELECT ip FROM devices")]
                ips = [i for i in ips if isinstance(i, str) and IP_RE.match(i)][:4096]
                return self.send(ping_all(ips))
            return self.send({"error": "not found"}, 404)

    def _put(self):
        ms = re.match(r"^/api/store/(\d+)$", urlparse(self.path).path)
        if ms:                                                  # Store tab: change one stock item
            import store
            d = json.loads(self.body() or b"{}")
            try:
                with _lock, db() as con:
                    n = store.update(con, ms.group(1), d, now())
            except ValueError as e:
                return self.send({"error": str(e)}, 400)
            return self.send({"ok": True} if n else {"error": "no such item"}, 200 if n else 404)
        if urlparse(self.path).path == "/api/edge-layout":
            upd = json.loads(self.body() or b"{}")
            K = lkeys(site_q(self.path))
            with _lock, db() as con:
                e = kv_get(con, K[2], {})
                for k, v in upd.items():
                    if v is None:
                        e.pop(k, None)
                    else:
                        # m: middle segment; a / b: each end's slide along its box side
                        keep = {f: round(float(v[f])) for f in ("m", "a", "b") if v.get(f) is not None}
                        # sa / sb: which side of each switch the link connects to (user's choice)
                        keep.update({f: v[f] for f in ("sa", "sb") if v.get(f) in ("T", "B", "L", "R")})
                        # w: positions of the inner segments of a hand-edited route (draw.io-style waypoints)
                        if isinstance(v.get("w"), list) and len(v["w"]) <= 24:
                            keep["w"] = [round(float(x), 2) for x in v["w"]]
                        if keep:
                            e[k] = keep
                        else:
                            e.pop(k, None)
                kv_set(con, K[2], e)
            return self.send({"ok": True})
        if urlparse(self.path).path == "/api/findings/ack":     # "known, leave it": the finding moves to Acknowledged
            d = json.loads(self.body() or b"{}")
            keys = [str(k) for k in (d.get("keys") if isinstance(d.get("keys"), list) else [d.get("key")]) if k][:5000]
            if not keys:
                return self.send({"error": "key required"}, 400)
            with _lock, db() as con:
                con.executemany("INSERT OR REPLACE INTO finding_acks VALUES(?,?,?)",
                                [(k, str(d.get("note") or "")[:300], now()) for k in keys])
            return self.send({"ok": True})
        if urlparse(self.path).path == "/api/alerts/rules":
            d = json.loads(self.body() or b"{}")
            with _lock, db() as con:
                return self.send(alerts.set_rules(sys.modules[__name__], con, d))
        if urlparse(self.path).path == "/api/alerts/channel":
            d = json.loads(self.body() or b"{}")
            try:
                alerts.set_channel(str(d.get("name") or ""), d)
            except ValueError as e:
                return self.send({"error": str(e)}, 400)
            return self.send({"ok": True, "channels": alerts.channels_public()})
        if urlparse(self.path).path == "/api/layout":
            pos = json.loads(self.body() or b"{}")
            K = lkeys(site_q(self.path))
            with _lock, db() as con:
                lay = kv_get(con, K[1], {})
                for h, xy in pos.items():
                    lay[h.lower()] = {"x": round(float(xy["x"])), "y": round(float(xy["y"]))}
                kv_set(con, K[1], lay)
            return self.send({"ok": True})
        m = re.match(r"^/api/device/([^/]+)$", urlparse(self.path).path)
        if not m:
            return self.send({"error": "not found"}, 404)
        ip = unquote(m.group(1))
        d = json.loads(self.body() or b"{}")
        new_ip = str(d.get("ip") or "").strip()
        if new_ip and new_ip != ip:          # management IP changed: move the device and everything stored under it
            import ipaddress
            try:
                new_ip = str(ipaddress.IPv4Address(new_ip))
            except ValueError:
                return self.send({"error": f"{new_ip} is not a valid IPv4 address"}, 400)
            old_ip = ip
            with _lock, db() as con:
                if not con.execute("SELECT 1 FROM devices WHERE ip=?", (old_ip,)).fetchone():
                    return self.send({"error": f"{old_ip} is not in the inventory"}, 404)
                if con.execute("SELECT 1 FROM devices WHERE ip=?", (new_ip,)).fetchone():
                    return self.send({"error": f"{new_ip} is already in the inventory"}, 409)
                for (tb,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
                    if tb == "poll_log" or not any(c[1] == "ip" for c in con.execute(f'PRAGMA table_info("{tb}")')):
                        continue        # the poll log keeps the address each line was written with
                    con.execute(f'UPDATE OR REPLACE "{tb}" SET ip=? WHERE ip=?', (new_ip, old_ip))
                tombs = kv_get(con, "deleted_devices") or {}
                tombs.pop(new_ip, None)
                tombs[old_ip] = {"at": now(), "replaced_by": new_ip}
                kv_set(con, "deleted_devices", tombs)
            _ping.pop(old_ip, None)
            _SNAP_CACHE.pop(old_ip, None)
            _PVL_CACHE.pop(old_ip, None)
            for P in (POLLER, FW_POLLER):
                if P:
                    (P.state.get("devices") or {}).pop(old_ip, None)
                    P.auth_blocked.pop(old_ip, None)
            ip = new_ip
        fields = [k for k in ("host", "device_type", "site", "role", "vendor", "notes") if k in d]
        if not fields:
            return self.send({"ok": True, "ip": ip})
        with _lock, db() as con:
            # values are stored as text (a number or null from the page would otherwise fail in SQLite)
            n = con.execute(f"UPDATE devices SET {', '.join(k + '=?' for k in fields)}, updated_at=? WHERE ip=?",
                            ["" if d[k] is None else str(d[k]) for k in fields] + [now(), ip]).rowcount
        if n != 1:
            return self.send({"error": f"{ip} is not in the inventory"}, 404)
        return self.send({"ok": True, "ip": ip})

    def _delete(self):
        mc = re.match(r"^/api/console/([\w-]+)$", urlparse(self.path).path)
        if mc:                                                  # Console tab: close one SSH shell
            import console
            if not console.allowed(self.headers, PORT):
                return self.send({"error": "console requests are only accepted from NetDash's own page"}, 403)
            return self.send({"ok": console.close(mc.group(1))})
        ms = re.match(r"^/api/store/(\d+)$", urlparse(self.path).path)
        if ms:                                                  # Store tab: remove one stock item
            import store
            with _lock, db() as con:
                n = store.delete(con, ms.group(1))
            return self.send({"ok": True} if n else {"error": "no such item"}, 200 if n else 404)
        if urlparse(self.path).path == "/api/findings/ack":     # reopen an acknowledged finding
            key = (parse_qs(urlparse(self.path).query).get("key") or [""])[0]
            with _lock, db() as con:
                con.execute("DELETE FROM finding_acks WHERE key=?", (key,))
            return self.send({"ok": True})
        if urlparse(self.path).path == "/api/layout":
            K = lkeys(site_q(self.path))
            with _lock, db() as con:
                kv_set(con, K[1], {})
                kv_set(con, K[2], {})
            return self.send({"ok": True})
        m = re.match(r"^/api/device/([^/]+)$", urlparse(self.path).path)
        if not m:
            return self.send({"error": "not found"}, 404)
        ip = unquote(m.group(1))
        replaced_by = (parse_qs(urlparse(self.path).query).get("replaced_by") or [""])[0].strip()
        purge_device_ip(ip, replaced_by=replaced_by, tombstone=True)
        return self.send({"ok": True})


def purge_device_ip(ip, replaced_by="", tombstone=True, at=None):
    """Remove a deleted or IP-migrated device from all tables, caches, and poller status, and record a
    tombstone so importing an older export does not re-import the old IP."""
    ts = at or now()
    with _lock, db() as con:
        con.execute("DELETE FROM devices WHERE ip=?", (ip,))
        con.execute("DELETE FROM records WHERE ip=?", (ip,))
        con.execute("DELETE FROM backups WHERE ip=?", (ip,))
        con.execute("DELETE FROM scans WHERE ip=?", (ip,))
        con.execute("DELETE FROM optics_samples WHERE ip=?", (ip,))
        con.execute("DELETE FROM optics_events WHERE ip=?", (ip,))
        con.execute("DELETE FROM mac_tables WHERE ip=?", (ip,))
        con.execute("DELETE FROM config_versions WHERE ip=?", (ip,))
        fb = kv_get(con, "parsed_cfg_fallback") or {}
        if fb.pop(ip, None) is not None:
            kv_set(con, "parsed_cfg_fallback", fb)
        if tombstone:
            tombs = kv_get(con, "deleted_devices") or {}
            prev = tombs.get(ip) or {}
            tombs[ip] = {"at": max(str(prev.get("at") or ""), ts), "replaced_by": replaced_by or prev.get("replaced_by") or ""}
            kv_set(con, "deleted_devices", tombs)
    _ping.pop(ip, None)
    _SNAP_CACHE.pop(ip, None)
    _PVL_CACHE.pop(ip, None)
    for P in (POLLER, FW_POLLER):
        if P:
            (P.state.get("devices") or {}).pop(ip, None)
            P.auth_blocked.pop(ip, None)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8088)
    ap.add_argument("--no-poll", action="store_true", help="serve the stored data without SSH-polling the switches")
    ap.add_argument("--manual-poll", action="store_true", help="no timed polls: polls once each time Poll now is pressed")
    ap.add_argument("--import", dest="imports", action="append", default=[], metavar="FILE")
    ap.add_argument("--import-sfp", action="append", default=[], metavar="CSV")
    ap.add_argument("--import-drawio", metavar="FILE")
    ap.add_argument("--backup", action="store_true", help="write a database backup to ./backups now and exit")
    a = ap.parse_args()
    init_db()
    if a.backup:
        print(backup_db(force=True))
        return 0
    for f in a.imports:
        with open(f, encoding="utf-8-sig") as fh:
            r = import_export(json.load(fh), os.path.basename(f))
        print(f"imported {os.path.basename(f)}: {r['devices']} devices")
    for f in a.import_sfp:
        with open(f, encoding="utf-8-sig") as fh:
            r = import_sfp_csv(fh.read(), os.path.basename(f))
        print(f"imported {os.path.basename(f)}: {r['rows']} transceivers on {r['switches']} switches")
    if a.import_drawio:
        with open(a.import_drawio, encoding="utf-8") as fh:
            r = import_drawio(fh.read(), os.path.basename(a.import_drawio))
        print(f"imported {os.path.basename(a.import_drawio)}: {r['nodes']} boxes, {r['links']} links")
    if a.imports or a.import_sfp or a.import_drawio:
        return
    import history
    with db() as con:
        history.seed_from_current(con, sys.modules[__name__])
    if sys.platform == "win32":
        ThreadingHTTPServer.allow_reuse_address = False
    # a page opens many requests at once; the default backlog of 5 refuses the rest while the server is busy
    ThreadingHTTPServer.request_queue_size = 128
    try:
        httpd = ThreadingHTTPServer((a.host, a.port), Handler)
    except OSError as e:
        if getattr(e, "winerror", None) == 10048 or "Address already in use" in str(e):
            print(f"[NetDash] Server is already running on http://{a.host}:{a.port}/ (port in use).")
            return 0
        raise

    global POLLER, FW_POLLER, NO_POLL, PORT, MANUAL_POLL, POLL_PAUSED
    NO_POLL, PORT, MANUAL_POLL = bool(a.no_poll), a.port, bool(a.manual_poll)
    with db() as con:
        POLL_PAUSED = bool(kv_get(con, "poll_paused", False))
    POLLER = live_poll.Poller(sys.modules[__name__])
    FW_POLLER = fw_poll.FwPoller(sys.modules[__name__])
    threading.Thread(target=_maintain_loop, daemon=True, name="netdash-maintain").start()
    if not a.no_poll and not MANUAL_POLL:
        POLLER.start()
        threading.Thread(target=FW_POLLER._loop, daemon=True, name="netdash-fw-poller").start()
    print(f"NetDash on http://{a.host}:{a.port}  (db: {DB_PATH})  "
          + ("live poll off (--no-poll)" if a.no_poll else
             f"live poll every {live_poll.INTERVAL_MIN} min, firewalls every {fw_poll.INTERVAL_MIN // 60} h")
          + ("" if live_poll.load_creds() else "  [no SSH credentials yet]"))
    httpd.serve_forever()


if __name__ == "__main__":
    sys.exit(main())
