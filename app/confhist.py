"""Config history: every backup that differs from the one before it is kept, so a change can be seen and dated.

The poll refreshes each device's config every few hours (live_poll.CONFIG_EVERY_H). server.import_export
hands every accepted backup to store(): when the text differs from the latest stored version a new version
row is written (compressed) with the number of lines added and removed.

Two things change on every `show` although nobody touched the device, and are left out of the comparison:
FortiOS re-salts each `ENC ...` secret, and the header's `#conf_file_ver` counter. Diffs show secrets masked.
"""
import difflib
import hashlib
import re
import zlib

KEEP = 60          # versions kept per device
MAX_DIFF = 4000    # diff lines returned to the page

_ENC = re.compile(r"\bENC\s+\S+")
_SKIP = ("#conf_file_ver=",)


def init(con):
    con.executescript("""
        CREATE TABLE IF NOT EXISTS config_versions(id INTEGER PRIMARY KEY, ip TEXT, at TEXT, sha TEXT,
            lines INTEGER, added INTEGER, removed INTEGER, data BLOB);
        CREATE INDEX IF NOT EXISTS config_versions_ip ON config_versions(ip, id);
    """)


def normalize(cfg):
    """The text that is compared and diffed: secrets masked, the version counter dropped."""
    out = []
    for line in (cfg or "").replace("\r\n", "\n").split("\n"):
        if line.startswith(_SKIP):
            continue
        out.append(_ENC.sub("ENC ***", line.rstrip()))
    return out


def _count(a, b):
    add = rem = 0
    for l in difflib.unified_diff(a, b, n=0, lineterm=""):
        if l.startswith("+") and not l.startswith("+++"):
            add += 1
        elif l.startswith("-") and not l.startswith("---"):
            rem += 1
    return add, rem


def store(con, ip, cfg, at):
    """Keep this backup if it differs from the latest version. Returns None when unchanged, else
    {"first": bool, "added": n, "removed": n}."""
    norm = normalize(cfg)
    sha = hashlib.sha1("\n".join(norm).encode("utf-8", "replace")).hexdigest()
    last = con.execute("SELECT sha, data FROM config_versions WHERE ip=? ORDER BY id DESC LIMIT 1", (ip,)).fetchone()
    if last and last[0] == sha:
        return None
    add = rem = 0
    if last:
        add, rem = _count(normalize(zlib.decompress(last[1]).decode("utf-8", "replace")), norm)
    con.execute("INSERT INTO config_versions(ip, at, sha, lines, added, removed, data) VALUES(?,?,?,?,?,?,?)",
                (ip, at, sha, len(norm), add, rem, zlib.compress(cfg.encode("utf-8", "replace"), 9)))
    con.execute("DELETE FROM config_versions WHERE ip=? AND id NOT IN "
                "(SELECT id FROM config_versions WHERE ip=? ORDER BY id DESC LIMIT ?)", (ip, ip, KEEP))
    return {"first": last is None, "added": add, "removed": rem}


def seed(con):
    """First start with config history: the backups already stored become version 1 of each device."""
    if con.execute("SELECT 1 FROM config_versions LIMIT 1").fetchone():
        return 0
    n = 0
    for ip, cfg, at in con.execute("SELECT ip, config, at FROM backups").fetchall():
        if cfg and store(con, ip, cfg, at or ""):
            n += 1
    return n


def versions(con, ip):
    return [dict(zip(("id", "at", "lines", "added", "removed"), r)) for r in con.execute(
        "SELECT id, at, lines, added, removed FROM config_versions WHERE ip=? ORDER BY id DESC", (ip,))]


def text(con, vid):
    r = con.execute("SELECT ip, at, data FROM config_versions WHERE id=?", (vid,)).fetchone()
    return (r[0], r[1], zlib.decompress(r[2]).decode("utf-8", "replace")) if r else None


def diff(con, a_id, b_id):
    """Unified diff (3 lines of context) from version a to version b, as hunks the page can colour."""
    a, b = text(con, a_id), text(con, b_id)
    if not a or not b or a[0] != b[0]:
        return None
    hunks, cur, add, rem, n = [], None, 0, 0, 0
    for l in difflib.unified_diff(normalize(a[2]), normalize(b[2]), n=3, lineterm=""):
        if l.startswith(("---", "+++")):
            continue
        if l.startswith("@@"):
            cur = {"at": l, "lines": []}
            hunks.append(cur)
            continue
        tag = l[:1] if l[:1] in "+-" else " "
        add += tag == "+"
        rem += tag == "-"
        n += 1
        if n <= MAX_DIFF and cur is not None:
            cur["lines"].append([tag, l[1:]])
    return {"ip": a[0], "a": {"id": a_id, "at": a[1]}, "b": {"id": b_id, "at": b[1]}, "added": add, "removed": rem,
            "hunks": hunks, "truncated": n > MAX_DIFF}
