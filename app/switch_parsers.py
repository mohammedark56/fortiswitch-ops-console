"""Parsers for FortiSwitch command output: LLDP, trunks / LACP, STP, VRRP, interfaces and SFP diagnostics."""
import re
import time

PTY_TERM_SCRAPE, PTY_WIDTH, PTY_HEIGHT = "vt100", 250, 60


class Parsers:
    """Kept as a class because the parsers share limits; it has no window and no state."""

    def log(self, msg):
        pass

    def read_until_prompt(self, shell, cmd, timeout=30):
        # Flush paramiko buffer before sending a new command
        while shell.recv_ready():
            shell.recv(65535)
            
        self.log(f"  > Running: {cmd}\n")
        shell.send(cmd + "\n")
        output = ""
        start_time = time.time()
        no_data_time = time.time()
        
        while True:
            if shell.recv_ready():
                chunk = shell.recv(65535).decode('utf-8', errors='ignore')
                output += chunk
                no_data_time = time.time()
                
                # Handle FortiOS paging automatically
                if "--More--" in chunk or "More: " in chunk or output.endswith("--More-- "):
                    shell.send(" ")
            else:
                time.sleep(0.1)
                
            lines = output.strip().splitlines()
            if lines:
                last_line = lines[-1].strip()
                # Check for standard FortiOS prompts
                if last_line.endswith('#') or last_line.endswith('$') or last_line.endswith('>'):
                    if cmd not in last_line:
                        break
                    
            if time.time() - start_time > timeout:
                self.log(f"  [WARNING] Command '{cmd}' reached hard timeout of {timeout}s.\n")
                break
                
            # Only break if absolutely no data has been received for a VERY long time
            if len(output) > 0 and (time.time() - no_data_time > 15.0):
                self.log(f"  [WARNING] Command '{cmd}' stalled for 15s.\n")
                break
                
        return output

    OPT_RX_HIGH_ALARM, OPT_RX_HIGH_WARN = -3.0, -5.0

    OPT_RX_LOW_WARN, OPT_RX_LOW_ALARM = -18.0, -22.0

    OPT_TX_HIGH_ALARM, OPT_TX_HIGH_WARN = 1.0, -1.0

    OPT_TX_LOW_WARN, OPT_TX_LOW_ALARM = -11.0, -13.0

    def parse_modules_status_blocks(self, out):
        """Parse 'get switch modules status' -> {port: readings}. This is the command
        that actually works on these switches ('modules details' returns nothing).

        SFP/SFP+ print one value per key ("tx_power  -2.65 dBm"). QSFP/QSFP+ print
        one value per lane ("tx_power[0] ... tx_power[3]"), so each port carries a
        "lanes" list; the top-level tx/rx/bias/flags are lane 1 for older callers.
        A dark receiver reads "-inf dBm": that is loss of signal, kept as rx=None
        with rx_los=True rather than silently dropped."""
        val_re = re.compile(r'^\s*(temperature|voltage|laser_bias|tx_power|rx_power|alarm_flags|warning_flags)'
                            r'(?:\[(\d+)\])?\s+(\S+)', re.M)
        mods = {}
        for m in re.finditer(r'Port\((\S+?)\)(.*?)(?=Port\(|\Z)', out, re.S):
            port, body = m.group(1), m.group(2)
            if re.search(r'^\s*Empty\s*$', body, re.M):
                continue
            top, lanes = {}, {}
            for key, idx, raw in val_re.findall(body):
                if key.endswith("flags"):
                    val = raw if raw.lower().startswith("0x") else None
                else:
                    low = raw.lower()
                    if low in ("-inf", "inf", "+inf", "nan"):
                        val = float("-inf") if low.startswith("-") else None
                    else:
                        try:
                            val = float(raw)
                        except ValueError:
                            val = None
                (lanes.setdefault(int(idx), {}) if idx != "" else top)[key] = val

            def lane_rec(src, n):
                rx, tx = src.get("rx_power"), src.get("tx_power")
                return {"lane": n, "bias": src.get("laser_bias"),
                        "tx": None if tx == float("-inf") else tx, "tx_off": tx == float("-inf"),
                        "rx": None if rx == float("-inf") else rx, "rx_los": rx == float("-inf"),
                        "alarm_flags": src.get("alarm_flags"), "warning_flags": src.get("warning_flags")}

            lane_list = ([lane_rec(lanes[i], i + 1) for i in sorted(lanes)] if lanes
                         else [lane_rec(top, None)])
            first = lane_list[0]
            rec = {"temp": top.get("temperature"), "voltage": top.get("voltage"),
                   "bias": first["bias"], "tx": first["tx"], "rx": first["rx"], "rx_los": first["rx_los"],
                   "tx_off": first["tx_off"], "alarm_flags": first["alarm_flags"],
                   "warning_flags": first["warning_flags"], "lanes": lane_list}
            if (all(l["tx"] is None and l["rx"] is None and not l["rx_los"] for l in lane_list)
                    and rec["temp"] is None):
                continue
            mods[port] = rec
        return mods

    def parse_modules_summary_table(self, out):
        """Parse 'get switch modules summary' -> {port: vendor/part/type}."""
        info = {}
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 2 and re.match(r'^port\d+$', parts[0], re.I):
                if parts[1].upper() == "EMPTY":
                    continue
                get = lambda i: parts[i] if len(parts) > i else ""
                info[parts[0]] = {"state": get(1), "type": get(2), "dmi": get(3),
                                  "transceiver": get(4), "rx_status": get(5),
                                  "vendor": get(6).lstrip('+'), "part": get(7), "serial": get(8)}
        return info

    def parse_port_descriptions(self, config_out):
        """Parse 'show switch physical-port' -> {port: description}."""
        desc, current = {}, None
        for line in config_out.splitlines():
            m = re.match(r'\s*edit "(.+)"\s*$', line)
            if m:
                current = m.group(1)
                continue
            m = re.match(r'\s*set description "(.*)"\s*$', line)
            if m and current:
                desc[current] = m.group(1)
        return desc

    OPT_TX_LIMITS_LONG_REACH = (4.5, 4.0, -5.0, -7.0)

    @staticmethod
    def is_long_reach_optic(transceiver):
        return bool(re.search(r'\b(?:\d+G-?)?(?:Base-)?(?:ER4?|ZR4?|EZR)\b', transceiver or "", re.I))

    def evaluate_optical_power(self, tx, rx, alarm_flags=None, rx_status="", rx_los=False, tx_off=False,
                               transceiver=""):
        """Return (status text, row tag). Flags both too-high and too-low levels.
        rx_los / tx_off: the module reported -inf dBm (no light / laser off).
        transceiver: e.g. "40G-Base-ER4"; long-reach optics use their own Tx limits."""
        notes, severity = [], 0          # 0 ok, 1 warn, 2 alarm
        tx_hi_a, tx_hi_w, tx_lo_w, tx_lo_a = (self.OPT_TX_LIMITS_LONG_REACH if self.is_long_reach_optic(transceiver)
                                              else (self.OPT_TX_HIGH_ALARM, self.OPT_TX_HIGH_WARN,
                                                    self.OPT_TX_LOW_WARN, self.OPT_TX_LOW_ALARM))

        def mark(note, level):
            nonlocal severity
            notes.append(note)
            severity = max(severity, level)

        if rx_los:
            mark("Rx LOS (no light)", 2)
        if tx_off:
            mark("Tx off", 2)
        if rx is not None:
            if rx >= self.OPT_RX_HIGH_ALARM:
                mark("Rx HIGH", 2)
            elif rx >= self.OPT_RX_HIGH_WARN:
                mark("Rx high", 1)
            elif rx <= self.OPT_RX_LOW_ALARM:
                mark("Rx LOW", 2)
            elif rx <= self.OPT_RX_LOW_WARN:
                mark("Rx low", 1)
        if tx is not None:
            if tx >= tx_hi_a:
                mark("Tx HIGH", 2)
            elif tx >= tx_hi_w:
                mark("Tx high", 1)
            elif tx <= tx_lo_a:
                mark("Tx LOW", 2)
            elif tx <= tx_lo_w:
                mark("Tx low", 1)
        if alarm_flags and alarm_flags not in ("0x0000", "0x00", "0x0"):
            mark(f"flags {alarm_flags}", 2)
        # QSFP modules leave the summary's RX column as "N/A": that is "not reported", not a fault
        if rx_status and rx_status.upper() not in ("OK", "", "N/A", "NA", "-") \
                and not (rx_los and rx_status.upper() == "LOS"):   # already reported as Rx LOS
            mark(f"RX {rx_status}", 1)

        if tx is None and rx is None and not rx_los and not tx_off:
            return "No DDM data", "ddm_none"
        if not notes:
            return "OK", "ddm_ok"
        return ", ".join(notes), "ddm_alarm" if severity == 2 else "ddm_warn"

    def parse_interfaces(self, show_interface_out):
        interfaces = {}
        pattern = re.compile(r'edit\s+"?([\w\-]+)"?(.+?)next', re.DOTALL)
        for match in pattern.finditer(show_interface_out):
            name = match.group(1)
            body = match.group(2)
            
            ip_match = re.search(r'set\s+ip\s+([\d\.]+)\s+([\d\.]+)', body)
            vlan_match = re.search(r'set\s+vlanid\s+(\d+)', body)
            
            ip = ip_match.group(1) if ip_match else None
            mask = ip_match.group(2) if ip_match else None
            vlanid = int(vlan_match.group(1)) if vlan_match else None
            
            if ip:
                interfaces[name] = {
                    'ip': ip,
                    'netmask': mask,
                    'vlanid': vlanid
                }
        return interfaces

    def parse_trunks(self, show_switch_interface_out):
        trunks = {}
        pattern = re.compile(r'edit\s+"?([\w\-]+)"?(.+?)next', re.DOTALL)
        for match in pattern.finditer(show_switch_interface_out):
            name = match.group(1)
            body = match.group(2)
            
            if name.startswith("PO"):
                allowed_match = re.search(r'set\s+allowed-vlans\s+([\d\,\-]+)', body)
                allowed_vlans = []
                if allowed_match:
                    vlan_str = allowed_match.group(1)
                    for part in vlan_str.split(','):
                        if '-' in part:
                            start, end = part.split('-')
                            allowed_vlans.extend(range(int(start), int(end) + 1))
                        else:
                            allowed_vlans.append(int(part))
                trunks[name] = allowed_vlans
        return trunks

    def parse_lacp_trunk(self, trunk_list_out, trunk_name):
        pattern = re.compile(rf"Trunk Name:\s+{trunk_name}\s+.*?(?=(?:Trunk Name:|$))", re.DOTALL)
        match = pattern.search(trunk_list_out)
        if not match:
            return None
        
        body = match.group(0)
        active_ports = []
        active_section = re.search(r"Active Port\s+Up\s+Time\s+_*?\s+([\s\S]*?)(?=Non-Active Port|LACP flags:|$)", body)
        if active_section:
            for line in active_section.group(1).split('\n'):
                line = line.strip()
                if line and not line.startswith('_'):
                    parts = re.split(r'\s{2,}', line)
                    if parts:
                        active_ports.append(parts[0])
                        
        non_active_ports = {}
        non_active_section = re.search(r"Non-Active Port\s+Status\s+_*?\s+([\s\S]*?)(?=LACP flags:|$)", body)
        if non_active_section:
            for line in non_active_section.group(1).split('\n'):
                line = line.strip()
                if line and not line.startswith('_'):
                    parts = re.split(r'\s{2,}', line)
                    if len(parts) >= 2:
                        non_active_ports[parts[0]] = parts[1]
                        
        return {
            'active_ports': active_ports,
            'non_active_ports': non_active_ports
        }

    def check_stp_blocked(self, stp_out, trunk_name):
        """Role / state of a trunk from 'diagnose stp instance list' (use that, not 'summary list':
        the summary leaves out ports that are not forwarding, so a blocked trunk read as N/A).
        Matches the Port column exactly; long names are cut to 15 characters plus '>'."""
        if not stp_out or not trunk_name:
            return None, None
        for line in stp_out.split('\n'):
            parts = [p.strip() for p in re.split(r'\s{2,}', line.strip()) if p.strip()]
            if len(parts) < 6:
                continue
            col = parts[0]
            if col == trunk_name or (col.endswith('>') and len(col) > 1 and trunk_name.startswith(col[:-1])):
                return parts[4], parts[5]
        return None, None

    def build_sfp_power_report(self, hostname, ip, modules_out, config_out, summary_out=""):
        # Configured descriptions: edit "portX" ... set description "..."
        desc, current = {}, None
        for line in config_out.splitlines():
            m = re.match(r'\s*edit "(.+)"\s*$', line)
            if m:
                current = m.group(1)
                continue
            m = re.match(r'\s*set description "(.*)"\s*$', line)
            if m and current:
                desc[current] = m.group(1)

        # Fall back to the last LLDP neighbour seen on that port
        lldp = {}
        try:
            conn = sqlite3.connect(self.db_path)
            for lp, nh, npt in conn.execute(
                    "SELECT local_port, neighbor_host, neighbor_port FROM lldp_neighbors WHERE ip=? ORDER BY rowid DESC", (ip,)):
                if lp and lp not in lldp:
                    lldp[lp] = f"{nh} {npt}".strip() + "  (lldp)"
            conn.close()
        except Exception:
            pass

        # Same parser as the SFP Power tab: SFP = one reading, QSFP = one per lane,
        # "-inf dBm" = no light (shown as LOS instead of being dropped).
        mods = self.parse_modules_status_blocks(modules_out)
        kinds = self.parse_modules_summary_table(summary_out) if summary_out else {}
        dbm = lambda v, off, word: word if off else ("-" if v is None else f"{v:.2f} dBm")
        rows, n_mod = [], 0
        for port in sorted(mods, key=lambda p: int(re.search(r'\d+', p).group()) if re.search(r'\d+', p) else 0):
            rec, n_mod = mods[port], n_mod + 1
            label = desc.get(port) or lldp.get(port) or "-"
            lanes = rec["lanes"]
            for i, ln in enumerate(lanes):
                status, _tag = self.evaluate_optical_power(ln["tx"], ln["rx"], ln.get("alarm_flags"),
                                                           rx_los=ln["rx_los"], tx_off=ln["tx_off"],
                                                           transceiver=kinds.get(port, {}).get("transceiver", ""))
                first = i == 0
                rows.append((port if first else "", f"L{ln['lane']}" if ln["lane"] else "-",
                             label if first else "",
                             f"{rec['temp']:.1f} C" if first and rec["temp"] is not None else "",
                             f"{rec['voltage']:.3f} V" if first and rec["voltage"] is not None else "",
                             dbm(ln["tx"], ln["tx_off"], "OFF"), dbm(ln["rx"], ln["rx_los"], "LOS"), status))

        if not rows:
            return f"\r\n[SFP Power] {hostname}: no optical modules with power readings found.\r\n"
        w = [max(len(h), max(len(r[i]) for r in rows)) for i, h in
             enumerate(("Port", "Lane", "Description", "Temp", "Voltage", "TX power", "RX power", "Status"))]
        fmt_row = lambda r: (f"{r[0]:<{w[0]}}  {r[1]:<{w[1]}}  {r[2]:<{w[2]}}  {r[3]:>{w[3]}}  {r[4]:>{w[4]}}"
                             f"  {r[5]:>{w[5]}}  {r[6]:>{w[6]}}  {r[7]}")
        head = fmt_row(("Port", "Lane", "Description", "Temp", "Voltage", "TX power", "RX power", "Status"))
        lines = ["", f"SFP Power - {hostname} ({ip}) - {n_mod} module(s)", "", head, "-" * len(head)]
        lines += [fmt_row(r) for r in rows]
        return "\r\n".join(lines) + "\r\n"

    def parse_vrrp_output(self, text):
        instances = []
        blocks = re.split(r'Interface:\s*', text)
        for block in blocks:
            if not block.strip():
                continue
            lines = block.splitlines()
            if not lines:
                continue
            first_line = lines[0]
            intf_match = re.match(r'^([^\s,]+)', first_line)
            if not intf_match:
                continue
            interface = intf_match.group(1)
            
            vrid = None
            vrip = "N/A"
            priority = 0
            state = "N/A"
            vrmac = "N/A"
            
            for line in lines:
                line_clean = line.strip()
                if not line_clean:
                    continue
                
                vrid_match = re.search(r'VRID:\s*(\d+)', line_clean, re.IGNORECASE)
                if vrid_match:
                    vrid = int(vrid_match.group(1))
                
                vrip_match = re.search(r'vrip:\s*([\d\.]+)', line_clean, re.IGNORECASE)
                if vrip_match:
                    vrip = vrip_match.group(1)
                    
                priority_match = re.search(r'priority:\s*(\d+)', line_clean, re.IGNORECASE)
                if priority_match:
                    priority = int(priority_match.group(1))
                    
                state_match = re.search(r'state:\s*(\S+)', line_clean, re.IGNORECASE)
                if state_match:
                    state = state_match.group(1).rstrip(',').strip()
                    
                vrmac_match = re.search(r'vrmac:\s*(\S+)', line_clean, re.IGNORECASE)
                if vrmac_match:
                    vrmac = vrmac_match.group(1).rstrip(',').strip()
                    
            if vrid is not None:
                instances.append({
                    "interface": interface,
                    "vrid": vrid,
                    "vrip": vrip,
                    "priority": priority,
                    "state": state,
                    "vrmac": vrmac
                })
        return instances

    def parse_lldp_neighbors_detail(self, text):
        neighbors = []
        blocks = re.split(r'_{10,}', text)
        if len(blocks) <= 1:
            blocks = re.split(r'(?=Neighbor learned on port|Local Port\s*:)', text, flags=re.IGNORECASE)
            
        for block in blocks:
            if not block.strip():
                continue
                
            local_port = None
            neighbor_host = None
            neighbor_port = None
            
            for line in block.splitlines():
                line_str = line.strip()
                if not line_str:
                    continue
                    
                m_port = re.match(r"^(?:Local Port|Port name|Port|Port\(name\))\s*:\s*(\S+)", line_str, re.IGNORECASE)
                if m_port:
                    local_port = m_port.group(1).strip()
                    continue
                    
                m_port_alt = re.search(r'Neighbor learned on port\s+(\S+)\s+by LLDP', line_str, re.IGNORECASE)
                if m_port_alt:
                    local_port = m_port_alt.group(1).strip()
                    continue
                    
                m_sys = re.match(r"^(?:System Name|SysName)\s*:\s*(.+)", line_str, re.IGNORECASE)
                if m_sys:
                    neighbor_host = m_sys.group(1).strip()
                    continue
                    
                m_pid = re.match(r"^Port ID\s*:\s*(?:interface-name\s+)?(\S+)", line_str, re.IGNORECASE)
                if m_pid:
                    rp = m_pid.group(1).strip()
                    rp = re.sub(r'\s*\(.*\)', '', rp)
                    neighbor_port = rp
                    continue
            
            if local_port and neighbor_host:
                neighbors.append({
                    "local_port": local_port,
                    "neighbor_host": neighbor_host,
                    "neighbor_port": neighbor_port if neighbor_port else "N/A"
                })
        return neighbors
