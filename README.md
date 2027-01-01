# FortiSwitch Operations Console 2.0, with NetDash

**All the information about your network in one place, with every configuration ready to export.**

NetDash reads every **Fortinet FortiSwitch** and FortiGate you have over SSH, with read-only commands, and keeps what it finds: inventory, ports, VLANs, neighbours, addresses, light levels, events and full configurations. Search it, see it on a map, follow what changed, or export all of it in one file.

Version 1 put the jobs you do one switch at a time into a single desktop app. Version 2 adds NetDash: the same idea, always on and in your browser.

It also installs as an **AI skill**, so you can ask about your network in plain words.

https://github.com/user-attachments/assets/89a74799-b0fd-4143-b65d-533e79507cb2

How it works, in 79 seconds with music. Every device in it is made up. The same video is on the [project page](https://mohammedark56.github.io/fortiswitch-ops-console/).

**[See pictures of every feature](#see-it)**

## What is in this repository

| | For | Start with |
|---|---|---|
| **NetDash** (`app/`), new in 2.0 | Watching the network: maps, optics, events, history, reports | `python app/server.py` |
| **AI skill** (`skills/netdash/`), new in 2.0 | Asking about the network in plain words | [Install the AI skill](#install-the-ai-skill) |
| **Simulated network** (`demo/`), new in 2.0 | Trying NetDash without a single switch | `python demo/run_demo.py` |
| **Desktop console** (`fortiswitch_gui.py`), from 1.0 | Changing things: bulk configuration, audits, terminal | [Desktop console](#desktop-console) |

## Try it in two minutes

You need Python 3.10 or newer. No switch, login or network access is used.

```bash
git clone https://github.com/mohammedark56/fortiswitch-ops-console.git
cd fortiswitch-ops-console
pip install -r app/requirements.txt
python demo/run_demo.py
```

Open http://127.0.0.1:8099. Eighteen invented switches answer the real poller. Two of them refuse the main login on purpose: the notes at the top of `demo/run_demo.py` say how to fix that on the **Polling** page.

## Use it on your network

```bash
python app/server.py
```

1. Open http://127.0.0.1:8088.
2. On **Devices**, add one switch by hand.
3. On **Polling**, under **Poll accounts**, press **Add account** and type the login. Choose **All switches** for the first one. NetDash tests it on the switch you added and saves it only if the switch accepts it.
4. Back on **Devices**, use **Scan subnet** to find the rest.

Use an account with a read-only admin profile. NetDash polls switches every 15 minutes and firewalls (devices with the role *firewall*) every 2 hours.

## What NetDash shows

| Page | What you get |
|---|---|
| **Overview, Findings** | Every open problem in one list: dark optics, trunks with no active member, OSPF neighbours not full, two VRRP masters, duplicate addresses, VLANs that differ between the two ends of a trunk |
| **Core and site maps** | Drawn from LLDP. Each switch shows its front panel, each link its ports, VLANs and light levels. Type a VLAN to see its path |
| **Device** | Ports, VLANs, trunks, LLDP, MAC table, OSPF, VRRP, optics, events and configuration history with differences |
| **History** | When each fibre went dark and came back, for up to 90 days |
| **Events, Alerts** | What changed between two polls, with optional notifications |
| **Search** | Any address, name or description. An IP or MAC address is traced to the port it is plugged into |
| **Polling** | The result for every switch, the log, and the **accounts** used to log in |
| **Export** | Everything NetDash knows as one JSON file, including the full configuration of each device. It can be imported into another NetDash |
| **Reports, Store** | A health report as PDF (needs Microsoft Edge), and a parts list |
| **Console** | SSH to a switch in the browser. This is the one page that can change a device; every line typed is logged |

### See it

**Export everything, configs included.** Choose what you want and download it as one file. Configurations contain encrypted passwords, so keep that file private.

![The Export page](docs/img/export.jpg)

**Follow a VLAN.** Type a VLAN number and its path lights up. Pink trunks carry it, amber ones are held back by spanning tree, and red means only one end allows it. Here VLAN 30 never reaches WH-ACC-SW-03.

![Follow a VLAN](docs/img/vlan-path.jpg)

|  |  |
|---|---|
| ![Find any device](docs/img/where-is-it.jpg)<br>**Find any device.** Type an IP or MAC address and NetDash names the switch, the port and the VLAN. | ![Search every VLAN](docs/img/vlans.jpg)<br>**Search every VLAN.** Every VLAN, its name on each switch, and where it exists. Names that differ are highlighted. |
| ![Fibre history](docs/img/fibre-history.jpg)<br>**Fibre history.** When each fibre went dark, when it came back, and for how long. Up to 90 days. | ![Events](docs/img/events.jpg)<br>**Events.** Everything that changed between two polls, with a list of what keeps going up and down. |
| ![Findings](docs/img/findings.jpg)<br>**Findings.** Open problems in one list. Acknowledge the ones you already know about. | ![Every port](docs/img/ports.jpg)<br>**Every port.** The front panel as it is now, with the VLANs, trunks and spanning tree state of each port. |
| ![Configuration changes](docs/img/config-changes.jpg)<br>**Configuration changes.** A copy is kept each time a configuration changes, and you can see exactly which lines. | ![Light levels](docs/img/optics.jpg)<br>**Light levels.** Receive and transmit power of every optic, with weak and dark ones marked. |
| ![Reports](docs/img/reports.jpg)<br>**Reports.** A network report and a fibre report from the last poll, ready to save as PDF. | ![The map](docs/img/map.jpg)<br>**The map.** NetDash draws it from what the switches say about their neighbours. The red link is the broken fibre. |

All pictures show the simulated network from `demo/`.

### More than one login

![Poll accounts](docs/img/accounts.jpg)

Some switches use a different account. On **Polling**, **Poll accounts**, add one and limit it to a network such as `10.1.2.0/24`, or allow it everywhere.

- It is tested on one switch before it is saved. A refused login is not saved.
- Each account is tried once per switch until it changes, so a wrong password does not lock the account out.
- The password goes in and never comes back out to the page. On Windows it is encrypted for your Windows account; on Linux and macOS the file is readable only by you.

## Install the AI skill

In [Claude Code](https://claude.com/claude-code):

```
/plugin marketplace add mohammedark56/fortiswitch-ops-console
/plugin install netdash@fortiswitch-ops
```

Or copy the folder `skills/netdash` into `~/.claude/skills/`. For another assistant that reads skills in the `SKILL.md` format, put the folder where it looks for them.

Start NetDash (or the demo), then ask:

- *What is down right now?*
- *Where is 203.0.113.19 plugged in?*
- *Which fibre went dark today?*
- *Which switches carry VLAN 30, and do they all call it the same?*

The skill only reads your local NetDash. It makes no changes, never handles a password, and sends you to the Polling page if a login is missing. What it reads becomes part of your conversation with the assistant, so use it where your company allows that. For the demo, set `NETDASH_URL=http://127.0.0.1:8099`.

## Security notes

- **No credentials, addresses or configurations are in this repository.** The demo network is invented and uses the addresses reserved for documentation.
- NetDash keeps its data outside this folder: `%LOCALAPPDATA%\NetDash` on Windows, `~/.netdash` elsewhere, or wherever `NETDASH_HOME` points. That folder holds your switch configurations. Protect it.
- NetDash has no login of its own and listens on this computer only. Do not start it with `--host 0.0.0.0` or publish its port.
- The poll sends only `get`, `show` and `diagnose ... list` commands, checked against a list before they leave. The Console page is the exception: it sends what you type.
- SSH host keys are accepted without being checked. Use it on a management network you trust.

## Settings

| | |
|---|---|
| Site names | `SITE_NAMES` in `app/server.py` maps the first part of a hostname to a site: `WH-ACC-SW-01` is *Warehouse* |
| Trunk names | Trunks are read when their name starts with `PO` |
| `NETDASH_HOME` | Data folder |
| `NETDASH_SSH_USER`, `NETDASH_SSH_PASS` | Main account from the environment instead of the page |
| `NETDASH_TAILNET_HOSTS` | Names allowed to use the Console through Tailscale Serve |

---

# Desktop console

The original 1.0 app is unchanged: bulk configuration, audits, optical diagnostics, topology mapping and a SecureCRT-style terminal in one Tkinter window. It reads and it **changes** devices.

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

## Run from source

Windows 10/11 (Linux works for most features; SecureCRT session tools are Windows-only), Python 3.10+ and SSH access to your devices.

```bash
pip install -r requirements.txt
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

To build the exe: `pip install pyinstaller`, then `pyinstaller FortiSwitchConsole.spec`. It is written to `dist/`.

The desktop app stores its credentials in plain JSON, unlike NetDash. Protect the folder, or use a limited account. Bulk-change actions ask for confirmation, but they do change live devices: test on one switch first.

---

## Disclaimer

This is an independent project. It is not affiliated with or endorsed by Fortinet, VanDyke, Paessler (PRTG) or SolarWinds. Product names and logos belong to their owners. Use it at your own risk on networks you are authorised to manage.

## License

[MIT](LICENSE). NetDash includes [GSAP](https://gsap.com/standard-license) and [xterm.js](https://xtermjs.org) (MIT), each under its own license.
