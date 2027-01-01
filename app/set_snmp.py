"""Store the SNMP community NetDash reads the switches with. Run it yourself:

    python set_snmp.py

The community is typed at a hidden prompt and saved to snmp.json beside this file, readable only by your
Windows account. It is never sent to the browser. SNMP v2c (read-only: NetDash never writes over SNMP).
"""
import getpass

import snmp

old = snmp.load_conf()
comm = getpass.getpass("SNMP community" + (" (Enter = keep the saved one)" if old.get("community") else "") + ": ")
if not comm:
    if not old.get("community"):
        raise SystemExit("No community entered; nothing saved.")
    comm = old["community"]
ver = input(f"SNMP version, 2c or 1 [{old.get('version', '2c')}]: ").strip() or old.get("version", "2c")
if ver not in ("2c", "1"):
    raise SystemExit("Version must be 2c or 1; nothing saved.")
conf = {**old, "community": comm, "version": ver}
conf.setdefault("port", 161)
conf.setdefault("timeout", 2)
conf.setdefault("retries", 1)
snmp.save_conf(conf)
print(f"Saved in {snmp.CONF_FILE} (SNMP v{ver}).")

ip = input("Test it now on a switch? IP address (Enter = skip): ").strip()
if ip:
    r = snmp.probe(ip, conf)
    if r["ok"]:
        up = sum(1 for i in r["interfaces"] if i["oper"] == "up")
        print(f"OK: {r['system']['name']} answered in {r['took_ms']} ms, up {r['system']['uptime']}, "
              f"{len(r['interfaces'])} interfaces ({up} up). Details: python snmp.py {ip}")
    else:
        print(f"No luck: {r['error']}\n{r.get('hint') or ''}\nThis PC reaches {ip} as {r.get('source_ip')}.")
