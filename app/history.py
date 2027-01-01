"""Optics history per link: when each fibre went dark, when it came back, and Rx over time.

Built from optics_samples (one row per port per live poll) and optics_events (state changes),
which server.store_sfp records on every 15-minute poll.
"""
import datetime
import functools

RANK = {"dark": 4, "bad": 3, "warn": 2, "ok": 1, "na": 0, "nodata": -1}
FMT = "%Y-%m-%d %H:%M:%S"


@functools.lru_cache(maxsize=65536)
def _t(s):
    # fromisoformat reads "YYYY-MM-DD HH:MM:SS" about 20x faster than strptime, and every port of one
    # poll shares the same stamp: this was two thirds of the History page's build time
    return datetime.datetime.fromisoformat(s)


def seed_from_current(con, srv):
    """First start with history: take the current readings as the opening sample, stamped with
    each switch's last update time (that is when those readings were polled)."""
    if con.execute("SELECT 1 FROM optics_samples LIMIT 1").fetchone():
        return 0
    import json
    upd = {r["ip"]: r["updated_at"] for r in con.execute("SELECT ip, updated_at FROM devices")}
    n = 0
    for ip, data in con.execute("SELECT ip, data FROM records WHERE category='sfp'").fetchall():
        x = json.loads(data)
        at = upd.get(ip) or srv.now()
        st, rx = srv.optic_state(x), srv._worst_rx(x)
        con.execute("INSERT OR REPLACE INTO optics_samples(at, ip, port, state, rx, tx) VALUES(?,?,?,?,?,?)",
                    (at, ip, x.get("port") or "", st, rx, x.get("tx")))
        con.execute("INSERT INTO optics_events(at, ip, port, state_from, state_to, rx, description) VALUES(?,?,?,?,?,?,?)",
                    (at, ip, x.get("port") or "", None, st, rx, x.get("description", "")))
        n += 1
    srv.kv_set(con, "history_started", srv.now())
    con.commit()
    return n


def _segments(samples, t_from, t_to, gap):
    """samples: [(at, state, rx)] sorted. Each sample holds until the next one; longer than `gap` without
    a sample counts as no data."""
    segs = []
    for i, (at, st, _rx) in enumerate(samples):
        a = max(_t(at), t_from)
        nxt = _t(samples[i + 1][0]) if i + 1 < len(samples) else None
        end = min(nxt or t_to, _t(at) + gap, t_to)
        if end > a:
            segs.append([a, end, st])
        if nxt and nxt - _t(at) > gap and nxt > t_from:
            segs.append([max(_t(at) + gap, t_from), min(nxt, t_to), "nodata"])
    return segs


def _combine(sa, sb):
    """Worst of the two ends at every moment (a member is as bad as its worse end)."""
    if not sb:
        return sa
    if not sa:
        return sb
    cuts = sorted({p for s in sa + sb for p in (s[0], s[1])})
    out = []
    for a, b in zip(cuts, cuts[1:]):
        st = []
        for segs in (sa, sb):
            st += [s[2] for s in segs if s[0] <= a and s[1] >= b]
        if st:
            w = max(st, key=lambda x: RANK[x])
            if out and out[-1][2] == w and out[-1][1] == a:
                out[-1][1] = b
            else:
                out.append([a, b, w])
    return out


def _cuts(samples_a, samples_b, t_from):
    """Dark periods of a member: started at the first dark sample (light last seen at the sample before),
    ended at the first sample with light again (or still dark)."""
    by_at = {}
    for at, st, rx in samples_a:
        by_at.setdefault(at, {})["a"] = (st, rx)
    for at, st, rx in samples_b:
        by_at.setdefault(at, {})["b"] = (st, rx)
    cuts, cur, last_ok = [], None, None
    for at in sorted(by_at):
        dark = any(v[0] == "dark" for v in by_at[at].values())
        if dark and cur is None:
            cur = {"start": at, "last_light": last_ok, "end": None, "ends": sorted(k for k, v in by_at[at].items() if v[0] == "dark")}
        elif not dark and cur is not None:
            cur["end"] = at
            cuts.append(cur)
            cur = None
        if not dark:
            last_ok = at
    if cur:
        cuts.append(cur)
    return [c for c in cuts if (c["end"] or "9999") >= t_from.strftime(FMT)]


def build(con, srv, hours=24):
    t_to = datetime.datetime.now()
    t_from = t_to - datetime.timedelta(hours=hours)
    gap = datetime.timedelta(minutes=max(35, int(getattr(srv, "live_poll").INTERVAL_MIN) * 2 + 5)) if hasattr(srv, "live_poll") else datetime.timedelta(minutes=35)
    # fallback: the first event is the baseline written with the first sample (index ix_oe, no table scan)
    first = srv.kv_get(con, "history_started") or con.execute("SELECT MIN(at) FROM optics_events").fetchone()[0]
    d = srv.diagram(con)
    devhost = {r[0]: r[1] for r in con.execute("SELECT ip, host FROM devices")}

    class _Names(dict):
        # a link can end on a node that is not a switch card (e.g. firewall 192.0.2.201):
        # name it from the device table, else by its id, instead of failing the whole history / export
        def __missing__(self, k):
            return devhost.get(k) or str(k)

    H = _Names({n["id"]: n["host"] for n in d["nodes"]})
    since = (t_from - gap).strftime(FMT)

    def samples(ip, port):
        if not port or ip.startswith("doc:"):
            return []
        rows = con.execute("SELECT at, state, rx FROM optics_samples WHERE ip=? AND port=? AND at>=? ORDER BY at", (ip, port, since)).fetchall()
        before = con.execute("SELECT at, state, rx FROM optics_samples WHERE ip=? AND port=? AND at<? ORDER BY at DESC LIMIT 1", (ip, port, since)).fetchone()
        return ([tuple(before)] if before else []) + [tuple(r) for r in rows]

    iso = lambda t: t.strftime(FMT)
    links = []
    for l in d["links"]:
        if l["kind"] == "doc":
            continue
        members, all_cuts, down = [], [], 0.0
        for m in l["members"]:
            sa, sb = samples(l["a"], m["a_port"]), samples(l["b"], m["b_port"])
            ga, gb = _segments(sa, t_from, t_to, gap), _segments(sb, t_from, t_to, gap)
            comb = _combine(ga, gb)
            cuts = _cuts(sa, sb, t_from)
            for c in cuts:
                s0, e0 = max(_t(c["start"]), t_from), (_t(c["end"]) if c["end"] else t_to)
                down += max(0, (e0 - s0).total_seconds() / 60)
                all_cuts.append({**c, "a_port": m["a_port"], "b_port": m["b_port"],
                                 "ends": [H[l[e]] for e in c["ends"]]})
            members.append({"a_port": m["a_port"], "b_port": m["b_port"], "missing": bool(m.get("missing")),
                            "segs": [[iso(a), iso(b), st] for a, b, st in comb],
                            "now": comb[-1][2] if comb else "nodata",
                            "rx": {"a": [[r[0], r[2]] for r in sa], "b": [[r[0], r[2]] for r in sb]}})
        states = [m["now"] for m in members]
        links.append({"id": l["id"], "a": H[l["a"]], "b": H[l["b"]], "trunk": l["trunk_a"] or l["trunk_b"],
                      "members": members, "cuts": sorted(all_cuts, key=lambda c: c["start"], reverse=True),
                      "down_min": round(down), "dark_now": states.count("dark"), "worst": max(states, key=lambda x: RANK[x]) if states else "nodata"})
    links.sort(key=lambda x: (-(x["dark_now"] > 0), -len(x["cuts"]), -RANK[x["worst"]], x["a"]))
    # other ports (not on an inventoried link) that went dark in the window
    on_links = {(l["a"], m["a_port"]) for l in d["links"] for m in l["members"]} | {(l["b"], m["b_port"]) for l in d["links"] for m in l["members"]}
    other = [dict(r) | {"host": H.get(r["ip"], r["ip"])} for r in con.execute(
        "SELECT at, ip, port, state_from, state_to, rx, description FROM optics_events WHERE at>=? AND state_from IS NOT NULL ORDER BY at DESC",
        (iso(t_from),)) if (r["ip"], r["port"]) not in on_links]
    return {"from": iso(t_from), "to": iso(t_to), "hours": hours, "recording_since": first, "gap_min": int(gap.total_seconds() // 60),
            "links": links, "other_events": other[:300]}
