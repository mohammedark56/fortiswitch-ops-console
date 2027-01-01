"""NetDash with a made-up network: no switch, no login and no network access needed.

    python demo/run_demo.py                 then open http://127.0.0.1:8099

Eighteen invented switches and one firewall answer the same commands a real FortiSwitch gets, in memory, so the real
poller, parsers and pages run unchanged. Nothing is sent to the network. Names are invented and every address is from
the ranges reserved for documentation (RFC 5737).

Try the poll accounts: two plant switches refuse the main account. On the Polling page add
    username  plant-admin     password  plant-demo     network  192.0.2.35, 192.0.2.36     test on  PLT-ACC-SW-03
and press Recheck failed.
"""
import os
import random
import shutil
import sys
import tempfile
from datetime import datetime, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = os.path.join(tempfile.gettempdir(), "netdash-demo")     # never the real data folder
shutil.rmtree(HOME, ignore_errors=True)
os.environ["NETDASH_HOME"] = HOME
os.environ["NETDASH_SSH_USER"], os.environ["NETDASH_SSH_PASS"] = "netdash-ro", "readonly-demo"
for _k in ("NETDASH_FW_USER", "NETDASH_FW_PASS"):
    os.environ.pop(_k, None)
sys.path.insert(0, os.path.join(ROOT, "app"))

import server as srv  # noqa: E402
import fw_poll  # noqa: E402
import live_poll  # noqa: E402

MAIN, PLANT = ("netdash-ro", "readonly-demo"), ("plant-admin", "plant-demo")
VLANS = {10: "Users", 20: "Voice", 30: "Cameras", 40: "Servers", 50: "Wireless", 99: "Management"}
NET = {"HQ-CORE-SW-01": (1, "1048E"), "HQ-CORE-SW-02": (2, "1048E"),
       "HQ-DIS-SW-01": (11, "548D"), "HQ-ACC-SW-01": (12, "148F"), "HQ-ACC-SW-02": (13, "148F"), "HQ-ACC-SW-03": (14, "148F"),
       "WH-DIS-SW-01": (21, "548D"), "WH-DIS-SW-02": (22, "548D"), "WH-ACC-SW-01": (23, "148F"), "WH-ACC-SW-02": (24, "148F"),
       "WH-ACC-SW-03": (25, "148F"), "WH-ACC-SW-04": (26, "148F"),
       "PLT-DIS-SW-01": (31, "548D"), "PLT-DIS-SW-02": (32, "548D"), "PLT-ACC-SW-01": (33, "148F"), "PLT-ACC-SW-02": (34, "148F"),
       "PLT-ACC-SW-03": (35, "148F"), "PLT-ACC-SW-04": (36, "148F")}
FW = "HQ-FGT-01"
IP = {h: f"192.0.2.{n}" for h, (n, _) in NET.items()}
IP[FW] = "192.0.2.254"
HOST = {ip: h for h, ip in IP.items()}
NPORTS = {"1048E": 48, "548D": 48, "148F": 52}
LINKS = []       # (switch a, its ports, switch b, its ports, blocked by spanning tree at b)
_next = {}


def link(a, b, n=1, blocked=False):
    def take(h):
        up = NET[h][1] == "148F"
        i = _next.get(h, 49 if up else 1)
        _next[h] = i + n
        return [f"port{i + k}" for k in range(n)]
    LINKS.append((a, take(a), b, take(b), blocked))


link("HQ-CORE-SW-01", "HQ-CORE-SW-02", 2)
for d in ("HQ-DIS-SW-01", "WH-DIS-SW-01", "PLT-DIS-SW-01"):
    link("HQ-CORE-SW-01", d, 2)
for d in ("HQ-DIS-SW-01", "WH-DIS-SW-02", "PLT-DIS-SW-02"):
    link("HQ-CORE-SW-02", d, 2)
link("WH-DIS-SW-01", "WH-DIS-SW-02")
link("PLT-DIS-SW-01", "PLT-DIS-SW-02")
for n in (1, 2, 3):
    link("HQ-DIS-SW-01", f"HQ-ACC-SW-0{n}", 2)
for s in ("WH", "PLT"):
    for n in (1, 2, 3, 4):
        link(f"{s}-DIS-SW-01", f"{s}-ACC-SW-0{n}")
        link(f"{s}-DIS-SW-02", f"{s}-ACC-SW-0{n}", blocked=True)

TICK = [0]       # which poll this is; the faults below come and go with it
DARK = ("WH-DIS-SW-02", "port2")            # one of the two fibres to the core: cut twice, and dark now
WEAK = ("PLT-DIS-SW-01", "port4")           # slowly losing light


def fault(h, p):
    for a, ap, b, bp, _ in LINKS:
        for x, y in zip(ap, bp):
            if (h, p) in ((a, x), (b, y)):
                if DARK in ((a, x), (b, y)) and (TICK[0] in (4, 5) or TICK[0] >= 10):
                    return "dark"
                if WEAK in ((a, x), (b, y)):
                    return "weak"
    return ""


def legs(h):
    """(own ports, peer, peer's ports, blocked here)"""
    return [(ap, b, bp, False) for a, ap, b, bp, _ in LINKS if a == h] + [(bp, a, ap, k) for a, ap, b, bp, k in LINKS if b == h]


def trunk(peer):
    return f"PO-{peer}"


def allowed(h, peer):
    vl = "10,20,30,50,99" if "ACC" in h + peer else "10,20,30,40,50,99"
    return "10,20,50,99" if (h, peer) == ("WH-ACC-SW-03", "WH-DIS-SW-01") else vl      # a VLAN forgotten on one end


def clients(h):
    """Devices on an access switch: (port, mac, vlan, address)"""
    if "ACC" not in h:
        return []
    r, n = random.Random(h), NET[h][0]
    return [(f"port{p}", "02:00:5e:%02x:%02x:%02x" % (n, p, r.randrange(256)), r.choice((10, 20, 30, 50)),
             f"203.0.113.{(n * 11 + p * 3) % 250 + 2}") for p in sorted(r.sample(range(1, 45), 9))]


def config(h):
    out = [f"#config-version=S{NET[h][1]}-7.4.3-FW-build0830-240415:opmode=0:vdom=0", "config system global", f'    set hostname "{h}"', "end",
           "config system admin", '    edit "admin"', '        set accprofile "super_admin"', "    next",
           '    edit "netdash-ro"', '        set accprofile "read_only"', "    next", "end", "config switch vlan"]
    for v, name in VLANS.items():
        out += [f"    edit {v}", f'        set description "{name}"', "    next"]
    out += ["end", "config switch trunk"]
    for ps, peer, _, _ in legs(h):
        out += [f'    edit "{trunk(peer)}"', "        set mode lacp-active", "        set members " + " ".join(f'"{p}"' for p in ps), "    next"]
    out += ["end", show_switch_interface(h)]
    if TICK[0] >= 8 and h == "HQ-ACC-SW-02":
        out += ["config system ntp", "    set ntpsync enable", "end"]
    return "\n".join(out)


def show_switch_interface(h):
    out = ["config switch interface"]
    for ps, peer, _, _ in legs(h):
        out += [f'    edit "{trunk(peer)}"', "        set native-vlan 99", f"        set allowed-vlans {allowed(h, peer)}", "    next"]
    for p, _, v, _ in clients(h):
        out += [f'    edit "{p}"', f"        set native-vlan {v}", "        set edge-port enabled", "    next"]
    return "\n".join(out + ['    edit "internal"', "        set native-vlan 99", "    next", "end"])


def answer(h, cmd):
    L, model = legs(h), NET[h][1]
    linkports = {p: peer for ps, peer, _, _ in L for p in ps}
    if cmd == "get system status":
        return f"Version: FortiSwitch-{model} v7.4.3,build0830,240415 (GA)\nHostname: {h}\nOperation Mode: Standalone"
    if cmd == "show system interface":
        out = ["config system interface", '    edit "mgmt99"', f"        set ip {IP[h]} 255.255.255.0", "        set vlanid 99", "    next"]
        if "DIS" in h and not h.startswith("HQ"):
            out += ['    edit "cameras"', f"        set ip 198.51.100.{NET[h][0]} 255.255.255.0", "        set vlanid 30", "    next"]
        return "\n".join(out + ["end"])
    if cmd == "show switch vlan":
        return "config switch vlan\n" + "\n".join(f'    edit {v}\n        set description "{n}"\n    next' for v, n in VLANS.items()) + "\nend"
    if cmd == "show switch interface":
        return show_switch_interface(h)
    if cmd == "diagnose switch trunk list":
        out = []
        for ps, peer, _, _ in L:
            up, down = [p for p in ps if fault(h, p) != "dark"], [p for p in ps if fault(h, p) == "dark"]
            out += [f"Trunk Name: {trunk(peer)}  ", "  Mode: lacp-active", "  Active Port        Up Time", "  ________________________________"]
            out += [f"  {p}             0 days,5 hours,12 mins" for p in up]
            if down:
                out += ["  Non-Active Port    Status", "  ________________________________"] + [f"  {p}             down" for p in down]
            out += ["  LACP flags: (A|P)(S|F)(A|I)(I|O)(E|D)(E|D)", ""]
        return "\n".join(out)
    if cmd == "diagnose stp instance list":
        return "\n".join(["  Port               Speed   Cost       Priority   Role         State"] + [
            f"  {trunk(peer)[:15] + '>' if len(trunk(peer)) > 15 else trunk(peer)}   10G     2000       128        "
            + ("ALTERNATIVE  DISCARDING" if blk else "DESIGNATED   FORWARDING") for _, peer, _, blk in L])
    if cmd == "get router info ospf neighbor":
        if "ACC" in h:
            return ""
        return "Neighbor ID     Pri   State           Up Time    Dead Time   Address         Interface\n" + "\n".join(
            f"{IP[p]}       1   Full/DR         3d04h12m   00:00:36    198.51.100.{100 + NET[p][0]}   to-{p}" for _, p, _, _ in L if "ACC" not in p)
    if cmd == "get router info vrrp":
        if not h.startswith(("WH-DIS", "PLT-DIS")):
            return ""
        vr, main = (30 if h[0] == "W" else 31), h.endswith("01")
        return (f"Interface: cameras, primary IP address: {198}.51.100.{NET[h][0]}\n  VRID: {vr}\n    vrip: 198.51.100.{vr + 200}, "
                f"priority: {150 if main else 100}, state: {'MASTER' if main else 'BACKUP'}\n    vrmac: 00:00:5e:00:01:{vr:02x}")
    if cmd == "get switch lldp neighbors-detail":
        rows = [(p, peer, q) for ps, peer, qs, _ in L for p, q in zip(ps, qs) if fault(h, p) != "dark"]
        return "\n".join(f"{'_' * 60}\nNeighbor learned on port {p} by LLDP protocol\nSystem Name: {peer}\nPort ID: {q} (ifname)" for p, peer, q in rows)
    if cmd == "get switch modules status":
        out = []
        for p in linkports:
            r, f = random.Random(f"{h}{p}"), fault(h, p)
            rx = -5.8 - r.random() * 4 - random.random() * .15 - (min(11.0, TICK[0] * .95) if f == "weak" and h == WEAK[0] else 0)
            out.append(f"Port({p})\n  temperature   {33 + r.random() * 6:.1f} C\n  voltage   3.31 volts\n  laser_bias   {6 + r.random():.2f} mAmps\n"
                       f"  tx_power   {-2.3 - r.random():.2f} dBm\n  rx_power   {'-inf' if f == 'dark' else f'{rx:.2f}'} dBm\n  alarm_flags   0x0000\n  warning_flags   0x0000")
        return "\n".join(out)
    if cmd == "get switch modules summary":
        return "\n".join(f"{p}  INSERT  SFP/SFP+  DMI  10G-Base-LR  {'LOS' if fault(h, p) == 'dark' else 'OK'}  DEMO  DEMO-10G-LR  DEMO{i:04d}" for i, p in enumerate(linkports))
    if cmd == "show switch physical-port":
        return "config switch physical-port\n" + "\n".join(f'    edit "{p}"\n        set description "to {peer}"\n    next' for p, peer in linkports.items()) + "\nend"
    if cmd == "diagnose switch physical-ports summary":
        used = set(linkports) | {c[0] for c in clients(h)}
        up = lambda p: p in used and fault(h, p) != "dark" and not (h == "WH-ACC-SW-02" and p == clients(h)[2][0] and TICK[0] in (6, 7))
        return "\n".join(f"  {p}  {'up  ' if up(p) else 'down'}  8100  1  full  {'10G' if p in linkports else '1G'}  QS, ,  none" for p in (f"port{i}" for i in range(1, NPORTS[model] + 1)))
    if cmd == "diagnose switch mac-address list":
        rows = [f"MAC: {m}  VLAN: {v} Port: {p}(port-id {p[4:]})" for p, m, v, _ in clients(h)]
        for ps, peer, _, _ in L:       # an uplink learns everything behind it
            if peer < h or "ACC" in h:
                rows += [f"MAC: 02:00:5e:ff:{NET[h][0]:02x}:{i:02x}  VLAN: 10 Trunk: {trunk(peer)}(trunk-id 1)" for i in range(60)]
        return "\n".join(rows)
    if cmd == "show":
        return config(h)
    return ""


def fw_answer(cmd):
    if cmd == "get system status":
        return f"Version: FortiGate-200F v7.4.4,build2662,240514 (GA)\nHostname: {FW}"
    ifs = [("wan1", "203.0.113.1", "up"), ("port1", "192.0.2.254", "up"), ("port2", "0.0.0.0", "down")]
    if cmd == "get system interface":
        return "\n".join(f"== [ {n} ]\nname: {n}   mode: static    ip: {a} 255.255.255.0   status: up    type: physical" for n, a, _ in ifs)
    if cmd == "get system interface physical":
        return "== [onboard]\n" + "\n".join(f"\t==[{n}]\n\t\tmode: static\n\t\tip: {a} 255.255.255.0\n\t\tstatus: {s}\n\t\tspeed: {'10000Mbps' if s == 'up' else 'n/a'}" for n, a, s in ifs)
    if cmd == "get router info routing-table all":
        return "S*      0.0.0.0/0 [10/0] via 203.0.113.254, wan1\nC       192.0.2.0/24 is directly connected, port1\nO       198.51.100.0/24 [110/2] via 192.0.2.1, port1, 02:10:00"
    if cmd == "get system arp":
        return "Address           Age(min)   Hardware Addr      Interface\n" + "\n".join(f"{a}   1   {m}   port1" for h in NET for _, m, _, a in clients(h))
    if cmd == "get vpn ipsec tunnel summary":
        return "'Site-B' 198.51.100.200:0  selectors(total,up): 1/1  rx(pkt,err): 9120/0  tx(pkt,err): 8012/0"
    if cmd == "diagnose sys sdwan health-check":
        return "Health Check(Internet):\nSeq(1 wan1): state(alive), packet-loss(0.000%) latency(6.120), jitter(0.210)"
    if cmd == "show":
        return f'#config-version=FG200F-7.4.4\nconfig system global\n    set hostname "{FW}"\nend'
    return ""


class Shell:
    """Just enough of a paramiko channel: what is typed is answered at once, followed by the prompt."""
    closed = False

    def __init__(self, ip):
        self.h, self.buf = HOST[ip], b""

    def recv_ready(self):
        return bool(self.buf)

    def recv(self, n):
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def send(self, text):
        cmd = text.strip()
        if cmd and cmd != "exit":
            body = fw_answer(cmd) if self.h == FW else answer(self.h, cmd)
            self.buf += f"{cmd}\r\n{body}\r\n{self.h} # ".encode()


class Ssh:
    def close(self):
        pass


def connect(ip, cred, timeout=20):
    import paramiko
    if ip not in HOST:
        raise OSError("timed out (the demo only knows its own switches)")
    want = PLANT if HOST[ip] in ("PLT-ACC-SW-03", "PLT-ACC-SW-04") else MAIN
    if (cred["user"], cred["pass"]) != want:
        raise paramiko.AuthenticationException("Authentication failed.")
    return Ssh(), Shell(ip)


def no_network(*a, **k):
    raise ValueError("Not available in the demo: it has no real devices")


def ping_all(ips):
    at = srv.now()
    srv._ping.update({ip: {"up": ip in HOST, "rtt": "1ms" if ip in HOST else None, "at": at} for ip in ips})
    srv.bump()
    return {ip: srv._ping[ip] for ip in ips}


def main():
    import console
    import snmp
    import subnet_scan
    live_poll.connect = connect
    srv.ping_all, console.open_session, subnet_scan.start, snmp.probe = ping_all, no_network, no_network, no_network
    srv.init_db()
    ts = srv.now()
    site = {"HQ": "Headquarters", "WH": "Warehouse", "PLT": "Plant"}
    with srv.db() as con:
        for h, ip in IP.items():
            model = "FortiGate-200F" if h == FW else f"FortiSwitch-{NET[h][1]}"
            con.execute("INSERT INTO devices VALUES(?,?,?,?,?,?,?,?,?,?)", (ip, h, model, site[h.split("-")[0]], srv.guess_role(h, model), "Fortinet", "", "demo", ts, ts))
    print("Preparing a day of demo history (under a minute)...", flush=True)
    real_now, real_after, start = srv.now, srv.after_poll, datetime.now()
    srv.after_poll = lambda kind: None
    live_poll.INTERVAL_MIN = 30       # the history below has one poll an hour
    sleep, live_poll.time.sleep = live_poll.time.sleep, lambda s: None
    sw, fw, steps = live_poll.Poller(srv), fw_poll.FwPoller(srv), 24
    for i in range(steps):
        at = (start - timedelta(hours=steps - 1 - i, minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
        srv.now, TICK[0] = (lambda at=at: at), i // 2
        sw.force_config = fw.force_config = True
        sw.cycle()
        if i % 12 == 0 or i == steps - 1:
            fw.cycle()
    srv.now, srv.after_poll, TICK[0] = real_now, real_after, steps // 2
    live_poll.time.sleep = sleep
    with srv.db() as con:
        srv.note_findings(con)
    ping_all(list(HOST))
    # the running server starts with the last of those polls on its Polling page
    make, make_fw = live_poll.Poller.__init__, fw_poll.FwPoller.__init__

    def started(self, server):
        make(self, server)
        if type(self) is live_poll.Poller:
            self.state.update(sw.state)

    def started_fw(self, server):
        make_fw(self, server)
        self.state.update(fw.state)
    live_poll.Poller.__init__, fw_poll.FwPoller.__init__ = started, started_fw
    port = sys.argv[1] if len(sys.argv) > 1 else "8099"
    sys.argv = ["server.py", "--port", port, "--manual-poll"]      # polls when you press the button, not on a timer
    print(f"Open http://127.0.0.1:{port}  (Ctrl+C stops it; its data folder is {HOME})", flush=True)
    srv.main()


if __name__ == "__main__":
    main()
