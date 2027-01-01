"""Read-only SNMP for NetDash: v2c (v1 fallback), standard library only, like the rest of NetDash.

It only reads: GET, GETNEXT and GETBULK. There is no SET in this module.

The community is saved by set_snmp.py (typed at a hidden prompt) in snmp.json beside this file, readable only
by your Windows account, and never sent to the browser. NETDASH_SNMP_COMMUNITY overrides it.

    python snmp.py 192.0.2.13          test one device: system info and every interface with its counters
    python snmp.py --audit             which switches' config backups enable SNMP and allow this PC (no network)

Two things decide whether a FortiSwitch answers:
  * config system snmp sysinfo: status enable, and a community (config system snmp community) whose hosts
    include this PC (or no host restriction) with v2c queries enabled;
  * "snmp" in allowaccess on the interface NetDash reaches (config system interface).
A wrong community, a host not in the list and a missing allowaccess all look the same from outside: no answer.
readiness() reads the config backup to tell them apart.
"""
import json
import os
import random
import re
import socket
import sys
import time
import ipaddress

HERE = os.path.dirname(os.path.abspath(__file__))
from paths import DATA  # noqa: E402
CONF_FILE = os.path.join(DATA, "snmp.json")

SYS_OIDS = {"descr": "1.3.6.1.2.1.1.1.0", "object_id": "1.3.6.1.2.1.1.2.0", "uptime": "1.3.6.1.2.1.1.3.0",
            "contact": "1.3.6.1.2.1.1.4.0", "name": "1.3.6.1.2.1.1.5.0", "location": "1.3.6.1.2.1.1.6.0"}
IF_COLS = {"descr": "1.3.6.1.2.1.2.2.1.2", "type": "1.3.6.1.2.1.2.2.1.3", "speed": "1.3.6.1.2.1.2.2.1.5",
           "admin": "1.3.6.1.2.1.2.2.1.7", "oper": "1.3.6.1.2.1.2.2.1.8",
           "in_discards": "1.3.6.1.2.1.2.2.1.13", "in_errors": "1.3.6.1.2.1.2.2.1.14",
           "out_discards": "1.3.6.1.2.1.2.2.1.19", "out_errors": "1.3.6.1.2.1.2.2.1.20",
           "name": "1.3.6.1.2.1.31.1.1.1.1", "hc_in": "1.3.6.1.2.1.31.1.1.1.6", "hc_out": "1.3.6.1.2.1.31.1.1.1.10",
           "high_speed": "1.3.6.1.2.1.31.1.1.1.15", "alias": "1.3.6.1.2.1.31.1.1.1.18"}
IF_COLS_32 = {"in_octets": "1.3.6.1.2.1.2.2.1.10", "out_octets": "1.3.6.1.2.1.2.2.1.16"}   # when there are no 64-bit counters
IF_STATUS = {1: "up", 2: "down", 3: "testing", 4: "unknown", 5: "dormant", 6: "notPresent", 7: "lowerLayerDown"}
ERRORS = {1: "tooBig", 2: "noSuchName", 3: "badValue", 4: "readOnly", 5: "genErr", 6: "noAccess", 16: "authorizationError"}
HINT = ("Check on the switch: the SNMP agent is enabled (config system snmp sysinfo), the community matches and lists "
        "this PC under its hosts with v2c queries enabled, and 'snmp' is in allowaccess on the interface NetDash "
        "reaches. A firewall between them must pass UDP 161.")


class SnmpError(Exception):
    pass


class SnmpTimeout(SnmpError):
    pass


class _NoValue:
    def __init__(self, name):
        self.name = name

    def __repr__(self):
        return self.name


NO_SUCH_OBJECT, NO_SUCH_INSTANCE, END_OF_MIB = _NoValue("noSuchObject"), _NoValue("noSuchInstance"), _NoValue("endOfMibView")


# ----------------------------------------------------------------------------- BER encoding (what SNMP is made of)

def _len(n):
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _tlv(tag, payload):
    return bytes([tag]) + _len(len(payload)) + payload


def _int(v):
    return _tlv(0x02, v.to_bytes(max(1, (v.bit_length() + 8) // 8), "big", signed=True))


def _oid(oid):
    parts = [int(x) for x in oid.strip(".").split(".")]
    out = bytearray()
    for p in [40 * parts[0] + parts[1]] + parts[2:]:
        chunk = [p & 0x7F]
        p >>= 7
        while p:
            chunk.append(0x80 | (p & 0x7F))
            p >>= 7
        out += bytes(reversed(chunk))
    return _tlv(0x06, bytes(out))


def _read(buf, i):
    """One TLV at buf[i]: (tag, payload, index after it)."""
    tag, n = buf[i], buf[i + 1]
    i += 2
    if n & 0x80:
        k = n & 0x7F
        n = int.from_bytes(buf[i:i + k], "big")
        i += k
    if i + n > len(buf):
        raise ValueError("truncated SNMP message")
    return tag, buf[i:i + n], i + n


def _oid_str(b):
    vals, v = [], 0
    for x in b:
        v = (v << 7) | (x & 0x7F)
        if not x & 0x80:
            vals.append(v)
            v = 0
    a = min(vals[0] // 40, 2)
    return ".".join(map(str, [a, vals[0] - 40 * a] + vals[1:]))


def _value(tag, b):
    if tag == 0x02:
        return int.from_bytes(b, "big", signed=True)
    if tag in (0x04, 0x44):                      # OCTET STRING, Opaque
        return bytes(b)
    if tag == 0x05:
        return None
    if tag == 0x06:
        return _oid_str(b)
    if tag == 0x40:                              # IpAddress
        return ".".join(str(x) for x in b)
    if tag in (0x41, 0x42, 0x43, 0x46):          # Counter32, Gauge32, TimeTicks, Counter64: unsigned
        return int.from_bytes(b, "big")
    return {0x80: NO_SUCH_OBJECT, 0x81: NO_SUCH_INSTANCE, 0x82: END_OF_MIB}.get(tag, bytes(b))


def encode(version, community, pdu_tag, request_id, oids, f1=0, f2=0):
    """A request message. f1/f2 are error-status/index (0) or, for GETBULK, non-repeaters/max-repetitions."""
    if pdu_tag not in (0xA0, 0xA1, 0xA5):
        raise ValueError("only GET, GETNEXT and GETBULK are allowed")
    vbs = b"".join(_tlv(0x30, _oid(o) + b"\x05\x00") for o in oids)
    pdu = _tlv(pdu_tag, _int(request_id) + _int(f1) + _int(f2) + _tlv(0x30, vbs))
    return _tlv(0x30, _int(version) + _tlv(0x04, community) + pdu)


def decode(data):
    """A response message: (pdu tag, request id, error status, error index, [(oid, value)])."""
    _t, msg, _ = _read(data, 0)
    _t, _ver, i = _read(msg, 0)
    _t, _comm, i = _read(msg, i)
    ptag, pdu, _ = _read(msg, i)
    _t, rid, j = _read(pdu, 0)
    _t, est, j = _read(pdu, j)
    _t, eidx, j = _read(pdu, j)
    _t, vbl, _ = _read(pdu, j)
    out, k = [], 0
    while k < len(vbl):
        _t, vb, k = _read(vbl, k)
        _t, ob, m = _read(vb, 0)
        vtag, vv, _ = _read(vb, m)
        out.append((_oid_str(ob), _value(vtag, vv)))
    i2 = lambda b: int.from_bytes(b, "big", signed=True)
    return ptag, i2(rid), i2(est), i2(eidx), out


def _oid_key(oid):
    return tuple(int(x) for x in oid.split("."))


# ----------------------------------------------------------------------------- session

class Session:
    def __init__(self, host, community, port=161, version="2c", timeout=2.0, retries=1, bulk=25):
        self.addr = (host, int(port))
        self.community = community.encode("utf-8") if isinstance(community, str) else community
        self.version = 1 if str(version) == "2c" else 0
        self.timeout, self.retries, self.bulk = float(timeout), int(retries), int(bulk)

    def _request(self, pdu_tag, oids, f1=0, f2=0):
        rid = random.randint(1, 2 ** 31 - 1)
        msg = encode(self.version, self.community, pdu_tag, rid, oids, f1, f2)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            for _attempt in range(self.retries + 1):
                s.sendto(msg, self.addr)
                deadline = time.monotonic() + self.timeout
                while (left := deadline - time.monotonic()) > 0:
                    s.settimeout(left)
                    try:
                        data, _src = s.recvfrom(65535)
                    except socket.timeout:
                        break
                    except ConnectionResetError:   # Windows: ICMP port unreachable came back
                        raise SnmpError(f"{self.addr[0]} refused UDP {self.addr[1]}: no SNMP agent listening there") from None
                    try:
                        _ptag, r, est, eidx, vbs = decode(data)
                    except (IndexError, ValueError):
                        continue
                    if r != rid:
                        continue
                    if est:
                        raise SnmpError(f"{self.addr[0]} answered with error {ERRORS.get(est, est)} (varbind {eidx})")
                    return vbs
        raise SnmpTimeout(f"no SNMP answer from {self.addr[0]} in {self.timeout:g} s x {self.retries + 1}")

    def get(self, oids):
        """{oid: value} for the oids the device has."""
        return {o: v for o, v in self._request(0xA0, list(oids)) if not isinstance(v, _NoValue)}

    def walk(self, base, max_rows=20000):
        """[(oid, value)] under base, in order. GETBULK on v2c, GETNEXT on v1."""
        out, cur, prefix = [], base, base + "."
        while len(out) < max_rows:
            vbs = self._request(0xA5, [cur], 0, self.bulk) if self.version == 1 else self._request(0xA1, [cur])
            if not vbs:
                break
            for oid, val in vbs:
                if val is END_OF_MIB or not oid.startswith(prefix) or _oid_key(oid) <= _oid_key(cur):
                    return out
                out.append((oid, val))
                cur = oid
        return out

    def table(self, cols):
        """{row index: {column name: value}} from one walk per column."""
        rows = {}
        for name, base in cols.items():
            for oid, val in self.walk(base):
                rows.setdefault(oid[len(base) + 1:], {})[name] = val
        return rows


# ----------------------------------------------------------------------------- settings

def load_conf():
    """Saved settings ({} when none). The community never leaves this process except in SNMP packets."""
    try:
        with open(CONF_FILE, encoding="utf-8") as fh:
            c = json.load(fh)
    except (OSError, ValueError):
        c = {}
    env = os.environ.get("NETDASH_SNMP_COMMUNITY")
    if env:
        c["community"] = env
    return c


def save_conf(conf):
    with open(CONF_FILE, "w", encoding="utf-8") as fh:
        json.dump(conf, fh)
    if os.name == "nt":   # owner-only access, like credentials.json
        import subprocess
        subprocess.run(["icacls", CONF_FILE, "/inheritance:r", "/grant:r", f"{os.environ.get('USERNAME')}:F"],
                       capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def community_for(ip, conf):
    return (conf.get("per_ip") or {}).get(ip) or conf.get("community")


def public(conf=None):
    """What the pages may see: whether SNMP is set up, never the community."""
    c = load_conf() if conf is None else conf
    return {"configured": bool(c.get("community")), "version": c.get("version", "2c"), "port": c.get("port", 161),
            "timeout": c.get("timeout", 2), "retries": c.get("retries", 1), "devices_with_own_community": len(c.get("per_ip") or {})}


def session(ip, conf=None):
    c = load_conf() if conf is None else conf
    comm = community_for(ip, c)
    if not comm:
        raise SnmpError("no SNMP community saved: run  python set_snmp.py  on the NetDash PC")
    return Session(ip, comm, c.get("port", 161), c.get("version", "2c"), c.get("timeout", 2), c.get("retries", 1))


# ----------------------------------------------------------------------------- probe

def _text(v):
    if isinstance(v, (bytes, bytearray)):
        return v.decode("utf-8", "replace").strip("\x00").strip()
    return "" if v is None else str(v)


def _uptime(ticks):
    if not isinstance(ticks, int):
        return ""
    s = ticks // 100
    return f"{s // 86400}d {s % 86400 // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def probe(ip, conf=None):
    """Everything a first test needs: system group and every interface with status, speed and counters."""
    t0 = time.monotonic()
    c = load_conf() if conf is None else conf
    try:
        s = session(ip, c)
        sysv = s.get(SYS_OIDS.values())
        rows = s.table(IF_COLS)
        if rows and not any("hc_in" in r for r in rows.values()):
            for idx, r in s.table(IF_COLS_32).items():
                rows.setdefault(idx, {}).update(r)
    except SnmpError as e:
        return {"ip": ip, "ok": False, "error": str(e), "hint": HINT if isinstance(e, SnmpTimeout) else "",
                "source_ip": source_ip(ip), "took_ms": round((time.monotonic() - t0) * 1000)}
    except OSError as e:
        return {"ip": ip, "ok": False, "error": f"network error: {e}", "hint": "", "source_ip": source_ip(ip),
                "took_ms": round((time.monotonic() - t0) * 1000)}
    name = {k: sysv.get(o) for k, o in SYS_OIDS.items()}
    ifs = []
    for idx, r in sorted(rows.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else 0):
        hs = r.get("high_speed")
        ifs.append({"index": int(idx) if idx.isdigit() else idx, "name": _text(r.get("name")) or _text(r.get("descr")),
                    "descr": _text(r.get("descr")), "alias": _text(r.get("alias")), "type": r.get("type"),
                    "admin": IF_STATUS.get(r.get("admin"), r.get("admin")), "oper": IF_STATUS.get(r.get("oper"), r.get("oper")),
                    "speed_mbps": hs if hs else (r.get("speed") or 0) // 1_000_000,
                    "in_octets": r.get("hc_in", r.get("in_octets")), "out_octets": r.get("hc_out", r.get("out_octets")),
                    "counters": "64-bit" if "hc_in" in r else "32-bit",
                    "in_errors": r.get("in_errors"), "out_errors": r.get("out_errors"),
                    "in_discards": r.get("in_discards"), "out_discards": r.get("out_discards")})
    return {"ip": ip, "ok": True, "version": c.get("version", "2c"), "took_ms": round((time.monotonic() - t0) * 1000),
            "system": {"name": _text(name["name"]), "descr": _text(name["descr"]), "uptime": _uptime(name["uptime"]),
                       "object_id": name["object_id"], "location": _text(name["location"]), "contact": _text(name["contact"])},
            "interfaces": ifs}


def source_ip(ip):
    """The address this PC uses to reach ip (what the switch sees as the SNMP manager). Sends nothing."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect((ip, 161))
            return s.getsockname()[0]
    except OSError:
        return None


# ----------------------------------------------------------------------------- readiness, from the config backup

def _block(cfg, name):
    m = re.search(r"^config " + re.escape(name) + r"\n(.*?)^end$", cfg or "", re.M | re.S)
    return m.group(1) if m else None


def _tree(text):
    """Nested config / edit / set lines -> {"set": {}, "edit": {name: node}, "config": {name: node}}."""
    root = {"set": {}, "edit": {}, "config": {}}
    stack = [root]
    for raw in (text or "").splitlines():
        line = raw.strip()
        if line.startswith("config "):
            node = {"set": {}, "edit": {}, "config": {}}
            stack[-1]["config"][line[7:]] = node
            stack.append(node)
        elif line.startswith("edit "):
            node = {"set": {}, "edit": {}, "config": {}}
            stack[-1]["edit"][line[5:].strip('"')] = node
            stack.append(node)
        elif line in ("next", "end"):
            if len(stack) > 1:
                stack.pop()
        elif line.startswith("set "):
            k, _, v = line[4:].partition(" ")
            stack[-1]["set"][k] = v.strip()
    return root


def readiness(cfg, mgmt_ip=None, pc_ip=None):
    """What a FortiSwitch / FortiGate config says about SNMP access. Community names are never returned.
    None when there is no config to read."""
    if not cfg:
        return None
    sysinfo = _tree(_block(cfg, "system snmp sysinfo"))["set"]
    comms = []
    for _k, e in _tree(_block(cfg, "system snmp community"))["edit"].items():
        s = e["set"]
        hosts = []
        for _h, he in (e["config"].get("hosts") or {"edit": {}})["edit"].items():
            parts = he["set"].get("ip", "").split()
            ht = he["set"].get("host-type", "any")
            if parts:
                net = parts[0] + ("/" + str(ipaddress.IPv4Network(f"0.0.0.0/{parts[1]}").prefixlen) if len(parts) > 1 else "")
                hosts.append({"net": net, "type": ht})
        allowed = None
        if pc_ip:
            try:
                allowed = (not hosts) or any(ipaddress.ip_address(pc_ip) in ipaddress.ip_network(h["net"], strict=False)
                                             and h["type"] in ("any", "query") for h in hosts)
            except ValueError:
                allowed = None
        comms.append({"status": s.get("status", "enable"), "v1": s.get("query-v1-status", "enable"),
                      "v2c": s.get("query-v2c-status", "enable"), "hosts": hosts, "this_pc_allowed": allowed})
    ifaces = []
    for name, e in _tree(_block(cfg, "system interface"))["edit"].items():
        acc = e["set"].get("allowaccess", "").split()
        ip = e["set"].get("ip", "").split()
        addr = ""
        if ip:
            try:
                addr = ip[0] + ("/" + str(ipaddress.IPv4Network(f"0.0.0.0/{ip[1]}").prefixlen) if len(ip) > 1 else "")
            except ValueError:
                addr = ip[0]
        if "snmp" in acc or (mgmt_ip and ip and ip[0] == mgmt_ip):
            ifaces.append({"name": name, "ip": addr, "snmp_allowed": "snmp" in acc, "is_mgmt_ip": bool(mgmt_ip and ip and ip[0] == mgmt_ip)})
    v3 = len(_tree(_block(cfg, "system snmp user"))["edit"])
    agent = sysinfo.get("status", "not set")
    usable = [c for c in comms if c["status"] == "enable" and c["v2c"] == "enable" and c["this_pc_allowed"] is not False]
    mgmt = [i for i in ifaces if i["is_mgmt_ip"]]
    problems = []
    if agent != "enable":
        problems.append("the SNMP agent is not enabled (config system snmp sysinfo: set status enable)")
    if not comms:
        problems.append("no SNMP community is configured" + (f" ({v3} SNMPv3 user(s) exist; NetDash uses v2c)" if v3 else ""))
    elif not usable:
        problems.append("no enabled v2c community lists this PC" + (f" ({pc_ip})" if pc_ip else "") + " as a query host")
    if mgmt and not mgmt[0]["snmp_allowed"]:
        problems.append(f"'snmp' is not in allowaccess on {mgmt[0]['name']} (the interface with the management IP)")
    elif not mgmt and not any(i["snmp_allowed"] for i in ifaces):
        problems.append("no interface has 'snmp' in allowaccess")
    return {"agent": agent, "communities": comms, "v3_users": v3, "interfaces": ifaces, "pc_ip": pc_ip,
            "problems": problems, "ready": not problems}


# ----------------------------------------------------------------------------- command line

def _human(n):
    if not isinstance(n, int):
        return "-"
    for unit in ("B", "KB", "MB", "GB", "TB", "PB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} EB"


def _audit():
    import sqlite3
    db = os.path.join(DATA, "netdash.db")
    con = sqlite3.connect("file:" + db.replace("\\", "/") + "?mode=ro", uri=True, timeout=15)
    rows = con.execute("SELECT b.ip, d.host, b.config FROM backups b LEFT JOIN devices d ON d.ip = b.ip").fetchall()
    tally, problems = {"configs": 0, "agent_on": 0, "has_v2c_community": 0, "pc_allowed": 0, "snmp_on_mgmt": 0, "ready": 0}, {}
    for ip, host, cfg in rows:
        r = readiness(cfg, ip, source_ip(ip))
        if r is None:
            continue
        tally["configs"] += 1
        tally["agent_on"] += r["agent"] == "enable"
        tally["has_v2c_community"] += any(c["status"] == "enable" and c["v2c"] == "enable" for c in r["communities"])
        tally["pc_allowed"] += any(c["this_pc_allowed"] for c in r["communities"])
        tally["snmp_on_mgmt"] += any(i["is_mgmt_ip"] and i["snmp_allowed"] for i in r["interfaces"])
        tally["ready"] += r["ready"]
        for p in r["problems"]:
            problems.setdefault(re.sub(r" \(\d+(\.\d+){3}\)", "", p), []).append(host or ip)   # group without the PC's IP
    print(json.dumps(tally, indent=2))
    for p, hosts in sorted(problems.items(), key=lambda kv: -len(kv[1])):
        print(f"\n{len(hosts)} x {p}\n   e.g. " + ", ".join(sorted(hosts)[:8]))


def _main(argv):
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[1] == "--audit":
        _audit()
        return 0
    r = probe(argv[1])
    if not r["ok"]:
        print(f"FAILED: {r['error']}\n{r.get('hint') or ''}\n(this PC is {r.get('source_ip')} to that device)")
        return 1
    s = r["system"]
    print(f"{s['name']}  up {s['uptime']}  ({r['took_ms']} ms, SNMP v{r['version']})\n{s['descr']}\n")
    print(f"{'idx':>5} {'name':<14} {'oper':<6} {'speed':>7} {'in':>10} {'out':>10} {'in err':>7} {'out err':>7}  alias")
    for i in r["interfaces"]:
        print(f"{i['index']:>5} {i['name'][:14]:<14} {str(i['oper'])[:6]:<6} {str(i['speed_mbps']) + 'M':>7} "
              f"{_human(i['in_octets']):>10} {_human(i['out_octets']):>10} {str(i['in_errors']):>7} {str(i['out_errors']):>7}  {i['alias']}")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(_main(sys.argv))
