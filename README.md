# FortiSwitch Operations Console

A desktop toolkit for network engineers who run fleets of **Fortinet FortiSwitch** (and FortiGate) devices over SSH. It puts the jobs you normally do one switch at a time into a single Tkinter app: bulk configuration, audits, optical diagnostics, topology mapping and a built-in SecureCRT-style terminal.

> Built and used in production to operate a multi-site FortiSwitch/FortiGate estate. Everything site-specific (credentials, SNMP community, monitoring servers, hostnames) lives in local config files that are **not** part of this repository.

## Demo



https://github.com/user-attachments/assets/db25c4e1-79e9-4999-a854-22003d906470



## Features

| Area | What it does |
|---|---|
| **Bulk operations** | Push NTP/timezone, SNMP community, FortiLAN Cloud and admin accounts to many switches at once, then verify each result |
| **Loop audit** | Audit and fix STP and Layer 2/3 loops, diagnose STP VLAN lists and check VRRP state |
| **LLDP port descriptions** | Relabel switch ports from live LLDP neighbor data, or push descriptions from an Excel sheet |
| **SFP / optical** | Inventory connected SFPs and scan DDM optical power (Tx/Rx dBm) with CSV export |
| **OSPF status** | Fetch OSPF neighbors and details across the fleet |
| **Switch DB browser** | Sync switch state (interfaces, VLANs, trunks, ARP, MAC) into SQLite, compare live vs stored config, locate a MAC address |
| **Network Map** | Auto-draw the topology from the database, drag nodes, save and export the diagram |
| **Live Map Dashboard** | Online status, active VLANs and degraded trunks at a glance |
| **SecureCRT Console** | Tabbed SSH terminal with VT100 line emulation and keyword highlighting (IPs, MACs, VLANs, up/down, dBm) with selectable colour palettes |
| **Network Mind** | Rule-based assistant for audits ("check network", "vlan issues", "ospf health", "path from A to B"), with optional Google Gemini analysis |
| **Monitoring import** | Fetch device lists from PRTG and SolarWinds |
| **Credentials manager** | Several global and per-device credential sets, tried in order with lockout-aware retries |
| **Utilities** | Ping sweeps, subnet auto-detection, IP and serial inventory export, SecureCRT session rebuild |

## Download (no Python needed)

Get `FortiSwitchConsole.exe` from the [Releases](../../releases) page, put it in its own folder and run it. Every library is bundled. The exe isn't code-signed, so Windows SmartScreen may warn: click **More info → Run anyway**. On PCs with **Smart App Control** turned on, unsigned apps are blocked; run from source instead.

## Requirements (run from source)

- Windows 10/11 (Linux works for most features; SecureCRT session tools are Windows-only)
- Python 3.10+
- SSH access to your FortiSwitch/FortiGate devices

```bash
pip install -r requirements.txt
```

## Quick start

```bash
git clone https://github.com/mohammedark56/fortiswitch-ops-console.git
cd fortiswitch-ops-console
copy config.example.json config.json
copy fortigate_devices.example.csv fortigate_devices.csv
python fortiswitch_gui.py
```

1. Edit `fortigate_devices.csv`: one `ip,hostname` row per switch.
2. Edit `config.json` for your site (see below).
3. Start the app and add your SSH credentials in **Global Credentials**. They are saved locally in `fortiswitch_creds.json`, which git ignores.

## Configuration

Every site-specific value is read from `config.json`. Missing keys fall back to safe defaults.

| Key | Purpose |
|---|---|
| `default_credentials` | Credentials tried when no saved one works. Leave this empty and use the in-app manager instead |
| `snmp_community` / `snmp_hosts` | Values the **Fix SNMP Community** action pushes |
| `prtg_host` / `solarwinds_host` | Default servers for the PRTG and SolarWinds import dialogs |
| `securecrt_sessions_dir` | SecureCRT session folder (defaults to `%APPDATA%\VanDyke\Config\Sessions`) |
| `site_groups` | Hostname fragments used to colour-group switches on the map |
| `topology_layout` | Optional fixed map positions: `{"hostname": [x, y]}` |
| `hostname_aliases` | Spelling variants to normalise when matching trunk names |

The optional AI features read `GEMINI_API_KEY` from the environment or from a local `.env` file (git-ignored).

## Build a standalone .exe

```bash
pip install pyinstaller
pyinstaller FortiSwitchConsole.spec
```

The executable is written to `dist/FortiSwitchConsole.exe`.

## Security notes

- The repository ships **no credentials**. `config.json`, `fortiswitch_creds.json`, `fortiswitch_device_creds.json`, `.env`, device lists, databases and logs are all in `.gitignore`.
- Credentials are stored locally in plain JSON. Protect the folder, or use a dedicated read-only or limited account for audits.
- Bulk-change actions ask for confirmation, but they do change live devices. Test on one switch first.

## Disclaimer

This is an independent project. It is not affiliated with or endorsed by Fortinet, VanDyke, Paessler (PRTG) or SolarWinds. Use it at your own risk on networks you are authorised to manage.

## License

[MIT](LICENSE)
