"""Where NetDash keeps its data: outside the program folder, so an update or a git push never touches it.

NETDASH_HOME if it is set, else a "NetDash" folder in %LOCALAPPDATA% (Windows) or ~/.netdash (Linux, macOS).
It holds the database, backups, logs and saved logins.
"""
import os

_default = (os.path.join(os.environ["LOCALAPPDATA"], "NetDash") if os.name == "nt" and os.environ.get("LOCALAPPDATA")
            else os.path.join(os.path.expanduser("~"), ".netdash"))
DATA = os.path.abspath(os.environ.get("NETDASH_HOME") or _default)
os.makedirs(DATA, mode=0o700, exist_ok=True)
