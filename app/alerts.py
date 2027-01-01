"""Alerts: tell someone when the network changes, without the page being open.

After every poll the new rows of the events table (events.py, plus "Config Changed" from confhist) are
checked against the chosen event names and sent as ONE message per poll to every configured channel:
Telegram (bot token + chat id), a webhook (Microsoft Teams workflow, Slack, or any URL that takes JSON)
and e-mail (SMTP).

Kept quiet on purpose:
  - many events of one kind on one device in the same poll become one line ("66 x VRRP State Changed on ...")
  - the same object is not reported again within the cooldown (a flapping port), only counted
  - nothing recorded before alerts were switched on is ever sent

Channel secrets live in alerts.json beside this file (readable by your Windows account only) and are never
sent back to the browser. Nothing leaves this PC until a channel is filled in on the Alerts page.
"""
import json
import os
import smtplib
import ssl
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from email.message import EmailMessage

HERE = os.path.dirname(os.path.abspath(__file__))
from paths import DATA  # noqa: E402
CONF_FILE = os.path.join(DATA, "alerts.json")

# every event name the poll can record; the ticked ones are sent
ALL_NAMES = ["Node Unreachable", "Node Reachable", "IPsec Tunnel Down", "IPsec Tunnel Up", "SD-WAN Member Dead",
             "SD-WAN Member Alive", "OSPF Neighbor Down", "OSPF Neighbor Up", "OSPF State Changed",
             "Port-channel Member Down", "Port-channel Member Up", "Optic Rx Low / LOS", "Optic Recovered",
             "Optic Rx High", "Config Changed", "Interface Down", "Interface Up", "Interface Speed Changed",
             "STP State Changed", "VRRP State Changed", "LLDP Neighbor Lost", "LLDP Neighbor New",
             "LLDP Neighbor Changed", "Trunk Removed", "Trunk Added", "Transceiver Removed", "Transceiver Inserted",
             "IPsec Tunnel Added", "IPsec Tunnel Removed"]
# on by default: things that take a site or a link down, and their recovery. Access ports going up and
# down (a PC switched off) and spanning-tree / VRRP role changes are left for the Events page.
DEFAULT_NAMES = ALL_NAMES[:15]
DEFAULTS = {"enabled": True, "names": DEFAULT_NAMES, "cooldown_min": 60}
SEV_WORD = {"down": "DOWN", "warning": "WARN", "up": "UP  ", "info": "INFO"}
SEV_RANK = {"down": 0, "warning": 1, "up": 2, "info": 3}


def init(con):
    con.executescript("""
        CREATE TABLE IF NOT EXISTS alert_log(id INTEGER PRIMARY KEY, at TEXT, channel TEXT, ok INTEGER, error TEXT, text TEXT);
        CREATE TABLE IF NOT EXISTS alert_state(key TEXT PRIMARY KEY, at TEXT);
    """)


# ------------------------------------------------------------------ configuration

def load_conf():
    try:
        with open(CONF_FILE, encoding="utf-8") as fh:
            c = json.load(fh)
        return c if isinstance(c, dict) else {}
    except (OSError, ValueError):
        return {}


def save_conf(c):
    with open(CONF_FILE, "w", encoding="utf-8") as fh:
        json.dump(c, fh)
    if os.name == "nt":  # owner-only access to the file, like credentials.json
        import subprocess
        subprocess.run(["icacls", CONF_FILE, "/inheritance:r", "/grant:r", f"{os.environ.get('USERNAME')}:F"],
                       capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def rules(srv, con):
    r = {**DEFAULTS, **(srv.kv_get(con, "alert_rules") or {})}
    r["names"] = [n for n in r["names"] if n in ALL_NAMES]
    r["cooldown_min"] = max(0, min(24 * 60, int(r.get("cooldown_min") or 0)))
    return r


def set_rules(srv, con, d):
    r = rules(srv, con)
    if "enabled" in d:
        r["enabled"] = bool(d["enabled"])
    if isinstance(d.get("names"), list):
        r["names"] = [n for n in d["names"] if n in ALL_NAMES]
    if "cooldown_min" in d:
        r["cooldown_min"] = max(0, min(24 * 60, int(d["cooldown_min"])))
    srv.kv_set(con, "alert_rules", r)
    return r


def _mask(s, keep=4):
    s = str(s or "")
    return ("…" + s[-keep:]) if len(s) > keep else ("set" if s else "")


def channels_public(c=None):
    """What the page may show: whether a channel is set and its non-secret fields. Tokens, passwords and the
    secret part of a webhook URL never leave the server."""
    c = load_conf() if c is None else c
    t, w, e = c.get("telegram") or {}, c.get("webhook") or {}, c.get("email") or {}
    host = ""
    if w.get("url"):
        host = w["url"].split("/")[2] if w["url"].count("/") >= 2 else ""
    return {"telegram": {"set": bool(t.get("token") and t.get("chat_id")), "chat_id": t.get("chat_id", ""), "token": _mask(t.get("token"))},
            "webhook": {"set": bool(w.get("url")), "kind": w.get("kind", "teams"), "host": host},
            "email": {"set": bool(e.get("host") and e.get("to")), "host": e.get("host", ""), "port": e.get("port", 587),
                      "security": e.get("security", "starttls"), "user": e.get("user", ""), "from": e.get("from", ""),
                      "to": e.get("to", ""), "password": "set" if e.get("password") else ""}}


def set_channel(name, d):
    """Save or remove one channel. A secret field left empty keeps the stored secret (the page never has it)."""
    c = load_conf()
    if d.get("remove"):
        c.pop(name, None)
        save_conf(c)
        return
    old = c.get(name) or {}
    s = lambda k: str(d.get(k) or "").strip()
    if name == "telegram":
        new = {"token": s("token") or old.get("token", ""), "chat_id": s("chat_id")}
        if not new["token"] or not new["chat_id"]:
            raise ValueError("Telegram needs the bot token and the chat id")
    elif name == "webhook":
        new = {"url": s("url") or old.get("url", ""), "kind": s("kind") if s("kind") in ("teams", "slack", "generic") else "teams"}
        if not new["url"].lower().startswith(("https://", "http://")):
            raise ValueError("The webhook URL must start with https://")
    elif name == "email":
        new = {"host": s("host"), "port": int(d.get("port") or 587), "security": s("security") if s("security") in ("starttls", "ssl", "none") else "starttls",
               "user": s("user"), "password": str(d.get("password") or "") or old.get("password", ""), "from": s("from") or s("user"), "to": s("to")}
        if not new["host"] or not new["to"] or not new["from"]:
            raise ValueError("E-mail needs the SMTP server, a From address and at least one To address")
    else:
        raise ValueError("unknown channel")
    c[name] = new
    save_conf(c)


# ------------------------------------------------------------------ message

def compose(events, repeats=0, when=None):
    """One plain-text message for one poll. events: rows of the events table (dicts)."""
    n = {"down": 0, "warning": 0, "up": 0, "info": 0}
    for e in events:
        n[e["sev"]] = n.get(e["sev"], 0) + 1
    head = " · ".join(f"{v} {k}" for k, v in (("down", n["down"]), ("warning", n["warning"]), ("recovered", n["up"]), ("info", n["info"])) if v)
    groups = {}
    for e in events:
        groups.setdefault((e["sev"], e["name"], e["host"]), []).append(e)
    lines = []
    for (sev, name, host), lst in sorted(groups.items(), key=lambda kv: (SEV_RANK.get(kv[0][0], 9), kv[0][2], kv[0][1])):
        if len(lst) > 4:     # a burst: one line, not sixty
            lines.append(f"{SEV_WORD.get(sev, sev)}  {len(lst)} x {name} on {host}")
        else:
            lines += [f"{SEV_WORD.get(sev, sev)}  {e['msg']}" for e in lst]
    more = len(lines) - 30
    if more > 0:
        lines = lines[:30] + [f"… and {more} more lines (see the Events page)"]
    if repeats:
        lines.append(f"{repeats} repeated change{'s' if repeats > 1 else ''} not listed (same object within the cooldown: flapping)")
    title = f"NetDash · {head or 'changes'} · {(when or datetime.now().strftime('%Y-%m-%d %H:%M'))[:16]}"
    return title, "\n".join(lines)[:3400]


def _post(url, payload, timeout=15):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "NetDash-alerts"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return (True, "") if r.status < 300 else (False, f"HTTP {r.status}")
    except urllib.error.HTTPError as e:
        return False, f"HTTP {e.code}: {e.read()[:160].decode('utf-8', 'replace')}"
    except Exception as e:  # noqa: BLE001 - DNS, timeout, TLS: reported in the alert log
        return False, str(getattr(e, "reason", e))[:200]


def send_all(title, body, conf=None):
    """-> [(channel, ok, error)] for every configured channel."""
    c = load_conf() if conf is None else conf
    out = []
    t, w, e = c.get("telegram") or {}, c.get("webhook") or {}, c.get("email") or {}
    if t.get("token") and t.get("chat_id"):
        base = t.get("api") or "https://api.telegram.org"
        out.append(("telegram",) + _post(f"{base}/bot{t['token']}/sendMessage",
                                         {"chat_id": t["chat_id"], "text": f"{title}\n\n{body}", "disable_web_page_preview": True}))
    if w.get("url"):
        if w.get("kind", "teams") == "teams":   # Teams workflow webhook: an adaptive card
            card = {"$schema": "http://adaptivecards.io/schemas/adaptive-card.json", "type": "AdaptiveCard", "version": "1.4",
                    "body": [{"type": "TextBlock", "text": title, "weight": "Bolder", "size": "Medium", "wrap": True}] +
                            [{"type": "TextBlock", "text": l, "wrap": True, "spacing": "Small", "fontType": "Monospace"} for l in body.split("\n") if l]}
            payload = {"type": "message", "attachments": [{"contentType": "application/vnd.microsoft.card.adaptive", "contentUrl": None, "content": card}]}
        else:
            payload = {"text": f"{title}\n{body}"}
            if w.get("kind") == "generic":
                payload.update(source="netdash", title=title, lines=body.split("\n"))
        out.append(("webhook",) + _post(w["url"], payload))
    if e.get("host") and e.get("to"):
        try:
            m = EmailMessage()
            m["Subject"], m["From"], m["To"] = title, e.get("from") or e.get("user"), e["to"]
            m.set_content(body or title)
            port, sec = int(e.get("port") or 587), e.get("security", "starttls")
            smtp = smtplib.SMTP_SSL(e["host"], port, timeout=20, context=ssl.create_default_context()) if sec == "ssl" \
                else smtplib.SMTP(e["host"], port, timeout=20)
            with smtp:
                if sec == "starttls":
                    smtp.starttls(context=ssl.create_default_context())
                if e.get("user") and e.get("password"):
                    smtp.login(e["user"], e["password"])
                smtp.send_message(m)
            out.append(("email", True, ""))
        except Exception as x:  # noqa: BLE001
            out.append(("email", False, str(x)[:200]))
    return out


def _log(srv, results, text):
    with srv._lock, srv.db(quiet=True) as con:
        con.executemany("INSERT INTO alert_log(at, channel, ok, error, text) VALUES(?,?,?,?,?)",
                        [(srv.now(), ch, int(ok), err, text) for ch, ok, err in results])
        con.execute("DELETE FROM alert_log WHERE id <= (SELECT MAX(id) FROM alert_log) - 500")


def process(srv):
    """Called after each poll. Returns the number of events sent."""
    conf = load_conf()
    have = any((conf.get(k) or {}) for k in ("telegram", "webhook", "email"))
    with srv._lock, srv.db(quiet=True) as con:
        r = rules(srv, con)
        last = srv.kv_get(con, "alert_last_id")
        top = con.execute("SELECT IFNULL(MAX(id), 0) FROM events").fetchone()[0]
        srv.kv_set(con, "alert_last_id", top)
        if last is None or not have or not r["enabled"] or top <= last:
            return 0      # first run, switched off or nothing new: earlier events are never sent later
        rows = [dict(x) for x in con.execute("SELECT * FROM events WHERE id > ? ORDER BY id", (last,))]
        rows = [e for e in rows if e["name"] in r["names"]]
        cut = (datetime.now() - timedelta(minutes=r["cooldown_min"])).strftime("%Y-%m-%d %H:%M:%S")
        send, repeats = [], 0
        for e in rows:
            key = f"{e['ip']}|{e['obj']}|{e['name']}"
            seen = con.execute("SELECT at FROM alert_state WHERE key=?", (key,)).fetchone()
            if seen and r["cooldown_min"] and seen[0] > cut:
                repeats += 1
                continue
            con.execute("INSERT OR REPLACE INTO alert_state VALUES(?,?)", (key, srv.now()))
            send.append(e)
        con.execute("DELETE FROM alert_state WHERE at < datetime('now', 'localtime', '-2 days')")
    if not send:
        return 0
    title, body = compose(send, repeats, send[-1]["at"])
    _log(srv, send_all(title, body, conf), f"{title}\n{body}")
    return len(send)


def test(srv):
    title, body = compose([{"sev": "info", "name": "Test", "host": "NetDash", "msg": "Test message from NetDash: alerts reach this channel."}])
    res = send_all(title, body)
    if res:
        _log(srv, res, f"{title}\n{body}")
    return [{"channel": ch, "ok": ok, "error": err} for ch, ok, err in res]


def view(srv, con):
    return {"rules": rules(srv, con), "all_names": ALL_NAMES, "default_names": DEFAULT_NAMES, "channels": channels_public(),
            "log": [dict(x) for x in con.execute("SELECT at, channel, ok, error, text FROM alert_log ORDER BY id DESC LIMIT 40")]}
