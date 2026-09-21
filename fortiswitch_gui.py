import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import csv
import threading
import queue
import paramiko
import time
import sys
import concurrent.futures
from collections import Counter
import re
import socket
import struct
import sqlite3
import ipaddress
import math
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

def get_base_path(filename):
    return os.path.join(SCRIPT_DIR, filename)


# Site-specific settings live in config.json (git-ignored); see config.example.json
import json as _json

DEFAULT_CONFIG = {
    "default_credentials": [],   # tried when no saved credential works; keep real ones out of git
    "snmp_community": "CHANGE_ME",
    "snmp_hosts": ["192.0.2.10", "192.0.2.20"],
    "prtg_host": "192.0.2.10",
    "solarwinds_host": "192.0.2.20",
    "securecrt_sessions_dir": os.path.join(os.environ.get("APPDATA", ""), "VanDyke", "Config", "Sessions"),
    "site_groups": [],           # hostname fragments used to group switches on the topology map
    "topology_layout": {},       # {"hostname": [x, y]} fixed map positions; empty = automatic layout
    "hostname_aliases": {},      # {"spelling-variant": "canonical"} applied when matching trunk names
}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(get_base_path("config.json"), encoding="utf-8") as f:
            cfg.update(_json.load(f))
    except FileNotFoundError:
        pass
    except Exception as e:
        print(f"config.json ignored: {e}")
    return cfg


CONFIG = load_config()




# Color Palette (Elegant Slate Theme)
BG_MAIN = "#1E1E2E"
BG_CARD = "#252538"
BG_TEXT = "#181825"
FG_MAIN = "#CDD6F4"
FG_MUTED = "#A6ADC8"
ACCENT_BLUE = "#89B4FA"
ACCENT_GREEN = "#A6E3A1"
ACCENT_RED = "#F38BA8"
ACCENT_YELLOW = "#F9E2AF"
FONT_FAMILY = "Segoe UI"

# SecureCRT console palettes: terminal bg/fg plus one colour per highlight class (None = plain fg)
TERM_PALETTES = {
    "Catppuccin Mocha": {"bg": "#1e1e2e", "fg": "#cdd6f4", "host": "#cba6f7", "iface": "#89dceb", "ok": "#a6e3a1", "bad": "#f38ba8", "kw": "#f9e2af", "addr": "#fab387", "vlan": "#f5c2e7", "port": "#b4befe", "mac": "#94e2d5", "speed": "#89b4fa", "power": "#f2cdcd"},
    "Dracula":          {"bg": "#282a36", "fg": "#f8f8f2", "host": "#bd93f9", "iface": "#8be9fd", "ok": "#50fa7b", "bad": "#ff5555", "kw": "#f1fa8c", "addr": "#ffb86c", "vlan": "#ff79c6", "port": "#a4b9ef", "mac": "#d4a373", "speed": "#6fb3ff", "power": "#f4a6a6"},
    "Nord":             {"bg": "#2e3440", "fg": "#d8dee9", "host": "#b48ead", "iface": "#88c0d0", "ok": "#a3be8c", "bad": "#bf616a", "kw": "#ebcb8b", "addr": "#d08770", "vlan": "#e8a2c8", "port": "#81a1c1", "mac": "#8fbcbb", "speed": "#7b9fd4", "power": "#f0c4a8"},
    "Monokai":          {"bg": "#272822", "fg": "#f8f8f2", "host": "#ae81ff", "iface": "#66d9ef", "ok": "#a6e22e", "bad": "#f92672", "kw": "#e6db74", "addr": "#fd971f", "vlan": "#ff6ac1", "port": "#9ecbff", "mac": "#a1efe4", "speed": "#78a8ff", "power": "#f5a3a3"},
    "Gruvbox Dark":     {"bg": "#282828", "fg": "#ebdbb2", "host": "#d3869b", "iface": "#83a598", "ok": "#b8bb26", "bad": "#fb4934", "kw": "#fabd2f", "addr": "#fe8019", "vlan": "#8ec07c", "port": "#a89aff", "mac": "#b0c4de", "speed": "#7daea3", "power": "#f2a6a6"},
    "Solarized Dark":   {"bg": "#002b36", "fg": "#93a1a1", "host": "#6c71c4", "iface": "#2aa198", "ok": "#859900", "bad": "#dc322f", "kw": "#b58900", "addr": "#cb4b16", "vlan": "#d33682", "port": "#268bd2", "mac": "#e3c9a8", "speed": "#7fd4ff", "power": "#f0a0a0"},
    "SecureCRT Classic": {"bg": "#000000", "fg": "#c0c0c0", "host": "#00ffff", "iface": "#ffff00", "ok": "#00ff00", "bad": "#ff4040", "kw": "#ffffff", "addr": "#ff80ff", "vlan": "#ff8000", "port": "#80c0ff", "mac": "#40e0d0", "speed": "#8080ff", "power": "#ffc080"},
    "Solarized Light":  {"bg": "#fdf6e3", "fg": "#586e75", "host": "#6c71c4", "iface": "#268bd2", "ok": "#859900", "bad": "#dc322f", "kw": "#b58900", "addr": "#cb4b16", "vlan": "#d33682", "port": "#2aa198", "mac": "#8a6d3b", "speed": "#5b6fd6", "power": "#b0506e"},
    "Plain (No Colors)": {"bg": "#1e1e2e", "fg": "#cdd6f4", "host": None, "iface": None, "ok": None, "bad": None, "kw": None, "addr": None, "vlan": None, "port": None, "mac": None, "speed": None, "power": None},
}
TERM_DEFAULT_PALETTE = "Catppuccin Mocha"
TERM_HL_LEGEND = [("host", "Device"), ("iface", "Interface"), ("port", "Port #"), ("vlan", "VLAN ID"), ("ok", "Up/OK"), ("bad", "Down/Error"),
                  ("kw", "Keyword"), ("addr", "IP"), ("mac", "MAC"), ("speed", "Speed"), ("power", "dBm")]

# Highlight rules, in priority order (first match wins). Inner groups must stay non-capturing.
TERM_HL_RULES = [
    ("addr", r"\b(?:\d{1,3}\.){3}\d{1,3}(?:/\d{1,2})?\b"),
    ("mac", r"\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b|\b(?:[0-9a-f]{4}\.){2}[0-9a-f]{4}\b"),
    # 1000Mbps / 10 Gbps / 100Mb/s, FortiSwitch speed settings (1000full, 10000cr, 1000auto), SFP types (10GBASE-SR)
    ("speed", r"\b\d+(?:\.\d+)?\s?[kmgt]?(?:bps|b/s|bit/s)(?!\w)|\b\d{2,6}(?:half|full|auto|fiber|[cslek]r\d?)\b|\b\d+[mg]?base-?[a-z0-9]+\b"),
    # SFP module readings: -5.547072 dBm, 0.28 mW, 43.515625 C, 3.298500 volts / V
    ("power", r"(?<![\w.-])-?\d+(?:\.\d+)?\s?(?:dBm|mW)\b"
              r"|(?<![\w.-])-?\d+\.\d+\s?C\b"
              r"|(?<![\w.-])\d+(?:\.\d+)?\s?(?:volts?|V)\b"),
    ("bad", r"\b(?:down|disabled?|errors?|fail(?:ed|ure)?|blocking|discarding|time[d ]?out|unreachable|denied|invalid|unknown|not\s+found|inactive|offline|half-duplex|alarm|critical)\b"),
    ("ok", r"\b(?:up|enabled?|full-duplex|full|forwarding|established|active|online|success(?:ful)?|connected|ok|alive)\b"),
    ("iface", r"\b(?:port\d+(?:[./:]\d+)*|internal\d*|mgmt\d*|vlan\d+|wan\d+|lan\d*|dmz\d*|agg\d+|lag\d+|loopback\d*|ssl\.root|sfp\d+|ether\d+"
              r"|(?:gi|te|fa|eth|gigabitethernet|tengigabitethernet|fastethernet)\d+(?:/\d+)+)\b|\b__[\w-]+"),
    ("kw", r"\b[\w-]*(?:vlan|stp|lldp|ospf|bgp|lacp|trunk|dhcp|poe|snmp|power)[\w-]*\b"
           r"|\b(?:arp|mac|gateway|route|neighbor|area|interface|config|edit|set|unset|next|end|get|show|execute|diagnose|system|switch|router|physical-port|priority|cost|speed|duplex|mtu|ntp|dns)\b"),
]

# Number-only highlights, painted on top of the rules above: only the (?P<v>...) span is coloured
_VLAN_LIST = r"\d{1,4}(?:\s*-\s*\d{1,4})?(?:\s*,\s*\d{1,4}(?:\s*-\s*\d{1,4})?)*"
TERM_HL_VALUE_RULES = [
    ("vlan", re.compile(r"\b(?:[\w-]*vlans?(?:-?ids?)?|vid)\b\s*[:=]?\s*(?P<v>" + _VLAN_LIST + r")\b", re.I)),
    ("vlan", re.compile(r"\bvlan(?P<v>\d{1,4})\b", re.I)),
    ("port", re.compile(r"\bport(?P<v>\d+(?:[./:]\d+)*)\b", re.I)),
    ("port", re.compile(r"\b(?:gi|te|fa|eth|gigabitethernet|tengigabitethernet|fastethernet)(?P<v>\d+(?:/\d+)+)\b", re.I)),
    ("port", re.compile(r"\bports?\b\s*[:=]?\s*(?P<v>\d{1,3}(?:\s*[-,]\s*\d{1,3})*)\b", re.I)),
]


def enable_dpi_awareness():
    """Tell Windows we scale ourselves, so text stays crisp on high-DPI/scaled displays.
    Must run before the Tk window is created."""
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)   # Win 8.1+
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()        # Win 7 fallback
    except Exception:
        pass


def compute_window_geometry(screen_w, screen_h, frac=0.9, max_w=1900, max_h=1100, min_w=900, min_h=600):
    """Size the window to the screen instead of a hard-coded 1200x850, and centre it."""
    w = max(min_w, min(int(screen_w * frac), max_w, screen_w))
    h = max(min_h, min(int(screen_h * frac), max_h, screen_h))
    x = max(0, (screen_w - w) // 2)
    y = max(0, (screen_h - h) // 3)      # slightly above centre looks better
    return f"{w}x{h}+{x}+{y}"


def build_terminal_highlight_regex(hostname=""):
    # Prompt at line start (e.g. "Site-A-Access-Switch (vlan) #") plus the device name anywhere
    host = r"^[\w.\-]+~?(?:\s+\([^)]*\))?\s*[#$](?=\s|$)"
    if hostname:
        host += "|" + re.escape(hostname)
    rules = [("host", host)] + TERM_HL_RULES
    return re.compile("|".join(f"(?P<{name}>{pat})" for name, pat in rules), re.I)

class FortiSwitchGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("FortiSwitch Operations Console")
        # Size to the actual screen and match its DPI, instead of a fixed 1200x850
        self.root.geometry(compute_window_geometry(root.winfo_screenwidth(), root.winfo_screenheight()))
        self.root.minsize(900, 600)
        try:
            dpi = root.winfo_fpixels('1i')
            if dpi > 0:
                self.root.tk.call('tk', 'scaling', max(1.0, min(dpi / 72.0, 2.5)))
        except Exception:
            pass
        
        # Configure overall window theme
        self.root.configure(bg=BG_MAIN)
        self.ui_scale = self.load_ui_scale()
        self.setup_styles()
        # Ctrl +/- zooms the interface, Ctrl+0 resets it
        for seq in ("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"):
            self.root.bind_all(seq, lambda e: self.bump_ui_scale(+1))
        for seq in ("<Control-minus>", "<Control-KP_Subtract>"):
            self.root.bind_all(seq, lambda e: self.bump_ui_scale(-1))
        self.root.bind_all("<Control-Key-0>", lambda e: self.set_ui_scale(1.0))
        
        # Data State
        self.db_path = get_base_path("switch_data.db")
        self.devices = []
        self.displayed_devices = []
        if not hasattr(self, 'tree_open_state'):
            self.tree_open_state = {}
        self.all_sfp_records = []
        self.all_sfp_power_records = []
        self.zoom_factor = 1.0
        self.terminal_sessions = {}
        self.init_sqlite_db()
        
        # Main Layout: Left (Devices), Right (Tabbed notebook & Persistent Console)
        main_paned = ttk.Panedwindow(root, orient=tk.HORIZONTAL)
        main_paned.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        self.main_paned = main_paned
        # Give the device list a usable share of the window once sizes are known;
        # the user can still drag the sash afterwards.
        self.root.after(120, self._set_initial_sash)
        
        # --- Left Panel: Device List ---
        left_frame = tk.Frame(main_paned, bg=BG_MAIN)
        main_paned.add(left_frame, weight=1)
        
        title_row = tk.Frame(left_frame, bg=BG_MAIN)
        title_row.pack(fill=tk.X, pady=5)
        dev_label = tk.Label(title_row, text="Network Switches", font=(FONT_FAMILY, 12, "bold"), fg=ACCENT_BLUE, bg=BG_MAIN)
        dev_label.pack(side=tk.LEFT, anchor="w")

        # UI zoom: shrink/grow the whole interface (also Ctrl +/-, Ctrl+0 to reset)
        zoom_box = tk.Frame(title_row, bg=BG_MAIN)
        zoom_box.pack(side=tk.RIGHT)
        btn_zoom_out = tk.Button(zoom_box, text="−", command=lambda: self.bump_ui_scale(-1),
                                 font=(FONT_FAMILY, 9, "bold"), bg="#313244", fg=FG_MAIN,
                                 activebackground="#45475a", activeforeground=ACCENT_BLUE,
                                 bd=0, width=2, cursor="hand2")
        btn_zoom_out.pack(side=tk.LEFT, padx=1)
        self.lbl_ui_scale = tk.Label(zoom_box, text=f"{int(self.ui_scale * 100)}%", font=(FONT_FAMILY, 8),
                                     fg=FG_MUTED, bg=BG_MAIN, width=5)
        self.lbl_ui_scale.pack(side=tk.LEFT)
        btn_zoom_in = tk.Button(zoom_box, text="+", command=lambda: self.bump_ui_scale(+1),
                                font=(FONT_FAMILY, 9, "bold"), bg="#313244", fg=FG_MAIN,
                                activebackground="#45475a", activeforeground=ACCENT_BLUE,
                                bd=0, width=2, cursor="hand2")
        btn_zoom_in.pack(side=tk.LEFT, padx=1)
        
        # Search / Filter Bar
        search_frame = tk.Frame(left_frame, bg=BG_MAIN)
        search_frame.pack(fill=tk.X, pady=(0, 5))
        
        lbl_search = tk.Label(search_frame, text="Filter:", font=(FONT_FAMILY, 9, "bold"), fg=FG_MUTED, bg=BG_MAIN)
        lbl_search.pack(side=tk.LEFT, padx=(2, 5))
        
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", self.filter_devices)
        self.entry_search = tk.Entry(search_frame, textvariable=self.search_var, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10))
        self.entry_search.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self._search_placeholder = "Quick connect..."
        self.entry_search.bind("<FocusIn>", self._search_clear_placeholder)
        self.entry_search.bind("<FocusOut>", self._search_show_placeholder)
        self._search_show_placeholder()
        
        # Filter Dropdowns
        filter_options_frame = tk.Frame(left_frame, bg=BG_MAIN)
        filter_options_frame.pack(fill=tk.X, pady=(0, 5))
        
        lbl_type = tk.Label(filter_options_frame, text="Type:", font=(FONT_FAMILY, 9), fg=FG_MUTED, bg=BG_MAIN)
        lbl_type.pack(side=tk.LEFT, padx=(2, 2))
        self.cb_filter_type = ttk.Combobox(filter_options_frame, width=12, state="readonly")
        self.cb_filter_type.pack(side=tk.LEFT, padx=(0, 5))
        self.cb_filter_type.bind("<<ComboboxSelected>>", self.filter_devices)
        
        lbl_group = tk.Label(filter_options_frame, text="Grp:", font=(FONT_FAMILY, 9), fg=FG_MUTED, bg=BG_MAIN)
        lbl_group.pack(side=tk.LEFT, padx=(2, 2))
        self.cb_filter_group = ttk.Combobox(filter_options_frame, width=12, state="readonly")
        self.cb_filter_group.pack(side=tk.LEFT, padx=(0, 5))
        self.cb_filter_group.bind("<<ComboboxSelected>>", self.filter_devices)
        
        # Scrollable listbox
        list_container = tk.Frame(left_frame, bg=BG_MAIN)
        list_container.pack(fill=tk.BOTH, expand=True)
        
        self.device_listbox = ttk.Treeview(list_container, selectmode="extended", show="tree", style="Treeview")
        # Let the name column grow with the pane so long "host (ip) - model" rows aren't clipped
        self.device_listbox.column("#0", width=260, minwidth=140, stretch=True)
        self.device_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.device_listbox.bind("<Button-3>", self.on_treeview_right_click)
        self.device_listbox.bind("<<TreeviewOpen>>", lambda e: self.tree_open_state.update({self.device_listbox.focus(): True}))
        self.device_listbox.bind("<<TreeviewClose>>", lambda e: self.tree_open_state.update({self.device_listbox.focus(): False}))
        self.device_listbox.bind("<Control-a>", self.select_all_devices)
        # MobaXterm-style: double-click a session to open its terminal
        self.device_listbox.bind("<Double-Button-1>", self.on_device_double_click)
        
        # Drag and Drop bindings
        self.device_listbox.bind("<ButtonPress-1>", self.on_treeview_drag_start)
        self.device_listbox.bind("<B1-Motion>", self.on_treeview_drag_motion)
        self.device_listbox.bind("<ButtonRelease-1>", self.on_treeview_drag_release)

        sb = tk.Scrollbar(list_container, orient=tk.VERTICAL, command=self.device_listbox.yview)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.device_listbox.config(yscrollcommand=sb.set)
        
        btn_frame = tk.Frame(left_frame, bg=BG_MAIN)
        btn_frame.pack(fill=tk.X, pady=(5, 0))
        
        self.btn_select_all = ttk.Button(btn_frame, text="Select All", command=self.select_all, style="Modern.TButton")
        self.btn_select_all.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 2))
        
        self.btn_deselect_all = ttk.Button(btn_frame, text="Clear", command=self.deselect_all, style="Modern.TButton")
        self.btn_deselect_all.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(2, 0))
        
        add_remove_frame = tk.Frame(left_frame, bg=BG_MAIN)
        add_remove_frame.pack(fill=tk.X, pady=(5, 0))
        
        self.btn_add_device = ttk.Button(add_remove_frame, text="+ Add Device", command=self.show_add_device_dialog, style="Modern.TButton")
        self.btn_add_device.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 2))
        
        self.btn_remove_device = ttk.Button(add_remove_frame, text="- Remove Device", command=self.remove_selected_devices, style="Modern.TButton")
        self.btn_remove_device.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(2, 0))
        
        self.btn_assign_group = ttk.Button(left_frame, text="Assign Group to Selected", command=self.show_assign_group_dialog, style="Modern.TButton")
        self.btn_assign_group.pack(fill=tk.X, pady=(5, 0))
        
        self.btn_detect_devices = ttk.Button(left_frame, text="Auto-Detect Subnet Switches", command=self.run_auto_detect_subnet_devices, style="Action.TButton")
        self.btn_detect_devices.pack(fill=tk.X, pady=(5, 0))
        
        self.btn_fetch_prtg = ttk.Button(left_frame, text="Fetch from PRTG", command=self.run_fetch_prtg_devices, style="Action.TButton")
        self.btn_fetch_prtg.pack(fill=tk.X, pady=(5, 0))
        
        self.btn_fetch_solarwinds = ttk.Button(left_frame, text="Fetch from SolarWinds", command=self.run_fetch_solarwinds_devices, style="Action.TButton")
        self.btn_fetch_solarwinds.pack(fill=tk.X, pady=(5, 0))
        
        self.btn_export_serial = ttk.Button(left_frame, text="Export IP & Serial Inventory", command=self.run_export_serial_inventory, style="Modern.TButton")
        self.btn_export_serial.pack(fill=tk.X, pady=(5, 0))
                # Global Credentials Section
        self.credentials_list = []
        cred_frame = tk.Frame(left_frame, bg=BG_MAIN)
        cred_frame.pack(fill=tk.X, pady=(15, 0))

        lbl_cred_title = tk.Label(cred_frame, text="Global Credentials", font=(FONT_FAMILY, 9, "bold"), fg=ACCENT_BLUE, bg=BG_MAIN, anchor="w")
        lbl_cred_title.pack(fill=tk.X, pady=(0, 2))

        cred_inner = tk.Frame(cred_frame, bg=BG_MAIN)
        cred_inner.pack(fill=tk.X)

        self.cred_combo = ttk.Combobox(cred_inner, state="readonly", width=15)
        self.cred_combo.grid(row=0, column=0, columnspan=2, sticky="ew", pady=2)
        self.selected_cred_index = 0
        self.cred_combo.bind("<<ComboboxSelected>>", self.on_global_credential_selected)
        
        self.btn_add_cred = ttk.Button(cred_inner, text="Add Credential", command=self.add_credential_dialog, style="Modern.TButton")
        self.btn_add_cred.grid(row=1, column=0, sticky="ew", pady=2, padx=(0,2))
        self.btn_remove_cred = ttk.Button(cred_inner, text="Remove", command=self.remove_credential, style="Modern.TButton")
        self.btn_remove_cred.grid(row=1, column=1, sticky="ew", pady=2)
        
        cred_inner.columnconfigure(0, weight=1)
        cred_inner.columnconfigure(1, weight=1)
        
        class DummyEntry:
            def __init__(self, key, parent): self.key = key; self.parent = parent
            def get(self):
                if not getattr(self.parent, 'credentials_list', []): return "admin" if self.key == "user" else ""
                idx = self.parent.cred_combo.current()
                if idx < 0: idx = 0
                return self.parent.credentials_list[idx][self.key]
            def delete(self, *args): pass
            def insert(self, *args): pass
            
        self.entry_user = DummyEntry("user", self)
        self.entry_pass = DummyEntry("pass", self)
        
        # Database Section
        db_frame = tk.Frame(left_frame, bg=BG_MAIN)
        db_frame.pack(fill=tk.X, pady=(15, 0))
        
        self.lbl_active_db = tk.Label(db_frame, text="Active DB: switch_data.db", font=(FONT_FAMILY, 9, "bold"), fg=FG_MUTED, bg=BG_MAIN, anchor="w")
        self.lbl_active_db.pack(fill=tk.X, pady=(0, 2))
        
        self.btn_change_db = ttk.Button(db_frame, text="Change Database File", command=self.change_database_file, style="Action.TButton")
        self.btn_change_db.pack(fill=tk.X)
        
        self.btn_locate_mac = ttk.Button(db_frame, text="Locate MAC Address", command=self.show_mac_search_dialog, style="Modern.TButton")
        self.btn_locate_mac.pack(fill=tk.X, pady=(5, 0))
        
        # --- Right Panel: Operations & Logs ---
        right_frame = tk.Frame(main_paned, bg=BG_MAIN)
        main_paned.add(right_frame, weight=3)
        
        # Dashboard Stats Panel
        self.setup_stats_panel(right_frame)
        
        # Vertical PanedWindow: Notebook (top, resizable) | Console (bottom, resizable)
        right_paned = ttk.Panedwindow(right_frame, orient=tk.VERTICAL)
        right_paned.pack(fill=tk.BOTH, expand=True)
        
        # Tab Notebook (top pane — gets more space)
        self.notebook = ttk.Notebook(right_paned, style="Modern.TNotebook")
        right_paned.add(self.notebook, weight=4)
        
        # Console Frame (bottom pane — smaller default, draggable)
        console_frame = tk.Frame(right_paned, bg=BG_CARD, highlightthickness=1, highlightbackground="#313244")
        right_paned.add(console_frame, weight=1)
        
        console_title_bar = tk.Frame(console_frame, bg="#313244", height=30)
        console_title_bar.pack(fill=tk.X)
        
        console_lbl = tk.Label(console_title_bar, text="System Log Console", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#313244")
        console_lbl.pack(side=tk.LEFT, padx=10)
        
        btn_clear = tk.Button(console_title_bar, text="Clear Console", command=self.clear_console,
                              bg="#45475a", fg=FG_MAIN, activebackground=ACCENT_BLUE, activeforeground=BG_MAIN,
                              bd=0, font=(FONT_FAMILY, 8, "bold"), cursor="hand2", padx=10)
        btn_clear.pack(side=tk.RIGHT, padx=5, pady=2)
        
        self.console = scrolledtext.ScrolledText(console_frame, wrap=tk.WORD, font=("Consolas", 10), bg=BG_TEXT, fg=FG_MAIN, insertbackground=FG_MAIN, bd=0)
        self.console.pack(fill=tk.BOTH, expand=True)
        
        # Console colored tags config
        self.console.tag_config("success", foreground=ACCENT_GREEN)
        self.console.tag_config("warning", foreground="#FFB86C")
        self.console.tag_config("error", foreground=ACCENT_RED)
        self.console.tag_config("header", foreground="#8BE9FD")
        self.console.tag_config("command", foreground="#BD93F9")
        
        # Thread Queue setup
        self.log_queue = queue.Queue()
        self.root.after(100, self.process_queue)
        
        self.setup_sfp_tab()
        self.setup_diag_tab()
        self.setup_fixes_tab()
        self.setup_ping_tab()
        self.setup_troubleshoot_tab()
        self.setup_vlan_tab()
        self.setup_ospf_tab()
        self.setup_db_tab()
        self.setup_network_mind_tab()
        self.setup_network_map_tab()
        self.setup_live_map_tab()
        self.setup_secure_terminal_tab()
        
        self.load_devices()
        self.load_credentials()
        self.update_terminal_dropdown()
        self.bind_global_mousewheel()
        
        self.log("System Initialized successfully. Choose a tab and operation above.\n")

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')

        # Everything below is derived from the UI scale so +/- resizes the whole app.
        # Base padding is deliberately tighter than before: the buttons were too tall.
        s = getattr(self, "ui_scale", 1.0)
        def sz(n):
            return max(6, int(round(n * s)))
        def pad(n):
            return max(1, int(round(n * s)))

        # Notebook Style
        style.configure("Modern.TNotebook", background=BG_MAIN, borderwidth=0)
        style.configure("Modern.TNotebook.Tab", background=BG_CARD, foreground=FG_MUTED, font=(FONT_FAMILY, sz(9), "bold"), borderwidth=0, padding=[pad(10), pad(4)])
        style.map("Modern.TNotebook.Tab", background=[("selected", BG_CARD), ("active", "#313244")], foreground=[("selected", ACCENT_BLUE)])

        # Button Style
        style.configure("Modern.TButton", background="#313244", foreground=FG_MAIN, font=(FONT_FAMILY, sz(8), "bold"), borderwidth=0, relief="flat", padding=pad(4))
        style.map("Modern.TButton", background=[("active", "#45475a")], foreground=[("active", ACCENT_BLUE)])

        style.configure("Action.TButton", background="#45475a", foreground=ACCENT_BLUE, font=(FONT_FAMILY, sz(9), "bold"), borderwidth=0, relief="flat", padding=pad(5))
        style.map("Action.TButton", background=[("active", ACCENT_BLUE)], foreground=[("active", BG_MAIN)])

        # Treeview / Table Style
        style.configure("Treeview", background=BG_CARD, fieldbackground=BG_CARD, foreground=FG_MAIN, borderwidth=0, font=(FONT_FAMILY, sz(9)), rowheight=pad(23))
        style.configure("Treeview.Heading", background="#313244", foreground=FG_MAIN, font=(FONT_FAMILY, sz(9), "bold"), borderwidth=0, padding=pad(4))
        style.map("Treeview", background=[("selected", ACCENT_BLUE)], foreground=[("selected", BG_MAIN)])

    # ---- UI scale (the +/- zoom for the whole interface) ----
    UI_SCALE_MIN, UI_SCALE_MAX, UI_SCALE_STEP = 0.6, 1.8, 0.1

    def clamp_ui_scale(self, value):
        try:
            value = float(value)
        except (TypeError, ValueError):
            return 1.0
        return round(max(self.UI_SCALE_MIN, min(self.UI_SCALE_MAX, value)), 2)

    def load_ui_scale(self):
        import json
        try:
            with open(get_base_path("fortiswitch_term_settings.json"), encoding="utf-8") as f:
                return self.clamp_ui_scale(json.load(f).get("ui_scale", 1.0))
        except Exception:
            return 1.0

    def save_ui_scale(self):
        import json
        path = get_base_path("fortiswitch_term_settings.json")
        data = {}
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            pass
        data["ui_scale"] = self.ui_scale
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    def term_font_size(self):
        return max(7, int(round(11 * getattr(self, "ui_scale", 1.0))))

    def _rescale_widget_fonts(self, widget):
        # Remember each widget's original point size once, then resize from that base
        from tkinter import font as tkfont
        if not hasattr(self, "_ui_base_fonts"):
            self._ui_base_fonts = {}
        key = str(widget)
        try:
            spec = widget.cget("font")
        except Exception:
            spec = None
        if spec:
            base = self._ui_base_fonts.get(key)
            if base is None:
                try:
                    actual = tkfont.Font(root=self.root, font=spec).actual()
                    base = (actual["family"], abs(int(actual["size"])),
                            "bold" if actual.get("weight") == "bold" else "",
                            "italic" if actual.get("slant") == "italic" else "")
                    self._ui_base_fonts[key] = base
                except Exception:
                    base = None
            if base:
                family, size, bold, italic = base
                styles = [x for x in (bold, italic) if x]
                try:
                    widget.config(font=(family, max(6, int(round(size * self.ui_scale))), *styles))
                except Exception:
                    pass
        for child in widget.winfo_children():
            self._rescale_widget_fonts(child)

    def set_ui_scale(self, value):
        self.ui_scale = self.clamp_ui_scale(value)
        self.setup_styles()
        self._rescale_widget_fonts(self.root)
        for session in getattr(self, "terminal_sessions", {}).values():
            try:
                self.apply_terminal_palette(session['text_widget'])
            except Exception:
                pass
        if hasattr(self, "lbl_ui_scale") and self.lbl_ui_scale.winfo_exists():
            self.lbl_ui_scale.config(text=f"{int(self.ui_scale * 100)}%")
        self.save_ui_scale()

    def bump_ui_scale(self, direction):
        self.set_ui_scale(getattr(self, "ui_scale", 1.0) + direction * self.UI_SCALE_STEP)

    # --- TAB SETUP ---
    def setup_sfp_tab(self):
        tab = tk.Frame(self.notebook, bg=BG_CARD)
        self.notebook.add(tab, text=" SFP Inventory ")
        
        # SFP Operation Row
        top_row = tk.Frame(tab, bg=BG_CARD)
        top_row.pack(fill=tk.X, pady=(10, 10), padx=15)
        
        btn_scan = ttk.Button(top_row, text="Scan Connected SFPs", style="Action.TButton", command=self.run_sfp_inventory)
        btn_scan.pack(side=tk.LEFT)
        
        btn_power = ttk.Button(top_row, text="Scan Optical Power (DDM)", style="Action.TButton", command=self.run_sfp_power_check)
        btn_power.pack(side=tk.LEFT, padx=(10, 0))
        
        lbl_hint = tk.Label(top_row, text="Select switches on the left to inventory modules.", font=(FONT_FAMILY, 9, "italic"), fg=FG_MUTED, bg=BG_CARD)
        lbl_hint.pack(side=tk.LEFT, padx=15)
        
        # Filter & Export Row
        filter_row = tk.Frame(tab, bg=BG_CARD)
        filter_row.pack(fill=tk.X, pady=(0, 10), padx=15)
        
        lbl_filter = tk.Label(filter_row, text="Filter Results:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg=BG_CARD)
        lbl_filter.pack(side=tk.LEFT)
        
        self.sfp_filter_var = tk.StringVar()
        self.sfp_filter_var.trace_add("write", self.apply_sfp_filter)
        self.entry_filter = tk.Entry(filter_row, textvariable=self.sfp_filter_var, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10), width=30)
        self.entry_filter.pack(side=tk.LEFT, padx=10)
        
        btn_export = ttk.Button(filter_row, text="Export to CSV", style="Modern.TButton", command=self.export_sfp_csv)
        btn_export.pack(side=tk.RIGHT)
        
        # Splitting Tab into Main Table and Type Summary
        paned = ttk.Panedwindow(tab, orient=tk.VERTICAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=15, pady=(0, 15))
        
        # SFP Table
        table_frame = tk.Frame(paned, bg=BG_CARD)
        paned.add(table_frame, weight=3)
        
        lbl_table = tk.Label(table_frame, text="Active Modules Detail (Click headers to sort)", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg=BG_CARD)
        lbl_table.pack(anchor="w", pady=(0, 5))
        
        columns = ("device", "port", "state", "type", "speed", "transceiver", "vendor", "part")
        self.sfp_table, _ = self.create_treeview_with_scrollbars(table_frame, columns)
        self.sfp_table.heading("device", text="Switch Name", command=lambda: self.sort_treeview(self.sfp_table, "device", False))
        self.sfp_table.heading("port", text="Port", command=lambda: self.sort_treeview(self.sfp_table, "port", False))
        self.sfp_table.heading("state", text="State", command=lambda: self.sort_treeview(self.sfp_table, "state", False))
        self.sfp_table.heading("type", text="SFP Type", command=lambda: self.sort_treeview(self.sfp_table, "type", False))
        self.sfp_table.heading("speed", text="Speed (1G/10G)", command=lambda: self.sort_treeview(self.sfp_table, "speed", False))
        self.sfp_table.heading("transceiver", text="Transceiver", command=lambda: self.sort_treeview(self.sfp_table, "transceiver", False))
        self.sfp_table.heading("vendor", text="Vendor", command=lambda: self.sort_treeview(self.sfp_table, "vendor", False))
        self.sfp_table.heading("part", text="Part Number", command=lambda: self.sort_treeview(self.sfp_table, "part", False))
        
        for col in columns:
            self.sfp_table.column(col, width=110, anchor="center")
        
        # Summary Frame (Aggregate Counts)
        summary_frame = tk.Frame(paned, bg=BG_CARD)
        paned.add(summary_frame, weight=2)
        
        lbl_summary = tk.Label(summary_frame, text="SFP Type Summary / Breakdown (Click headers to sort)", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg=BG_CARD)
        lbl_summary.pack(anchor="w", pady=(10, 5))
        
        sum_cols = ("type", "model", "count")
        self.sfp_summary_table, _ = self.create_treeview_with_scrollbars(summary_frame, sum_cols)
        self.sfp_summary_table.heading("type", text="Module Type", command=lambda: self.sort_treeview(self.sfp_summary_table, "type", False))
        self.sfp_summary_table.heading("model", text="Transceiver Type / Model", command=lambda: self.sort_treeview(self.sfp_summary_table, "model", False))
        self.sfp_summary_table.heading("count", text="Total Connected", command=lambda: self.sort_treeview(self.sfp_summary_table, "count", False))
        self.sfp_summary_table.column("type", width=200, anchor="center")
        self.sfp_summary_table.column("model", width=300, anchor="center")
        self.sfp_summary_table.column("count", width=150, anchor="center")

        # Optical Power (DDM) Frame - one row per lane, so a QSFP shows all 4
        power_frame = tk.Frame(paned, bg=BG_CARD)
        paned.add(power_frame, weight=3)

        power_head = tk.Frame(power_frame, bg=BG_CARD)
        power_head.pack(fill=tk.X, pady=(10, 5))

        lbl_power = tk.Label(power_head, text="Optical Power / DDM (QSFP modules are listed per lane)", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg=BG_CARD)
        lbl_power.pack(side=tk.LEFT)

        self.sfp_power_filter_var = tk.StringVar()
        self.sfp_power_filter_var.trace_add("write", self.apply_sfp_power_filter)
        self.entry_power_filter = tk.Entry(power_head, textvariable=self.sfp_power_filter_var, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10), width=25)
        self.entry_power_filter.pack(side=tk.LEFT, padx=10)

        tk.Label(power_head, text="Status Filter:", font=(FONT_FAMILY, 9, "bold"), fg=FG_MUTED, bg=BG_CARD).pack(side=tk.LEFT)
        self.sfp_power_status_var = tk.StringVar(value="ALL")
        self.sfp_power_status_var.trace_add("write", self.apply_sfp_power_filter)
        self.cb_power_status = ttk.Combobox(power_head, textvariable=self.sfp_power_status_var, values=["ALL", "OK", "ISSUES"], state="readonly", width=10)
        self.cb_power_status.pack(side=tk.LEFT, padx=5)

        self.lbl_power_summary = tk.Label(power_head, text="Total: 0 | OK: 0 | Issues: 0", font=(FONT_FAMILY, 9, "bold"), fg=ACCENT_BLUE, bg=BG_CARD)
        self.lbl_power_summary.pack(side=tk.LEFT, padx=20)

        btn_power_export = ttk.Button(power_head, text="Export Power CSV", style="Modern.TButton", command=self.export_sfp_power_csv)
        btn_power_export.pack(side=tk.RIGHT)

        power_cols = ("device", "port", "module", "desc", "lane", "temp", "voltage", "bias", "tx", "rx", "status", "part")
        self.sfp_power_table, _ = self.create_treeview_with_scrollbars(power_frame, power_cols)
        power_headings = [
            ("device", "Switch Name", 130), ("port", "Port", 70), ("module", "Module Type", 130),
            ("desc", "Description", 180),
            ("lane", "Lane", 60), ("temp", "Temp (C)", 80), ("voltage", "Voltage (V)", 90),
            ("bias", "Tx Bias (mA)", 95), ("tx", "Tx Power (dBm)", 110), ("rx", "Rx Power (dBm)", 110),
            ("status", "Status", 150), ("part", "Part Number", 140),
        ]
        for col, title, width in power_headings:
            self.sfp_power_table.heading(col, text=title, command=lambda c=col: self.sort_treeview(self.sfp_power_table, c, False))
            self.sfp_power_table.column(col, width=width, anchor="center")

        self.sfp_power_table.tag_configure("ddm_ok", foreground=ACCENT_GREEN)
        self.sfp_power_table.tag_configure("ddm_warn", foreground=ACCENT_YELLOW)
        self.sfp_power_table.tag_configure("ddm_alarm", foreground=ACCENT_RED)
        self.sfp_power_table.tag_configure("ddm_none", foreground=FG_MUTED)

    def setup_diag_tab(self):
        tab = self.create_scrollable_tab(" Diagnostics ")
        
        lbl_title = tk.Label(tab, text="Switch Troubleshooting & Diagnostics", font=(FONT_FAMILY, 12, "bold"), fg=FG_MAIN, bg=BG_CARD)
        lbl_title.pack(anchor="w", pady=(0, 15))
        
        card = tk.Frame(tab, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        card.pack(fill=tk.X, ipadx=15, ipady=15)
        
        lbl_desc = tk.Label(card, text="Perform direct health queries on the selected switches.", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg="#2d2d3f")
        lbl_desc.pack(anchor="w", pady=(0, 15))
        
        # Side-by-side diagnostic buttons
        btn_sys_diag = ttk.Button(card, text="Run System Diagnostics (DNS / NTP / Status)", style="Action.TButton", command=lambda: self.run_operation("diag"))
        btn_sys_diag.pack(side=tk.LEFT, padx=10, fill=tk.X, expand=True)
        
        btn_port_diag = ttk.Button(card, text="Run Port Diagnostics (Uplink Ports 49-54)", style="Action.TButton", command=lambda: self.run_operation("port_diag"))
        btn_port_diag.pack(side=tk.LEFT, padx=10, fill=tk.X, expand=True)
        
        btn_vrrp = ttk.Button(card, text="Check VRRP Status", style="Action.TButton", command=lambda: self.run_operation("check_vrrp"))
        btn_vrrp.pack(side=tk.LEFT, padx=10, fill=tk.X, expand=True)

        btn_stp_vlan = ttk.Button(card, text="Diagnose STP VLAN List", style="Action.TButton", command=lambda: self.run_operation("stp_vlan_list"))
        btn_stp_vlan.pack(side=tk.LEFT, padx=10, fill=tk.X, expand=True)

    def setup_fixes_tab(self):
        tab = self.create_scrollable_tab(" Config & Quick Fixes ")
        
        lbl_title = tk.Label(tab, text="Remote Actions & Configurations", font=(FONT_FAMILY, 12, "bold"), fg=FG_MAIN, bg=BG_CARD)
        lbl_title.pack(anchor="w", pady=(0, 15))
        
        # Grid of cards/sections
        grid_frame = tk.Frame(tab, bg=BG_CARD)
        grid_frame.pack(fill=tk.BOTH, expand=True)
        
        # Card 1: NTP & Timezone Fix
        c1 = tk.Frame(grid_frame, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        c1.pack(fill=tk.X, pady=5, ipadx=15, ipady=15)
        lbl_c1_title = tk.Label(c1, text="Fix NTP & Timezone Configuration", font=(FONT_FAMILY, 10, "bold"), fg=ACCENT_BLUE, bg="#2d2d3f")
        lbl_c1_title.pack(anchor="w")
        lbl_c1_desc = tk.Label(c1, text="Overwrites switch NTP settings with pool.ntp.org, sets Timezone to +3 Baghdad (37), and enables 10m sync interval.", font=(FONT_FAMILY, 9), fg=FG_MUTED, bg="#2d2d3f")
        lbl_c1_desc.pack(anchor="w", pady=5)
        btn_ntp = ttk.Button(c1, text="Apply NTP Sync & Timezone Fix (+3 Baghdad)", style="Action.TButton", command=lambda: self.run_operation("fix_ntp"))
        btn_ntp.pack(anchor="w", pady=(5, 0))
        
        # Card 2: Flan Cloud Configuration
        c2 = tk.Frame(grid_frame, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        c2.pack(fill=tk.X, pady=5, ipadx=15, ipady=15)
        lbl_c2_title = tk.Label(c2, text="Configure FortiLAN Cloud", font=(FONT_FAMILY, 10, "bold"), fg=ACCENT_GREEN, bg="#2d2d3f")
        lbl_c2_title.pack(anchor="w")
        lbl_c2_desc = tk.Label(c2, text="Enables the status configuration for Flan Cloud system standard connection.", font=(FONT_FAMILY, 9), fg=FG_MUTED, bg="#2d2d3f")
        lbl_c2_desc.pack(anchor="w", pady=5)
        btn_cloud = ttk.Button(c2, text="Enable FortiLAN Cloud", style="Action.TButton", command=lambda: self.run_operation("fix_cloud"))
        btn_cloud.pack(anchor="w", pady=(5, 0))
        
        # Card 3: Cloud Connection Check
        c3 = tk.Frame(grid_frame, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        c3.pack(fill=tk.X, pady=5, ipadx=15, ipady=15)
        lbl_c3_title = tk.Label(c3, text="Verify Cloud Manager Status", font=(FONT_FAMILY, 10, "bold"), fg=ACCENT_BLUE, bg="#2d2d3f")
        lbl_c3_title.pack(anchor="w")
        lbl_c3_desc = tk.Label(c3, text="Traces switch cloud registration details and pulls real-time connection debugger logs.", font=(FONT_FAMILY, 9), fg=FG_MUTED, bg="#2d2d3f")
        lbl_c3_desc.pack(anchor="w", pady=5)
        btn_trace = ttk.Button(c3, text="Run 15s Cloud Connection Debug", style="Action.TButton", command=lambda: self.run_operation("flan_check"))
        btn_trace.pack(anchor="w", pady=(5, 0))
        
        # Card 4: LLDP Port Auto-Description
        c4 = tk.Frame(grid_frame, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        c4.pack(fill=tk.X, pady=5, ipadx=15, ipady=15)
        lbl_c4_title = tk.Label(c4, text="LLDP Port Auto-Description", font=(FONT_FAMILY, 10, "bold"), fg=ACCENT_GREEN, bg="#2d2d3f")
        lbl_c4_title.pack(anchor="w")
        lbl_c4_desc = tk.Label(c4, text="Queries LLDP neighbors from selected switches to automatically generate and apply descriptions to connected ports.", font=(FONT_FAMILY, 9), fg=FG_MUTED, bg="#2d2d3f")
        lbl_c4_desc.pack(anchor="w", pady=5)
        btn_lldp = ttk.Button(c4, text="Scan & Configure LLDP Descriptions", style="Action.TButton", command=self.run_lldp_auto_description)
        btn_lldp.pack(anchor="w", pady=(5, 0))
        
        # Card 4b: Admin user provisioning
        c4b = tk.Frame(grid_frame, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        c4b.pack(fill=tk.X, pady=5, ipadx=15, ipady=15)
        lbl_c4b_title = tk.Label(c4b, text="Add Admin Credential to Switches", font=(FONT_FAMILY, 10, "bold"), fg=ACCENT_YELLOW, bg="#2d2d3f")
        lbl_c4b_title.pack(anchor="w")
        lbl_c4b_desc = tk.Label(c4b, text="Creates (or updates) a local admin account on the selected switches with a chosen access profile and optional trusted host, then verifies it by logging in with the new credential.", font=(FONT_FAMILY, 9), fg=FG_MUTED, bg="#2d2d3f", wraplength=900, justify="left")
        lbl_c4b_desc.pack(anchor="w", pady=5)
        btn_adduser = ttk.Button(c4b, text="Add / Update Admin User", style="Action.TButton", command=self.show_add_admin_user_dialog)
        btn_adduser.pack(anchor="w", pady=(5, 0))

        # Card 5: STP & Layer 3 Loop Audit & Solve
        c5 = tk.Frame(grid_frame, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        c5.pack(fill=tk.X, pady=5, ipadx=15, ipady=15)
        lbl_c5_title = tk.Label(c5, text="STP & Layer 3 Loop Audit & Solve", font=(FONT_FAMILY, 10, "bold"), fg=ACCENT_BLUE, bg="#2d2d3f")
        lbl_c5_title.pack(anchor="w")
        lbl_c5_desc = tk.Label(c5, text="Checks selected switches for L2 STP loop vulnerabilities and L3 routing loops (circular OSPF/routing tables) and resolves STP settings.", font=(FONT_FAMILY, 9), fg=FG_MUTED, bg="#2d2d3f")
        lbl_c5_desc.pack(anchor="w", pady=5)
        
        btn_frame = tk.Frame(c5, bg="#2d2d3f")
        btn_frame.pack(anchor="w", pady=(5, 0))
        
        btn_solve = ttk.Button(btn_frame, text="Audit & Solve L2/L3 Loops", style="Action.TButton", command=self.show_loop_solve_dialog)
        btn_solve.pack(side=tk.LEFT, padx=(0, 10))
        
        btn_diag = ttk.Button(btn_frame, text="Show Topology Diagram", style="Modern.TButton", command=self.show_topology_diagram_window)
        btn_diag.pack(side=tk.LEFT)

        # Card 6: SecureCRT Session Generator
        c6 = tk.Frame(grid_frame, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        c6.pack(fill=tk.X, pady=5, ipadx=15, ipady=15)
        lbl_c6_title = tk.Label(c6, text="SecureCRT Session Manager", font=(FONT_FAMILY, 10, "bold"), fg=ACCENT_GREEN, bg="#2d2d3f")
        lbl_c6_title.pack(anchor="w")
        lbl_c6_desc = tk.Label(c6, text="Clears old saved SecureCRT sessions and regenerates new SSH2 sessions with username 'admin', cleared password, and disabled keyboard-interactive auth.", font=(FONT_FAMILY, 9), fg=FG_MUTED, bg="#2d2d3f")
        lbl_c6_desc.pack(anchor="w", pady=5)
        btn_crt = ttk.Button(c6, text="Rebuild SecureCRT Sessions", style="Action.TButton", command=self.update_securecrt_sessions)
        btn_crt.pack(anchor="w", pady=(5, 0))

    
        # Card 7: Excel Port Mapping Push
        c7 = tk.Frame(grid_frame, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        c7.pack(fill=tk.X, pady=5, ipadx=15, ipady=15)
        lbl_c7_title = tk.Label(c7, text="Push Port Descriptions from Excel", font=(FONT_FAMILY, 10, "bold"), fg=ACCENT_BLUE, bg="#2d2d3f")
        lbl_c7_title.pack(anchor="w")
        lbl_c7_desc = tk.Label(c7, text="Reads Port Mapping2.xlsx and securely pushes destination device & port descriptions to switches via SSH.", font=(FONT_FAMILY, 9), fg=FG_MUTED, bg="#2d2d3f")
        lbl_c7_desc.pack(anchor="w", pady=5)
        btn_excel = ttk.Button(c7, text="Select Excel & Push Descriptions", style="Action.TButton", command=self.open_excel_mapping_dialog)
        btn_excel.pack(anchor="w", pady=(5, 0))

        # Card 8: Device Credentials Manager
        c8 = tk.Frame(grid_frame, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        c8.pack(fill=tk.X, pady=5, ipadx=15, ipady=15)
        lbl_c8_title = tk.Label(c8, text="Device Credentials Manager", font=(FONT_FAMILY, 10, "bold"), fg=ACCENT_GREEN, bg="#2d2d3f")
        lbl_c8_title.pack(anchor="w")
        lbl_c8_desc = tk.Label(c8, text="Add a new admin user to selected devices, verify access, and optionally remove old credentials.", font=(FONT_FAMILY, 9), fg=FG_MUTED, bg="#2d2d3f")
        lbl_c8_desc.pack(anchor="w", pady=5)
        btn_cred_mgr = ttk.Button(c8, text="Manage Device Credentials", style="Action.TButton", command=self.show_device_credentials_manager)
        btn_cred_mgr.pack(anchor="w", pady=(5, 0))

        # Card 9: SNMP Community Fix
        c9 = tk.Frame(grid_frame, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        c9.pack(fill=tk.X, pady=5, ipadx=15, ipady=15)
        lbl_c9_title = tk.Label(c9, text="Fix SNMP Community Configuration", font=(FONT_FAMILY, 10, "bold"), fg=ACCENT_BLUE, bg="#2d2d3f")
        lbl_c9_title.pack(anchor="w")
        lbl_c9_desc = tk.Label(c9, text=f"Configures SNMP community {CONFIG['snmp_community']} with hosts {', '.join(CONFIG['snmp_hosts'])} and enables SNMP events.", font=(FONT_FAMILY, 9), fg=FG_MUTED, bg="#2d2d3f")
        lbl_c9_desc.pack(anchor="w", pady=5)
        btn_snmp = ttk.Button(c9, text="Apply SNMP Fix", style="Action.TButton", command=lambda: self.run_operation("fix_snmp"))
        btn_snmp.pack(anchor="w", pady=(5, 0))

    def update_securecrt_sessions(self):
        sessions_dir = CONFIG["securecrt_sessions_dir"]
        default_ini_path = os.path.join(sessions_dir, "Default.ini")

        if not os.path.exists(default_ini_path):
            messagebox.showerror("Error", f"SecureCRT Default.ini template not found at:\n{default_ini_path}")
            return

        try:
            with open(default_ini_path, "r", encoding="utf-8", errors="ignore") as f:
                template_lines = f.readlines()
        except Exception as e:
            messagebox.showerror("Error", f"Failed to read Default.ini:\n{e}")
            return

        if not hasattr(self, "devices") or not self.devices:
            messagebox.showwarning("Warning", "No devices found to generate sessions for. Make sure fortigate_devices.csv is loaded.")
            return

        if not messagebox.askyesno("Confirm Update", "This will clear your existing SecureCRT session configurations and regenerate them. Do you want to proceed?"):
            return

        removed_count = 0
        for filename in os.listdir(sessions_dir):
            if filename.lower() in ["default.ini", "__folderdata__.ini"]:
                continue
            file_path = os.path.join(sessions_dir, filename)
            if os.path.isfile(file_path):
                try:
                    os.remove(file_path)
                    removed_count += 1
                except Exception as e:
                    self.log(f"[WARNING] Error removing old session {filename}: {e}\n")
                    
        self.log(f"[INFO] Cleared {removed_count} old SecureCRT session files.\n")

        created_count = 0
        for ip, host in self.devices:
            new_lines = []
            for line in template_lines:
                if line.startswith('S:"Hostname"='):
                    new_lines.append(f'S:"Hostname"={ip}\n')
                elif line.startswith('S:"Username"='):
                    new_lines.append('S:"Username"=admin\n')
                elif line.startswith('S:"Password"='):
                    new_lines.append('S:"Password"=\n')
                elif line.startswith('S:"Password V2"='):
                    new_lines.append('S:"Password V2"=\n')
                elif line.startswith('S:"Monitor Password V2"='):
                    new_lines.append('S:"Monitor Password V2"=\n')
                elif line.startswith('S:"SCP Shell Password V2"='):
                    new_lines.append('S:"SCP Shell Password V2"=\n')
                elif line.startswith('D:"Session Password Saved"='):
                    new_lines.append('D:"Session Password Saved"=00000000\n')
                elif line.startswith('S:"SSH2 Authentications V2"='):
                    new_lines.append('S:"SSH2 Authentications V2"=password,publickey\n')
                else:
                    new_lines.append(line)
                    
            session_file_name = f"{host}.ini"
            for c in ['/', '\\', ':', '*', '?', '"', '<', '>', '|']:
                session_file_name = session_file_name.replace(c, "_")
                
            session_file_path = os.path.join(sessions_dir, session_file_name)
            try:
                with open(session_file_path, "w", encoding="utf-8") as f:
                    f.writelines(new_lines)
                created_count += 1
            except Exception as e:
                self.log(f"[ERROR] Error creating session for {host}: {e}\n")
                
        self.log(f"[SUCCESS] Rebuilt {created_count} SecureCRT sessions with keyboard-interactive auth disabled!\n")
        messagebox.showinfo("Success", f"Successfully cleared old sessions and generated {created_count} new sessions in SecureCRT config folder!")

    def show_device_credentials_manager(self):
        devices = self.get_selected_devices()
        if not devices:
            return
            
        dlg = tk.Toplevel(self.root)
        dlg.title("Device Credentials Manager (Multi-User)")
        dlg.geometry("450x450")
        dlg.configure(bg=BG_CARD)
        dlg.grab_set()
        
        lbl_info = tk.Label(dlg, text=f"Target: {len(devices)} selected switches", font=(FONT_FAMILY, 10, "bold"), fg=ACCENT_BLUE, bg=BG_CARD)
        lbl_info.pack(pady=10)
        
        tk.Label(dlg, text="New Admin Users (Format -> username,password)\nEnter one user per line:", justify=tk.LEFT, font=(FONT_FAMILY, 9), fg=FG_MAIN, bg=BG_CARD).pack(anchor="w", padx=20)
        
        text_new_users = scrolledtext.ScrolledText(dlg, font=(FONT_FAMILY, 10), bg=BG_TEXT, fg=FG_MAIN, insertbackground=FG_MAIN, height=6, width=40)
        text_new_users.pack(fill=tk.BOTH, expand=True, padx=20, pady=5)
        # Default placeholder example
        text_new_users.insert(tk.END, "admin1,Pass123!\nadmin2,Pass456!")
        
        tk.Label(dlg, text="Old Username to Remove (Optional):", font=(FONT_FAMILY, 9), fg=FG_MAIN, bg=BG_CARD).pack(anchor="w", padx=20, pady=(10,0))
        entry_old_user = tk.Entry(dlg, font=(FONT_FAMILY, 10), bg=BG_TEXT, fg=FG_MAIN, insertbackground=FG_MAIN)
        entry_old_user.pack(fill=tk.X, padx=20, pady=5)
        
        tk.Label(dlg, text="Note: Old user will ONLY be deleted if we successfully\nconnect using ALL the newly created credentials.", justify=tk.LEFT, font=(FONT_FAMILY, 8, "italic"), fg=FG_MUTED, bg=BG_CARD).pack(anchor="w", padx=20)
        
        def on_execute():
            raw_users = text_new_users.get(1.0, tk.END).strip().split('\n')
            old_user = entry_old_user.get().strip()
            
            new_users = []
            for line in raw_users:
                line = line.strip()
                if not line: continue
                if ',' not in line:
                    messagebox.showerror("Error", f"Invalid format in line: '{line}'.\nMust be 'username,password'.", parent=dlg)
                    return
                u, p = line.split(',', 1)
                u, p = u.strip(), p.strip()
                if not u or not p:
                    messagebox.showerror("Error", f"Empty username or password in line: '{line}'.", parent=dlg)
                    return
                if u == old_user:
                    messagebox.showerror("Error", f"Old username cannot be one of the new usernames ('{u}').", parent=dlg)
                    return
                new_users.append((u, p))
                
            if not new_users:
                messagebox.showerror("Error", "You must provide at least one new user.", parent=dlg)
                return
                
            confirm_msg = f"This will add {len(new_users)} user(s) to {len(devices)} devices."
            if old_user:
                confirm_msg += f"\nAnd REMOVE user '{old_user}' after verifying access."
            confirm_msg += "\n\nAre you sure?"
            
            if messagebox.askyesno("Confirm Credentials Update", confirm_msg, parent=dlg):
                dlg.destroy()
                threading.Thread(target=self.run_device_credentials_manager_thread, args=(devices, new_users, old_user), daemon=True).start()
                
        btn_execute = ttk.Button(dlg, text="Execute Credential Update", style="Action.TButton", command=on_execute)
        btn_execute.pack(fill=tk.X, padx=20, pady=15)
        
    def run_device_credentials_manager_thread(self, devices, new_users, old_user):
        self.log(f"=== Starting Device Credentials Manager for {len(devices)} devices ===\n")
        success_count = 0
        added_to_global = 0
        
        for ip, host in devices:
            self.log(f"[{host} - {ip}] Step 1: Connecting to create {len(new_users)} new user(s)...\n")
            try:
                ssh, shell = self.get_ssh_shell(ip)
                
                # Add all new users
                for u, p in new_users:
                    cmd_add = f"config system admin\nedit {u}\nset password {p}\nset accprofile super_admin\nnext\nend\n"
                    self.read_until_prompt(shell, cmd_add)
                ssh.close()
                self.log(f"[{host} - {ip}] Users created. Verifying access for all...\n")
                
                # Step 2: Verify Access for ALL newly created users
                time.sleep(2)
                all_verified = True
                
                for u, p in new_users:
                    try:
                        test_ssh = paramiko.SSHClient()
                        test_ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
                        if hasattr(paramiko.Transport, '_preferred_pubkeys'):
                            keys = list(paramiko.Transport._preferred_pubkeys)
                            if 'ssh-rsa' not in keys: keys.append('ssh-rsa')
                            if 'ssh-dss' not in keys: keys.append('ssh-dss')
                            paramiko.Transport._preferred_pubkeys = tuple(keys)
                            
                        test_ssh.connect(ip, username=u, password=p, timeout=10, look_for_keys=False, allow_agent=False)
                        test_shell = test_ssh.invoke_shell()
                        time.sleep(1)
                        if test_shell.recv_ready():
                            test_shell.recv(65535)
                        test_shell.send('\n')
                        time.sleep(1)
                        if test_shell.recv_ready():
                            test_shell.recv(65535)
                            
                        self.log(f"[{host} - {ip}]  -> Verified user '{u}' successfully.\n")
                        
                        # Only use the LAST successfully connected session to delete the old user
                        if u == new_users[-1][0]:
                            last_test_shell = test_shell
                            last_test_ssh = test_ssh
                        else:
                            test_ssh.close()
                            
                    except Exception as ve:
                        self.log(f"[{host} - {ip}]  -> [FAILED] Could not verify user '{u}': {ve}\n")
                        all_verified = False
                        break
                        
                if all_verified:
                    self.log(f"[{host} - {ip}] [SUCCESS] Successfully authenticated all new credentials!\n")
                    success_count += 1
                    
                    # Step 3: Remove Old User (Using the final verified shell)
                    if old_user:
                        self.log(f"[{host} - {ip}] Step 3: Removing old user '{old_user}'...\n")
                        cmd_remove = f"config system admin\ndelete {old_user}\nend\n"
                        self.read_until_prompt(last_test_shell, cmd_remove)
                        self.log(f"[{host} - {ip}] [SUCCESS] Old user '{old_user}' removed.\n")
                        
                    last_test_ssh.close()
                else:
                    self.log(f"[{host} - {ip}] [WARNING] Verification failed for at least one user. Skipping old user removal.\n")
                    
            except Exception as e:
                self.log(f"[{host} - {ip}] [ERROR] Process failed: {e}\n")
                
        # Add new credentials to global config if any succeeded
        if success_count > 0:
            for u, p in new_users:
                exists = any(c["user"] == u and c["pass"] == p for c in self.credentials_list)
                if not exists:
                    self.credentials_list.append({"user": u, "pass": p})
                    added_to_global += 1
                    
            if added_to_global > 0:
                self.save_credentials()
                self.root.after(0, self.refresh_cred_combo)
                
        self.log(f"=== Completed: Successfully updated credentials on {success_count}/{len(devices)} devices ===\n")
    # --- LOGIC & HELPERS ---
    def add_credential_dialog(self):
        import tkinter.simpledialog as sd
        user = sd.askstring("Add Credential", "Username:")
        if not user: return
        pwd = sd.askstring("Add Credential", "Password:", show='*')
        if not pwd: return
        self.credentials_list.append({"user": user, "pass": pwd})
        self.save_credentials()
        self.refresh_cred_combo()
        self.cred_combo.current(len(self.credentials_list)-1)
        
    def remove_credential(self):
        idx = self.cred_combo.current()
        if idx >= 0 and idx < len(self.credentials_list):
            del self.credentials_list[idx]
            self.save_credentials()
            self.refresh_cred_combo()
            
    def refresh_cred_combo(self):
        if not hasattr(self, 'cred_combo'): return
        vals = [f"{c['user']} (***)" for c in self.credentials_list]
        self.cred_combo.config(values=vals)
        if vals:
            keep = getattr(self, 'selected_cred_index', 0)
            if not isinstance(keep, int) or keep < 0 or keep >= len(vals):
                keep = 0
            self.cred_combo.current(keep)       # don't lose the user's pick on refresh
            self.selected_cred_index = keep
        else:
            self.cred_combo.set("No Credentials")
            self.selected_cred_index = 0
    def save_credentials(self):
        import json
        try:
            with open(get_base_path("fortiswitch_creds.json"), "w", encoding="utf-8") as f:
                json.dump(self.credentials_list, f)
            self.log("[SUCCESS] Saved global credentials.\n")
        except Exception as e:
            self.log(f"[ERROR] Failed to save credentials: {e}\n")

    def load_credentials(self):
        import json
        try:
            with open(get_base_path("fortiswitch_creds.json"), "r", encoding="utf-8") as f:
                creds = json.load(f)
                if isinstance(creds, dict):
                    # Migrate old format
                    self.credentials_list = [creds]
                    self.save_credentials()
                elif isinstance(creds, list):
                    self.credentials_list = creds
            self.refresh_cred_combo()
        except Exception:
            self.credentials_list = [dict(c) for c in CONFIG["default_credentials"]]
            self.refresh_cred_combo()

    def load_devices(self):
        try:
            self.devices = []
            csv_path = get_base_path('fortigate_devices.csv')
            if not os.path.exists(csv_path):      # first run: start with an empty device list
                with open(csv_path, 'w', newline='') as f:
                    csv.writer(f).writerow(["ip", "hostname"])
            with open(csv_path, 'r') as f:
                reader = csv.reader(f)
                next(reader, None)
                for row in reader:
                    if row and len(row) == 2:
                        ip, host = row[0].strip(), row[1].strip()
                        self.devices.append((ip, host))
            self.displayed_devices = list(self.devices)
            self.device_listbox.delete(*self.device_listbox.get_children())
            device_types = {}
            prtg_groups = {}
            all_types = set()
            all_groups = set()
            try:
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()
                try:
                    cursor.execute("SELECT ip, device_type, prtg_group FROM devices")
                except:
                    cursor.execute("SELECT ip, device_type, '' FROM devices")
                for r in cursor.fetchall():
                    if r[1]:
                        device_types[r[0]] = r[1]
                        all_types.add(r[1])
                    if len(r) > 2 and r[2]:
                        prtg_groups[r[0]] = r[2]
                        all_groups.add(r[2])
                conn.close()
            except Exception:
                pass
                
            self.cb_filter_type.config(values=["All"] + sorted(list(all_types)))
            if not self.cb_filter_type.get(): self.cb_filter_type.set("All")
            
            self.cb_filter_group.config(values=["All"] + sorted(list(all_groups)))
            if not self.cb_filter_group.get(): self.cb_filter_group.set("All")
            
            self.device_types_cache = device_types
            self.prtg_groups_cache = prtg_groups
            
            self.filter_devices()
                
            self.update_troubleshoot_dropdowns()
            self.update_vlan_dropdowns()
            self.update_ospf_dropdowns()
            self.update_stats()
            self.sync_devices_to_db()
            self.update_terminal_dropdown()
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load fortigate_devices.csv:\n{e}")

    def remove_selected_devices(self):
        devices_to_remove = self.get_selected_devices()
        if not devices_to_remove:
            return
        names_str = "\n".join([f"- {host} ({ip})" for ip, host in devices_to_remove])
        
        confirm = messagebox.askyesno(
            "Confirm Delete",
            f"Are you sure you want to remove the following device(s) from the workspace configuration and the database?\n\n{names_str}"
        )
        if not confirm:
            return
            
        # Update devices lists
        for dev in devices_to_remove:
            if dev in self.devices:
                self.devices.remove(dev)
                
        self.displayed_devices = list(self.devices)
        
        # Rewrite CSV
        try:
            with open(get_base_path('fortigate_devices.csv'), 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(["IP Address", "Host Name"])
                for ip, host in self.devices:
                    writer.writerow([ip, host])
        except Exception as e:
            messagebox.showerror("Error", f"Failed to update fortigate_devices.csv:\n{e}")
            
        # Remove from SQL Database
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            for ip, host in devices_to_remove:
                cursor.execute("DELETE FROM devices WHERE scan_name=? AND ip=?", ("Current List", ip))
                for table in ["interfaces", "vlans", "trunks", "ospf_interfaces", "ospf_neighbors", "arp", "routes", "mac_table", "vrrp", "lldp_neighbors", "device_backups"]:
                    try:
                        cursor.execute(f"DELETE FROM {table} WHERE scan_name=? AND ip=?", ("Current List", ip))
                    except sqlite3.OperationalError:
                        pass
            try:
                cursor.execute("ALTER TABLE devices ADD COLUMN device_type TEXT")
                conn.commit()
            except:
                pass
            conn.commit()
            conn.close()
        except Exception as e:
            self.log(f"[ERROR] Failed to delete devices from database: {e}\n")
            
        # Update UI components
        self.filter_devices()
            
        self.update_troubleshoot_dropdowns()
        self.update_vlan_dropdowns()
        self.update_ospf_dropdowns()
        self.update_stats()
        self.update_terminal_dropdown()
        self.update_db_scan_dropdown()
        
        self.log(f"[SUCCESS] Removed {len(devices_to_remove)} device(s) from workspace configuration and database.\n")

    def select_all(self):
        for child in self.device_listbox.get_children(): self.device_listbox.selection_add(child)

    def deselect_all(self):
        self.device_listbox.selection_remove(self.device_listbox.selection())

    def clear_console(self):
        self.console.delete(1.0, tk.END)

    def log(self, message):
        self.log_queue.put(message)

    def process_queue(self):
        while not self.log_queue.empty():
            msg = self.log_queue.get()
            
            # Colored syntax highlights for log console
            msg_lower = msg.lower()
            if "[ok]" in msg_lower or "[success]" in msg_lower or "success:" in msg_lower:
                self.console.insert(tk.END, msg, "success")
            elif "[warning]" in msg_lower or "[!]" in msg_lower or "degraded" in msg_lower:
                self.console.insert(tk.END, msg, "warning")
            elif "[error]" in msg_lower or "error:" in msg_lower or "failed" in msg_lower:
                self.console.insert(tk.END, msg, "error")
            elif "running command:" in msg_lower or msg.strip().startswith(">"):
                self.console.insert(tk.END, msg, "command")
            elif msg.startswith("===") or msg.startswith("---") or "starting" in msg_lower or "completed" in msg_lower:
                self.console.insert(tk.END, msg, "header")
            else:
                self.console.insert(tk.END, msg)
                
            self.console.see(tk.END)
        self.root.after(100, self.process_queue)

    def get_selected_devices(self):
        selected_ids = self.device_listbox.selection()
        if not selected_ids:
            messagebox.showwarning("No Selection", "Please select one or more devices on the left pane.")
            return None
        
        devices = []
        for i in selected_ids:
            if i.startswith("dev_"):
                vals = self.device_listbox.item(i, 'values')
                devices.append((vals[0], vals[1]))
        return devices

    # Transient faults worth reconnecting for. A wrong password is NOT transient:
    # retrying it only wastes time and can lock the account out.
    TRANSIENT_SSH_ERRORS = ("socket is closed", "error reading ssh protocol banner",
                            "connection reset", "broken pipe", "no existing session",
                            "channel closed", "server connection dropped")

    def is_transient_ssh_error(self, err):
        msg = str(err).lower()
        if "authentication failed" in msg or "auth failed" in msg:
            return False
        return any(t in msg for t in self.TRANSIENT_SSH_ERRORS)

    def run_commands_with_retry(self, ip, commands, attempts=2, delay=4):
        """Connect, run each command, and reconnect once if the switch drops us.
        Slow core switches accept the login then close the channel under load."""
        last_error = None
        for attempt in range(1, attempts + 1):
            ssh = shell = None
            try:
                ssh, shell = self.get_ssh_shell(ip)
                return [self.collect_shell_output(shell, cmd) for cmd in commands]
            except Exception as e:
                last_error = e
                if attempt < attempts and self.is_transient_ssh_error(e):
                    self.log(f"  [INFO] {ip}: {e} - reconnecting (attempt {attempt + 1} of {attempts})...\n")
                else:
                    raise
            finally:
                for closable in (shell, ssh):
                    try:
                        if closable is not None:
                            closable.close()
                    except Exception:
                        pass
            time.sleep(delay)
        raise last_error

    def get_ssh_shell(self, ip, username=None, password=None, timeout_val=20):
        creds_to_try = []
        if username and password:
            creds_to_try.append({"user": username, "pass": password})
        
        if hasattr(self, 'credentials_list') and self.credentials_list:
            for c in self.credentials_list:
                if c not in creds_to_try:
                    creds_to_try.append(c)
        else:
            if not creds_to_try:
                creds_to_try.extend(dict(c) for c in CONFIG["default_credentials"])

        # Order matters: FortiSwitch blocks the account after a few failed logins
        # ("Login failure limit has been exceeded"), so put the likeliest first.
        #   1. the credential already proven on THIS device (its "preferred" one)
        #   2. the one selected in the Global Credentials box
        #   3. everything else, in list order
        def same(a, b):
            return a.get("user") == b.get("user") and a.get("pass") == b.get("pass")

        preferred = []
        cached = self.get_cached_credential(ip)
        if cached:
            preferred.append(cached)
        selected = self.get_selected_global_credential()
        if selected and not any(same(selected, p) for p in preferred):
            preferred.append(selected)
        if preferred:
            creds_to_try = preferred + [c for c in creds_to_try
                                        if not any(same(c, p) for p in preferred)]

        last_exception = None
        for cred in creds_to_try:
            try:
                # Monkey-patch paramiko to allow legacy algorithms for older FortiSwitches
                if hasattr(paramiko.Transport, '_preferred_pubkeys'):
                    keys = list(paramiko.Transport._preferred_pubkeys)
                    if 'ssh-rsa' not in keys: keys.append('ssh-rsa')
                    if 'ssh-dss' not in keys: keys.append('ssh-dss')
                    paramiko.Transport._preferred_pubkeys = tuple(keys)
                    
                ssh = paramiko.SSHClient()
                ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
                ssh.connect(ip, username=cred["user"], password=cred["pass"], timeout=timeout_val, look_for_keys=False, allow_agent=False)
                shell = ssh.invoke_shell()
                import time
                time.sleep(2)
                if shell.recv_ready():
                    shell.recv(65535)
                shell.send('\n')
                time.sleep(1)
                if shell.recv_ready():
                    shell.recv(65535)
                self.save_cached_credential(ip, cred)
                return ssh, shell
            except paramiko.ssh_exception.AuthenticationException as e:
                if hasattr(self, 'log'): self.log(f"  [WARNING] Auth failed for {cred['user']} on {ip}. Trying next...")
                last_exception = e
                import time
                time.sleep(3.5)
            except paramiko.ssh_exception.SSHException as e:
                # A dropped handshake is not a credential problem: some switches refuse
                # connections outright after a couple of bad logins (brute-force lockout).
                # Trying the rest of the list only digs the hole deeper.
                msg = str(e).lower()
                if "banner" in msg or "forcibly closed" in msg or "reset" in msg:
                    if hasattr(self, 'log'):
                        self.log(f"  [WARNING] {ip} is refusing SSH connections ({e}). "
                                 f"Not trying more credentials - the device may be rate-limiting logins.\n")
                    last_exception = e
                    break
                if hasattr(self, 'log'): self.log(f"  [WARNING] SSH connection dropped for {cred['user']} on {ip} ({e}). Retrying with next cred in 3s...")
                last_exception = e
                import time
                time.sleep(3.5)
            except Exception as e:
                last_exception = e
                break
                
        raise Exception(f"Failed to connect to {ip}: {last_exception}")

    def _cred_cache_path(self):
        return get_base_path("fortiswitch_device_creds.json")

    # ---- Admin user provisioning (FortiSwitch 'config system admin') ----
    @staticmethod
    def forti_escape(value):
        """Quote-safe text for a FortiOS CLI double-quoted string."""
        return str(value).replace('\\', '\\\\').replace('"', '\\"')

    @staticmethod
    def parse_admin_users(show_output):
        """Parse 'show system admin' -> {name: accprofile}."""
        users, current = {}, None
        for line in show_output.splitlines():
            m = re.match(r'\s*edit "(.+)"\s*$', line)
            if m:
                current = m.group(1)
                users.setdefault(current, "")
                continue
            m = re.match(r'\s*set accprofile "(.+)"\s*$', line)
            if m and current:
                users[current] = m.group(1)
        return users

    @staticmethod
    def parse_access_profiles(show_output):
        """Parse 'show system accprofile' -> [profile names]. super_admin is built in
        and never appears in the config, so it is always offered."""
        profiles = re.findall(r'\s*edit "(.+)"\s*$', show_output, re.M)
        out = ["super_admin"] + [p for p in profiles if p != "super_admin"]
        return out

    def build_admin_user_commands(self, user, password, accprofile="super_admin",
                                  trusthost="", comment="", force_change=False):
        """CLI block that creates or updates one local admin. 'edit' creates the entry
        if it is missing and selects it if it already exists."""
        u, p = self.forti_escape(user), self.forti_escape(password)
        cmds = ["config system admin", f'edit "{u}"',
                f'set accprofile "{self.forti_escape(accprofile)}"',
                f'set password "{p}"']
        if trusthost:
            parts = trusthost.split()
            if len(parts) == 1:                       # accept 10.0.0.0/24 as well as "ip mask"
                if "/" in parts[0]:
                    net, bits = parts[0].split("/", 1)
                    bits = int(bits)
                    mask = ".".join(str((0xffffffff << (32 - bits) >> i) & 0xff) for i in (24, 16, 8, 0))
                    parts = [net, mask]
                else:
                    parts = [parts[0], "255.255.255.255"]
            cmds.append(f"set trusthost1 {parts[0]} {parts[1]}")
        if comment:
            cmds.append(f'set comments "{self.forti_escape(comment)}"')
        # Leave this disabled by default: a forced change drops the account at a
        # "New Password:" prompt and breaks every SSH tool, as seen on the core switches.
        cmds.append(f"set force-password-change {'enable' if force_change else 'disable'}")
        cmds += ["next", "end"]
        return cmds

    def get_selected_global_credential(self):
        """The credential picked in the Global Credentials box. Kept as a plain int so
        worker threads never have to touch a Tk widget."""
        creds = getattr(self, 'credentials_list', None)
        if not creds:
            return None
        idx = getattr(self, 'selected_cred_index', None)
        if idx is None:
            try:
                idx = self.cred_combo.current()
            except Exception:
                idx = 0
        if idx is None or idx < 0 or idx >= len(creds):
            idx = 0
        return creds[idx]

    def on_global_credential_selected(self, event=None):
        try:
            self.selected_cred_index = max(0, self.cred_combo.current())
        except Exception:
            self.selected_cred_index = 0

    def get_cached_credential(self, ip):
        if not hasattr(self, '_cred_cache'):
            import json
            self._cred_cache = {}
            try:
                with open(self._cred_cache_path(), encoding="utf-8") as f:
                    self._cred_cache = json.load(f)
            except Exception:
                pass
        c = self._cred_cache.get(ip)
        if c and c.get("user") and c.get("pass"):
            return {"user": c["user"], "pass": c["pass"]}
        return None

    def save_cached_credential(self, ip, cred):
        if not ip or not cred.get("user"):
            return
        prev = self.get_cached_credential(ip)
        if prev and prev["user"] == cred["user"] and prev["pass"] == cred["pass"]:
            return  # unchanged, nothing to write
        import json
        self._cred_cache[ip] = {"user": cred["user"], "pass": cred["pass"]}
        try:
            with open(self._cred_cache_path(), "w", encoding="utf-8") as f:
                json.dump(self._cred_cache, f, indent=2)
            if hasattr(self, 'log'):
                self.log(f"  [INFO] Saved working credential '{cred['user']}' for {ip}.\n")
        except Exception as e:
            if hasattr(self, 'log'):
                self.log(f"  [WARNING] Could not save credential cache for {ip}: {e}\n")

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

    def run_commands_on_shell(self, shell, cmds, wait_time=1):
        output = ""
        for cmd in cmds:
            self.log(f"  > Running: {cmd}\n")
            shell.send(cmd + '\n')
            time.sleep(wait_time)
            while shell.recv_ready():
                output += shell.recv(65535).decode('utf-8', errors='ignore')
        return output

    # --- OPERATIONS RUNNERS ---
    def run_sfp_inventory(self):
        selected = self.get_selected_devices()
        if not selected:
            return
            
        def worker():
            self.log("="*60 + "\n")
            self.log("STARTING SFP MODULE BREAKDOWN DISCOVERY\n")
            self.log("="*60 + "\n")
            
            # Clear tables
            for row in self.sfp_table.get_children():
                self.sfp_table.delete(row)
            for row in self.sfp_summary_table.get_children():
                self.sfp_summary_table.delete(row)
                
            all_sfps = []
            
            def check_single_sfp(device):
                ip, host = device
                self.log(f"Connecting to {host} ({ip})...\n")
                try:
                    ssh, shell = self.get_ssh_shell(ip)
                    out = self.run_commands_on_shell(shell, ["get switch modules summary"], wait_time=2)
                    ssh.close()
                    
                    switch_sfps = []
                    lines = out.split('\n')
                    for line in lines:
                        parts = line.split()
                        # Output format:
                        # Portname   State    Type      DMI  Transceiver    RX  Vendor           Part Number      Serial Number
                        # port1      ALARM   SFP/SFP+   Y    10G-Base-LR    LOS +Fortinet        FTLX1475D3BCLFTN NFACXZP         
                        if len(parts) >= 8 and parts[0].startswith('port'):
                            port = parts[0]
                            state = parts[1]
                            if state != 'EMPTY':
                                sfp_type = parts[2]
                                transceiver = parts[4]
                                vendor = parts[6] if len(parts) > 6 else "N/A"
                                part_num = parts[7] if len(parts) > 7 else "N/A"
                                
                                # Determine speed (10G vs 1G vs 40G)
                                speed = "1G"
                                t_upper = transceiver.upper()
                                if "10G" in t_upper:
                                    speed = "10G"
                                elif "40G" in t_upper:
                                    speed = "40G"
                                elif "100G" in t_upper:
                                    speed = "100G"
                                elif "25G" in t_upper:
                                    speed = "25G"
                                elif "1G" in t_upper or "1000" in t_upper or "GE" in t_upper:
                                    speed = "1G"
                                else:
                                    if "FTLX" in part_num.upper():
                                        speed = "10G"
                                    elif "FTLF" in part_num.upper():
                                        speed = "1G"
                                        
                                switch_sfps.append((host, port, state, sfp_type, speed, transceiver, vendor, part_num))
                    return host, ip, switch_sfps, None
                except Exception as e:
                    return host, ip, [], str(e)

            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
                futures = [executor.submit(check_single_sfp, dev) for dev in selected]
                for future in concurrent.futures.as_completed(futures):
                    host, ip, sfps, err = future.result()
                    if err:
                        self.log(f"[{host} ({ip})] Connection Failed: {err}\n")
                    else:
                        self.log(f"[{host} ({ip})] Found {len(sfps)} connected SFPs\n")
                        all_sfps.extend(sfps)
                        for sfp in sfps:
                            self.sfp_table.insert("", tk.END, values=sfp)
                            
            # Clear filter text variable when starting new scan
            self.sfp_filter_var.set("")
            self.all_sfp_records = all_sfps
            
            # Process breakdowns
            type_counter = Counter()
            transceiver_counter = Counter()
            
            for sfp in all_sfps:
                # sfp = (host, port, state, sfp_type, speed, transceiver, vendor, part_num)
                type_counter[sfp[3]] += 1
                transceiver_counter[(sfp[3], sfp[4], sfp[5])] += 1
                
            # Populate summary table
            for (s_type, speed, transceiver), count in sorted(transceiver_counter.items()):
                self.sfp_summary_table.insert("", tk.END, values=(s_type, f"{transceiver} ({speed})", count))
                
            self.log("\n" + "-"*40 + "\n")
            self.log("SFP INVENTORY COMPLETED.\n")
            for s_type, count in type_counter.items():
                self.log(f"  Total {s_type} modules: {count}\n")
            self.log(f"Total overall connected SFPs across selected switches: {len(all_sfps)}\n")
            self.log("-"*40 + "\n\n")

        threading.Thread(target=worker, daemon=True).start()

    # --- SFP / QSFP OPTICAL POWER (DDM) ---

    def parse_sfp_module_details(self, output):
        """
        Parse 'get switch modules details' (or 'get switch modules detail <port>')
        into one record per populated port, including the DDM optical readings.

        FortiSwitch prints the diagnostic block in one of two orientations
        depending on model / firmware, so both are handled here:

          A) lane-major - a header naming the columns, then one row per reading
                                Temperature Voltage Tx Bias Tx Power Rx Power
                Current Value       35.7      3.291    6.804   -2.339   -2.688
                Channel 1           38.6      3.284    7.104   -1.234   -2.345

          B) metric-major - one row per metric, one column per lane
                Tx Power (dBm)     -1.23    -1.34    -1.45    -1.56
                Rx Power (dBm)     -2.10    -2.20    -2.31    -2.05

        A single-lane module (SFP / SFP+) comes back with one lane; a QSFP /
        QSFP+ / QSFP28 comes back with every lane (channel) it reports.
        """
        num_re = re.compile(r'[-+]?\d+(?:\.\d+)?')
        port_re = re.compile(r'^(?:interface\s+)?(port\d+(?:\.\d+)?)\s*:?$', re.I)
        kv_re = re.compile(r'^([A-Za-z][\w \./()\-]*?)\s*:\s*(.*\S)\s*$')
        lane_re = re.compile(r'^(?:channel|lane|ch)\s*[-#]?\s*(\d+)\b\s*:?\s*(.*)$', re.I)
        cur_re = re.compile(r'^(?:current\s*values?|current|values?|readings?)\b\s*:?\s*(.*)$', re.I)
        sec_re = re.compile(r'^(alarm|warning|warn)\s*thresholds?\b', re.I)
        thr_re = re.compile(r'^(?:(alarm|warning|warn)\s+)?(high|low)\b\s*(?:alarm|warning|warn)?\s*:?\s*(.*)$', re.I)
        metric_re = re.compile(
            r'^(temperature|voltage|tx\s*bias|bias(?:\s*current)?|'
            r'tx\s*(?:optical\s*)?power|output\s*power|'
            r'rx\s*(?:optical\s*)?power|input\s*power)\b[^0-9+\-]*(.*)$', re.I)

        header_keys = [
            (re.compile(r'temperature|\btemp\b', re.I), 'temp'),
            (re.compile(r'voltage|\bvcc\b', re.I), 'voltage'),
            (re.compile(r'(?:tx\s*)?bias', re.I), 'bias'),
            (re.compile(r'tx\s*(?:optical\s*)?power|output\s*power', re.I), 'tx_power'),
            (re.compile(r'rx\s*(?:optical\s*)?power|input\s*power', re.I), 'rx_power'),
        ]

        def strip_units(text):
            # Column headers carry their units in brackets - "(dBm)", "(Celsius)".
            return re.sub(r'\([^)]*\)', ' ', text)

        def value_tokens(text):
            """
            Pull the readings out of a value row. A token that mixes letters and
            digits ("Lane1", "Ch2") means the row is really a column header, so
            it is rejected outright rather than read as numbers.
            """
            values = []
            for tok in strip_units(text).split():
                if re.match(r'^[-+]?\d+(?:\.\d+)?$', tok):
                    values.append(float(tok))
                elif re.match(r'^[-+]?inf(?:inity)?$', tok, re.I):
                    values.append(-60.0)          # dark receiver
                elif tok.upper() in ("N/A", "NA", "--"):
                    values.append(None)
                elif re.search(r'\d', tok):
                    return []
            return values

        def metric_key(label):
            low = re.sub(r'\s+', ' ', label.strip().lower())
            if low.startswith('temp'):
                return 'temp'
            if low.startswith('volt') or low == 'vcc':
                return 'voltage'
            if 'bias' in low:
                return 'bias'
            if low.startswith('rx') or low.startswith('input'):
                return 'rx_power'
            return 'tx_power'

        def parse_header(text):
            found = []
            for rx, key in header_keys:
                for m in rx.finditer(text):
                    found.append((m.start(), key))
            if not found:
                return None
            found.sort()
            cols, seen = [], set()
            for _pos, key in found:
                if key not in seen:
                    seen.add(key)
                    cols.append(key)
            return cols

        def map_values(nums, cols):
            # Line up a row of numbers with the metric each one belongs to.
            if cols and len(nums) == len(cols):
                use = cols
            elif len(nums) >= 5:
                use = ['temp', 'voltage', 'bias', 'tx_power', 'rx_power']
            elif len(nums) == 4 and cols and len(cols) >= 4:
                use = cols[:4]
            elif len(nums) == 3:
                use = ['bias', 'tx_power', 'rx_power']
            elif len(nums) == 2:
                use = ['temp', 'voltage']
            elif cols:
                use = cols[:len(nums)]
            else:
                return {}
            return dict(zip(use, nums))

        def new_block(port):
            return {"port": port, "type": "", "vendor": "", "part": "", "serial": "",
                    "temp": None, "voltage": None, "lanes": {},
                    "thresholds": {"alarm": {}, "warning": {}}}

        blocks = []
        cur = None
        cols = None
        section = None

        for raw in output.replace('\r', '').split('\n'):
            line = raw.strip()
            if not line or line.startswith('---') or line.startswith('==='):
                continue

            m_port = port_re.match(line)
            if m_port:
                cur = new_block(m_port.group(1).lower())
                blocks.append(cur)
                cols, section = None, None
                continue

            m_kv = kv_re.match(line)
            if m_kv:
                kv_key = re.sub(r'\s+', ' ', m_kv.group(1).strip().lower()).rstrip('.')
                kv_val = m_kv.group(2).strip()
                # Some firmware names the port as a key instead of a bare header line.
                if kv_key in ("interface", "port", "port name", "portname", "interface name"):
                    if re.match(r'^port\d+', kv_val, re.I):
                        cur = new_block(kv_val.split()[0].lower())
                        blocks.append(cur)
                        cols, section = None, None
                        continue

            if cur is None:
                continue

            m_sec = sec_re.match(line)
            if m_sec and not num_re.search(strip_units(line)):
                section = 'warning' if m_sec.group(1).lower().startswith('warn') else 'alarm'
                continue

            hdr = parse_header(line)
            if hdr and not num_re.search(strip_units(line)):
                cols = hdr
                continue

            # --- per-lane reading: "Channel 2   38.6  3.284  7.104  -1.2  -2.3"
            m_lane = lane_re.match(line)
            if m_lane:
                nums = value_tokens(m_lane.group(2))
                if nums:
                    lane = cur["lanes"].setdefault(int(m_lane.group(1)), {})
                    for key, val in map_values(nums, cols).items():
                        lane.setdefault(key, val)
                    continue

            # --- single reading row: "Current Value   35.7  3.291  6.8  -2.3  -2.6"
            m_cur = cur_re.match(line)
            if m_cur:
                nums = value_tokens(m_cur.group(1))
                if nums:
                    vals = map_values(nums, cols)
                    if vals.get("temp") is not None:
                        cur["temp"] = vals["temp"]
                    if vals.get("voltage") is not None:
                        cur["voltage"] = vals["voltage"]
                    # A row carrying only temperature / voltage belongs to the whole
                    # module - on a QSFP the power is listed per channel below it.
                    if any(vals.get(k) is not None for k in ("bias", "tx_power", "rx_power")):
                        lane = cur["lanes"].setdefault(1, {})
                        for key, val in vals.items():
                            lane.setdefault(key, val)
                    continue

            # --- threshold row: "High   75.000  3.630  11.800  0.999  -3.001"
            m_thr = thr_re.match(line)
            if m_thr and cols:
                nums = value_tokens(m_thr.group(3))
                if nums:
                    sec = (m_thr.group(1) or section or 'alarm').lower()
                    sec = 'warning' if sec.startswith('warn') else 'alarm'
                    bound = m_thr.group(2).lower()
                    for key, val in map_values(nums, cols).items():
                        cur["thresholds"][sec].setdefault(key, {})[bound] = val
                    continue

            # --- metric-major row: "Rx Power (dBm)  -2.10  -2.20  -2.31  -2.05"
            m_met = metric_re.match(line)
            if m_met and not re.search(r'alarm|warn|threshold|high|low', m_met.group(1), re.I):
                nums = value_tokens(m_met.group(2))
                if nums:
                    key = metric_key(m_met.group(1))
                    if len(nums) == 1 and key in ("temp", "voltage"):
                        cur[key] = nums[0]
                    else:
                        for i, val in enumerate(nums):
                            cur["lanes"].setdefault(i + 1, {}).setdefault(key, val)
                    continue

            if m_kv:
                if kv_key in ("vendor name", "vendor", "manufacturer"):
                    cur["vendor"] = kv_val
                elif kv_key in ("part no", "part number", "vendor pn", "vendor part number", "model"):
                    cur["part"] = kv_val
                elif kv_key in ("serial no", "serial number", "vendor sn", "serial"):
                    cur["serial"] = kv_val
                elif kv_key in ("type", "module type", "identifier", "transceiver type",
                                "form factor", "sfp type"):
                    if not cur["type"]:
                        cur["type"] = kv_val

        # Drop blocks with nothing useful in them (echoed commands, empty cages).
        return [b for b in blocks if b["lanes"] or b["part"] or b["vendor"]]

    def is_qsfp_module(self, module_type, lane_count=1):
        """A module is multi-lane if its type says QSFP/QSFP+/QSFP28 or it reported >1 lane."""
        return "QSFP" in (module_type or "").upper() or lane_count > 1

    def evaluate_ddm_status(self, lane, thresholds):
        """
        Grade one lane's optical readings.

        Uses the alarm / warning thresholds the module itself reports when those
        were parsed, otherwise falls back to conservative generic limits.
        Returns (status_text, row_tag).
        """
        rx = lane.get("rx_power")
        tx = lane.get("tx_power")

        if rx is None and tx is None:
            return "NO DATA", "ddm_none"

        # A dark receiver reads as a very large negative number.
        if rx is not None and rx <= -30:
            return "LOS (No Rx)", "ddm_alarm"

        alarm = (thresholds or {}).get("alarm", {})
        warn = (thresholds or {}).get("warning", {})

        def breach(limits, key, value):
            lim = limits.get(key) or {}
            if value is None:
                return None
            if lim.get("high") is not None and value > lim["high"]:
                return "high"
            if lim.get("low") is not None and value < lim["low"]:
                return "low"
            return None

        for key, value, label in (("rx_power", rx, "Rx"), ("tx_power", tx, "Tx")):
            side = breach(alarm, key, value)
            if side:
                return f"ALARM ({label} {side})", "ddm_alarm"

        for key, value, label in (("rx_power", rx, "Rx"), ("tx_power", tx, "Tx")):
            side = breach(warn, key, value)
            if side:
                return f"WARNING ({label} {side})", "ddm_warn"

        if not alarm and not warn:
            # No thresholds reported by the module - generic optical sanity limits.
            if rx is not None and (rx <= -20 or rx >= 1.0):
                return "WARNING (Rx)", "ddm_warn"
            if tx is not None and (tx <= -11 or tx >= 3.0):
                return "WARNING (Tx)", "ddm_warn"

        return "OK", "ddm_ok"

    def run_sfp_power_check(self):
        """Read Tx/Rx optical power (DDM) off every populated cage, per lane for QSFP."""
        selected = self.get_selected_devices()
        if not selected:
            return
        return self._run_optical_power_scan(selected)

    # ---- Optical power: thresholds, parsing, storage ----
    # dBm limits used to flag a link. "High" matters as much as low: an optic driven
    # too hot saturates the far-end receiver and can damage it.
    OPT_RX_HIGH_ALARM, OPT_RX_HIGH_WARN = -3.0, -5.0
    OPT_RX_LOW_WARN, OPT_RX_LOW_ALARM = -18.0, -22.0
    OPT_TX_HIGH_ALARM, OPT_TX_HIGH_WARN = 1.0, -1.0
    OPT_TX_LOW_WARN, OPT_TX_LOW_ALARM = -11.0, -13.0

    def parse_modules_status_blocks(self, out):
        """Parse 'get switch modules status' -> {port: readings}. This is the command
        that actually works on these switches ('modules details' returns nothing)."""
        mods = {}
        for m in re.finditer(r'Port\((\S+?)\)(.*?)(?=Port\(|\Z)', out, re.S):
            port, body = m.group(1), m.group(2)
            if re.search(r'^\s*Empty\s*$', body, re.M):
                continue

            def num(key):
                mm = re.search(rf'^\s*{key}\s+(-?[\d.]+)', body, re.M)
                return float(mm.group(1)) if mm else None

            def flag(key):
                mm = re.search(rf'^\s*{key}\s+(0x[0-9a-fA-F]+)', body, re.M)
                return mm.group(1) if mm else None

            rec = {"temp": num("temperature"), "voltage": num("voltage"), "bias": num("laser_bias"),
                   "tx": num("tx_power"), "rx": num("rx_power"),
                   "alarm_flags": flag("alarm_flags"), "warning_flags": flag("warning_flags")}
            if rec["tx"] is None and rec["rx"] is None and rec["temp"] is None:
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

    def evaluate_optical_power(self, tx, rx, alarm_flags=None, rx_status=""):
        """Return (status text, row tag). Flags both too-high and too-low levels."""
        notes, severity = [], 0          # 0 ok, 1 warn, 2 alarm

        def mark(note, level):
            nonlocal severity
            notes.append(note)
            severity = max(severity, level)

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
            if tx >= self.OPT_TX_HIGH_ALARM:
                mark("Tx HIGH", 2)
            elif tx >= self.OPT_TX_HIGH_WARN:
                mark("Tx high", 1)
            elif tx <= self.OPT_TX_LOW_ALARM:
                mark("Tx LOW", 2)
            elif tx <= self.OPT_TX_LOW_WARN:
                mark("Tx low", 1)
        if alarm_flags and alarm_flags not in ("0x0000", "0x00", "0x0"):
            mark(f"flags {alarm_flags}", 2)
        if rx_status and rx_status.upper() not in ("OK", ""):
            mark(f"RX {rx_status}", 1)

        if tx is None and rx is None:
            return "No DDM data", "ddm_none"
        if not notes:
            return "OK", "ddm_ok"
        return ", ".join(notes), "ddm_alarm" if severity == 2 else "ddm_warn"

    def save_optical_power_rows(self, ip, host, rows):
        """Store one row per switch port so it can be queried later (rx_dbm is REAL)."""
        try:
            conn = sqlite3.connect(self.db_path)
            cur = conn.cursor()
            cur.execute("DELETE FROM sfp_optical_power WHERE ip = ?", (ip,))
            cur.executemany("""
                INSERT OR REPLACE INTO sfp_optical_power
                (ip, host, port_name, lane, module_type, transceiver, vendor, part_number, serial,
                 description, temp_c, voltage_v, bias_ma, tx_dbm, rx_dbm, status, severity, scanned_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, rows)
            conn.commit()
            conn.close()
        except Exception as e:
            self.log(f"  [WARNING] Could not store optical power for {ip}: {e}\n")

    def _run_optical_power_scan(self, selected):

        def worker():
            self.log("=" * 60 + "\n")
            self.log("STARTING SFP / QSFP OPTICAL POWER (DDM) SCAN\n")
            self.log("=" * 60 + "\n")

            for row in self.sfp_power_table.get_children():
                self.sfp_power_table.delete(row)

            all_rows = []

            def fmt(value, digits=2):
                return "N/A" if value is None else f"{value:.{digits}f}"

            def check_single_device(device):
                ip, host = device
                self.log(f"Connecting to {host} ({ip}) for DDM read...\n")
                try:
                    # 'modules status' is the command that actually returns DDM here;
                    # 'summary' adds vendor/part, and physical-port adds descriptions.
                    status_out, summary_out, config_out = self.run_commands_with_retry(
                        ip, ["get switch modules status",
                             "get switch modules summary",
                             "show switch physical-port"])

                    mods = self.parse_modules_status_blocks(status_out)
                    info = self.parse_modules_summary_table(summary_out)
                    descs = self.parse_port_descriptions(config_out)

                    rows, db_rows = [], []
                    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
                    for port in sorted(mods, key=lambda p: int(re.search(r'\d+', p).group()) if re.search(r'\d+', p) else 0):
                        rec = mods[port]
                        meta = info.get(port, {})
                        mod_type = meta.get("type") or "SFP"
                        transceiver = meta.get("transceiver", "")
                        desc = descs.get(port, "")
                        status, tag = self.evaluate_optical_power(
                            rec["tx"], rec["rx"], rec.get("alarm_flags"), meta.get("rx_status", ""))
                        values = (
                            host, port, (f"{mod_type} {transceiver}".strip() or "SFP"), desc or "-", "-",
                            fmt(rec["temp"], 1), fmt(rec["voltage"], 3), fmt(rec["bias"]),
                            fmt(rec["tx"]), fmt(rec["rx"]), status, meta.get("part") or "N/A",
                        )
                        rows.append((values, tag))
                        db_rows.append((ip, host, port, "-", mod_type, transceiver,
                                        meta.get("vendor", ""), meta.get("part", ""), meta.get("serial", ""),
                                        desc, rec["temp"], rec["voltage"], rec["bias"], rec["tx"], rec["rx"],
                                        status, {"ddm_ok": "ok", "ddm_warn": "warn",
                                                 "ddm_alarm": "alarm"}.get(tag, "none"), stamp))
                    if db_rows:
                        self.save_optical_power_rows(ip, host, db_rows)
                    return host, ip, rows, None
                except Exception as e:
                    return host, ip, [], str(e)

            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
                futures = [executor.submit(check_single_device, dev) for dev in selected]
                for future in concurrent.futures.as_completed(futures):
                    host, ip, rows, err = future.result()
                    if err:
                        self.log(f"[{host} ({ip})] Connection Failed: {err}\n")
                        continue

                    ports = {values[1] for values, _tag in rows}
                    self.log(f"[{host} ({ip})] Read {len(rows)} lane(s) across {len(ports)} module(s)\n")
                    for values, tag in rows:
                        all_rows.append((values, tag))
                        self.sfp_power_table.insert("", tk.END, values=values, tags=(tag,))
                        if tag in ("ddm_alarm", "ddm_warn"):
                            self.log(f"  [WARNING] {host} {values[1]} ({values[3]}): "
                                     f"Tx {values[8]} dBm / Rx {values[9]} dBm -> {values[10]}\n")

            self.sfp_power_filter_var.set("")
            self.all_sfp_power_records = all_rows

            bad = [r for r in all_rows if r[1] in ("ddm_alarm", "ddm_warn")]
            self.log("\n" + "-" * 40 + "\n")
            self.log("SFP OPTICAL POWER SCAN COMPLETED.\n")
            self.log(f"Total lanes read: {len(all_rows)}   Degraded/alarming: {len(bad)}\n")
            self.log("-" * 40 + "\n\n")

        threading.Thread(target=worker, daemon=True).start()

    def apply_sfp_power_filter(self, *args):
        query = self.sfp_power_filter_var.get().lower().strip()
        status_filter = getattr(self, "sfp_power_status_var", tk.StringVar(value="ALL")).get()
        
        for row in self.sfp_power_table.get_children():
            self.sfp_power_table.delete(row)
            
        total = ok_count = issues = 0
        for values, tag in self.all_sfp_power_records:
            total += 1
            if tag == "ddm_ok":
                ok_count += 1
            elif tag in ("ddm_warn", "ddm_alarm"):
                issues += 1
                
            if status_filter == "OK" and tag != "ddm_ok":
                continue
            if status_filter == "ISSUES" and tag not in ("ddm_warn", "ddm_alarm"):
                continue
                
            if query and not any(query in str(field).lower() for field in values):
                continue
                
            self.sfp_power_table.insert("", tk.END, values=values, tags=(tag,))
            
        if hasattr(self, "lbl_power_summary"):
            self.lbl_power_summary.config(text=f"Total: {total}  |  OK: {ok_count}  |  Issues: {issues}")

    def export_sfp_power_csv(self):
        if not self.all_sfp_power_records:
            messagebox.showinfo("No Data", "There is no optical power data to export. Please scan first.")
            return

        from tkinter import filedialog
        file_path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            title="Export SFP / QSFP Optical Power"
        )
        if not file_path:
            return

        try:
            with open(file_path, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(["Switch Name", "Port", "Module Type", "Description", "Lane",
                                 "Temp (C)", "Voltage (V)", "Tx Bias (mA)",
                                 "Tx Power (dBm)", "Rx Power (dBm)", "Status", "Part Number"])
                for values, _tag in self.all_sfp_power_records:
                    writer.writerow(values)
            messagebox.showinfo("Export Successful", f"Optical power data successfully exported to:\n{file_path}")
        except Exception as e:
            messagebox.showerror("Export Failed", f"Failed to save CSV file:\n{e}")

    def run_operation(self, op_type):
        selected = self.get_selected_devices()
            
        if not selected:
            return
            
        def worker():
            self.log("="*60 + "\n")
            self.log(f"STARTING PROCESS: {op_type.upper()}\n")
            self.log("="*60 + "\n")
            
            for ip, host in selected:
                self.log(f"\n--- Running operation on {host} ({ip}) ---\n")
                try:
                    ssh, shell = self.get_ssh_shell(ip)
                    
                    if op_type == "diag":
                        cmds = [
                            "get system status",
                            "get system ntp",
                            "get system dns",
                            "execute ping 8.8.8.8",
                            "execute ping fortilan.forticloud.com"
                        ]
                        out = self.run_commands_on_shell(shell, cmds, wait_time=2)
                        self.log(out)
                        
                        # Parsing findings
                        ntp_sync = "synchronized" in out.lower() or "sync: enable" in out.lower()
                        ping_8 = "0% packet loss" in out or "packets received" in out
                        ping_cloud = "fortilan.forticloud.com" in out and ("0% packet loss" in out or "packets received" in out)
                        
                        self.log("\n" + "-"*40 + "\n")
                        self.log(f"DIAGNOSTICS SUMMARY FOR {host} ({ip}):\n")
                        self.log(f"  - NTP Synced: {'YES' if ntp_sync else 'NO (NTP sync not configured or failed)'}\n")
                        self.log(f"  - Google DNS Ping (8.8.8.8): {'SUCCESS' if ping_8 else 'FAILED (No internet reachability)'}\n")
                        self.log(f"  - FortiLAN Cloud Host Ping: {'SUCCESS' if ping_cloud else 'FAILED (DNS resolution or cloud gateway block)'}\n")
                        self.log("-"*40 + "\n")
                        
                    elif op_type == "stp_vlan_list":
                        is_fortigate = "FortiGate" in (getattr(self, 'device_types_cache', {}).get(ip, ""))
                        
                        cmds = [
                            "diagnose stp vlan list",
                            "get switch lldp neighbors-detail" if not is_fortigate else "",
                            "show switch trunk" if not is_fortigate else ""
                        ]
                        cmds = [c for c in cmds if c]
                        
                        out = self.run_commands_on_shell(shell, cmds, wait_time=4)
                        self.log(out)
                        
                        # Parse STP output, Trunks, and LLDP for Live Map
                        port_states = {}
                        current_trunk = None
                        trunk_parsed = {}
                        
                        for line in out.splitlines():
                            line = line.strip()
                            parts = line.split()
                            
                            # STP parser
                            if len(parts) >= 6 and parts[4] in ["ROOT", "DESIGNATED", "ALTERNATE", "BACKUP", "MASTER", "DISABLED"]:
                                port_name = parts[0]
                                role = parts[4]
                                state = parts[5]
                                port_states[port_name] = {"role": role.capitalize(), "state": state.upper()}
                                
                            # Trunk parser
                            if line.startswith("edit \""):
                                current_trunk = line.split('"')[1]
                            elif current_trunk and line.startswith("set members"):
                                members = line.replace("set members", "").replace('"', '').strip().split()
                                for m in members:
                                    trunk_parsed[m.strip()] = current_trunk
                            elif line == "next":
                                current_trunk = None
                                
                        lldp_parsed = [] if is_fortigate else self.parse_lldp_neighbors_detail(out)
                                
                        if not hasattr(self, 'temp_stp_data'):
                            self.temp_stp_data = {}
                        if not hasattr(self, 'temp_lldp_data'):
                            self.temp_lldp_data = []
                        if not hasattr(self, 'temp_trunk_data'):
                            self.temp_trunk_data = {}
                            
                        self.temp_stp_data[host] = port_states
                        self.temp_trunk_data[host] = trunk_parsed
                        
                        for link in lldp_parsed:
                            self.temp_lldp_data.append({
                                "ip": ip,
                                "host": host,
                                "local_port": link["local_port"],
                                "neighbor_host": link["neighbor_host"],
                                "neighbor_port": link["neighbor_port"]
                            })
                        
                        self.log("\n" + "-"*40 + "\n")
                        self.log(f"STP VLAN LIST PARSED FOR {host}:\n")
                        for p, data in port_states.items():
                            self.log(f"  {p}: {data['role']} / {data['state']}\n")
                        self.log(f"  Discovered {len(lldp_parsed)} LLDP links and {len(set(trunk_parsed.values()))} trunks.\n")
                        self.log("-" * 40 + "\n")
                        
                    elif op_type == "port_diag":
                        shell.send("get switch physical-port\n")
                        time.sleep(2)
                        out = ""
                        while shell.recv_ready():
                            out += shell.recv(65535).decode('utf-8', errors='ignore')
                        
                        self.log("--- Uplink Ports Summary (49-54) ---\n")
                        uplinks_status = []
                        for line in out.split('\n'):
                            if any(p in line for p in ['port49', 'port50', 'port51', 'port52', 'port53', 'port54']):
                                self.log(line.strip() + "\n")
                                uplinks_status.append(line.strip())
                                
                        cmds = [
                            "get switch modules summary",
                            "show switch physical-port port49",
                            "show switch physical-port port50",
                            "show switch physical-port port51",
                            "show switch physical-port port52",
                            "show switch physical-port port53",
                            "show switch physical-port port54"
                        ]
                        out = self.run_commands_on_shell(shell, cmds, wait_time=1)
                        self.log(out)
                        
                        # Parse modules summary
                        active_modules = []
                        for line in out.split('\n'):
                            if line.strip().startswith('port') and 'EMPTY' not in line:
                                active_modules.append(line.strip())
                                
                        self.log("\n" + "-"*40 + "\n")
                        self.log(f"PORT DIAGNOSTICS SUMMARY FOR {host} ({ip}):\n")
                        self.log(f"  - Active Uplink Ports Found: {len(uplinks_status)}\n")
                        self.log(f"  - Transceiver Modules Plugged In: {len(active_modules)}\n")
                        for mod in active_modules:
                            self.log(f"    * {mod}\n")
                        self.log("-"*40 + "\n")
                        
                    elif op_type == "fix_ntp":
                        cmds = [
                            "config system global",
                            "set timezone 37",
                            "end",
                            "config system ntp",
                            "config ntpserver",
                            "edit 1",
                            "set server \"pool.ntp.org\"",
                            "next",
                            "edit 2",
                            "set server \"162.159.200.1\"",
                            "next",
                            "end",
                            "set status enable",
                            "set ntpsync enable",
                            "set syncinterval 10",
                            "end",
                            "get system status",
                            "get system ntp"
                        ]
                        out = self.run_commands_on_shell(shell, cmds, wait_time=1)
                        self.log(out)
                        
                        self.log("\n" + "-"*40 + "\n")
                        self.log(f"NTP & TIMEZONE CONFIGURATION UPDATE SUMMARY FOR {host} ({ip}):\n")
                        if "37" in out or "Baghdad" in out:
                            self.log(f"  [SUCCESS] Time Zone set to 37 (GMT+3:00 Baghdad).\n")
                        if "pool.ntp.org" in out or "162.159.200.1" in out:
                            self.log(f"  [SUCCESS] NTP servers configured to pool.ntp.org and 162.159.200.1.\n")
                        else:
                            self.log(f"  [WARNING] NTP configuration command run, but server list check was incomplete.\n")
                        if "ntpsync enable" in out or "ntpsync: enable" in out or "status: enable" in out:
                            self.log(f"  [SUCCESS] NTP sync status enabled with 10-minute sync interval.\n")
                        self.log("-"*40 + "\n")
                        
                    elif op_type == "fix_cloud":
                        cmds = [
                            "config system flan-cloud",
                            "set status enable",
                            "end",
                            "get system flan-cloud",
                            "diagnose fdsm show"
                        ]
                        out = self.run_commands_on_shell(shell, cmds, wait_time=1)
                        self.log(out)
                        
                        self.log("\n" + "-"*40 + "\n")
                        self.log(f"FORTILAN CLOUD UPDATE SUMMARY FOR {host} ({ip}):\n")
                        if "status: enable" in out or "status enable" in out or "enabled" in out.lower():
                            self.log(f"  [SUCCESS] FortiLAN Cloud system status is now ENABLED.\n")
                        else:
                            self.log(f"  [WARNING] FortiLAN Cloud enable command executed, verify manually.\n")
                        self.log("-"*40 + "\n")
                        
                    elif op_type == "fix_snmp":
                        cmds = [
                            "config system snmp community",
                            "edit 1",
                            "set events cpu-high mem-low log-full intf-ip ent-conf-change",
                            "config hosts",
                        ]
                        for n, h in enumerate(CONFIG["snmp_hosts"], 1):
                            cmds += [f"edit {n}", f"set ip {h} 255.255.255.255", "next"]
                        cmds += [
                            "end",
                            f'set name "{CONFIG["snmp_community"]}"',
                            "next",
                            "end",
                            "show system snmp community 1"
                        ]
                        out = self.run_commands_on_shell(shell, cmds, wait_time=1.5)
                        self.log(out)
                        
                        self.log("\n" + "-"*40 + "\n")
                        self.log(f"SNMP CONFIGURATION FIX SUMMARY FOR {host} ({ip}):\n")
                        if CONFIG["snmp_community"] in out:
                            self.log(f"  [SUCCESS] SNMP community 1 configured successfully.\n")
                        else:
                            self.log(f"  [WARNING] SNMP community command executed, verify manually.\n")
                        self.log("-"*40 + "\n")
                        
                    elif op_type == "flan_check":
                        self.log("--- Connection Info ---\n")
                        out = self.run_commands_on_shell(shell, ["get system flan-cloud-mgr connection-info"], wait_time=1.5)
                        self.log(out)
                        
                        self.log("\nEnabling Debug Trace (Running 15 seconds)... \n")
                        shell.send("diagnose debug application flan-mgr -1\n")
                        shell.send("diagnose debug enable\n")
                        time.sleep(15)
                        shell.send("diagnose debug disable\n")
                        shell.send("diagnose debug reset\n")
                        time.sleep(2)
                        
                        debug_out = ""
                        while shell.recv_ready():
                            debug_out += shell.recv(65535).decode('utf-8', errors='ignore')
                        self.log("--- Live Debug Logs ---\n")
                        self.log(debug_out)
                        
                        # Parsing connection state
                        state_match = re.search(r'State:\s+(\S+)', out)
                        state = state_match.group(1) if state_match else "Unknown"
                        
                        self.log("\n" + "-"*40 + "\n")
                        self.log(f"CLOUD CONNECTION DEBUGGER SUMMARY FOR {host} ({ip}):\n")
                        self.log(f"  - Manager State: {state}\n")
                        if "connect" in state.lower() or "running" in state.lower():
                            self.log(f"  - Connection status: Operational/Connecting.\n")
                        else:
                            self.log(f"  - Connection status: Disconnected or inactive.\n")
                        self.log("-"*40 + "\n")
                        
                    elif op_type == "check_vrrp":
                        # 1. VRRP runtime status
                        self.log("--- VRRP Runtime Status ---\n")
                        out_vrrp = self.run_commands_on_shell(shell, ["get router info vrrp"], wait_time=2)
                        self.log(out_vrrp)
                        
                        # 2. VRRP interfaces
                        self.log("\n--- VRRP Interfaces ---\n")
                        out_iface = self.run_commands_on_shell(shell, ["get system interface | grep -i vrrp"], wait_time=2)
                        self.log(out_iface)
                        
                        # 3. OSPF neighbors (VRRP related)
                        self.log("\n--- OSPF Neighbors ---\n")
                        out_ospf = self.run_commands_on_shell(shell, ["get router info ospf neighbor"], wait_time=2)
                        self.log(out_ospf)
                        
                        # 4. Check for disabled VRRP entries
                        self.log("\n--- Checking VRRP Config for Disabled Entries ---\n")
                        # Find all VRRP interface names from the interface output
                        vrrp_iface_names = re.findall(r'==\s*\[\s*([^\]]*vrrp[^\]]*)\s*\]', out_iface, re.IGNORECASE)
                        
                        disabled_entries = []
                        enabled_entries = []
                        for vrrp_iface in vrrp_iface_names:
                            vrrp_iface = vrrp_iface.strip()
                            self.log(f"  Checking interface: {vrrp_iface}\n")
                            out_cfg = self.run_commands_on_shell(shell, [
                                f"show full-configuration system interface {vrrp_iface}"
                            ], wait_time=2)
                            
                            if 'set status disable' in out_cfg:
                                disabled_entries.append(vrrp_iface)
                                self.log(f"    [!!] VRRP DISABLED on {vrrp_iface}\n")
                            else:
                                enabled_entries.append(vrrp_iface)
                                self.log(f"    [OK] VRRP enabled on {vrrp_iface}\n")
                        
                        # Parse VRRP state info
                        vrrp_instances = re.findall(
                            r'Interface:\s+(\S+).*?vrip:\s+(\S+),\s+priority:\s+(\d+),\s+state:\s+(\S+)',
                            out_vrrp, re.DOTALL
                        )
                        
                        # Summary
                        self.log("\n" + "-"*50 + "\n")
                        self.log(f"VRRP STATUS SUMMARY FOR {host} ({ip}):\n")
                        self.log("-"*50 + "\n")
                        
                        if vrrp_instances:
                            for iface, vrip, priority, state in vrrp_instances:
                                state_icon = "[MASTER]" if state == "MASTER" else "[BACKUP]" if state == "BACKUP" else "[" + state + "]"
                                self.log(f"  {state_icon} Interface: {iface}  VR-IP: {vrip}  Priority: {priority}  State: {state}\n")
                        else:
                            self.log(f"  [WARNING] No active VRRP instances found\n")
                        
                        if disabled_entries:
                            self.log(f"\n  [ALERT] DISABLED VRRP entries found on: {', '.join(disabled_entries)}\n")
                            self.log(f"  To fix, run: config system interface > edit <name> > config vrrp > edit <vrid> > set status enable\n")
                        
                        if not vrrp_iface_names:
                            self.log(f"  [INFO] No VRRP interfaces configured on this switch\n")
                        
                        self.log("-"*50 + "\n")
                        
                    ssh.close()
                except Exception as e:
                    self.log(f"Error on {host}: {e}\n")
                    
            if op_type == "stp_vlan_list" and hasattr(self, 'temp_stp_data'):
                self.root.after(0, lambda: self.show_stp_live_map(self.temp_stp_data, getattr(self, 'temp_lldp_data', None), getattr(self, 'temp_trunk_data', None)))
                
                # Cleanup
                if hasattr(self, 'temp_stp_data'): del self.temp_stp_data
                if hasattr(self, 'temp_lldp_data'): del self.temp_lldp_data
                if hasattr(self, 'temp_trunk_data'): del self.temp_trunk_data
                    
            self.log("\n" + "="*60 + "\n")
            self.log("OPERATION COMPLETED\n")
            self.log("="*60 + "\n\n")
            
        threading.Thread(target=worker, daemon=True).start()

    def show_assign_group_dialog(self):
        devices = self.get_selected_devices()
        if not devices:
            messagebox.showwarning("Warning", "Please select at least one device from the list.")
            return
            
        dialog = tk.Toplevel(self.root)
        dialog.title("Assign Group")
        dialog.geometry("400x300")
        dialog.configure(bg=BG_CARD)
        dialog.transient(self.root)
        dialog.grab_set()
        
        lbl_info = tk.Label(dialog, text=f"Assigning group for {len(devices)} device(s)", font=(FONT_FAMILY, 10, "bold"), fg=ACCENT_BLUE, bg=BG_CARD)
        lbl_info.pack(pady=10)
        
        tk.Label(dialog, text="Select Existing Group:", font=(FONT_FAMILY, 9), fg=FG_MAIN, bg=BG_CARD).pack(anchor="w", padx=20, pady=(10,0))
        
        combo_group = ttk.Combobox(dialog, state="readonly", width=35)
        combo_group.pack(padx=20, pady=5)
        existing_groups = []
        if hasattr(self, 'prtg_groups_cache'):
            existing_groups = sorted(list(set(self.prtg_groups_cache.values())))
        combo_group.config(values=existing_groups)
        if existing_groups:
            combo_group.current(0)
            
        tk.Label(dialog, text="OR Create New Group:", font=(FONT_FAMILY, 9), fg=FG_MAIN, bg=BG_CARD).pack(anchor="w", padx=20, pady=(10,0))
        entry_new = tk.Entry(dialog, width=38, bg=BG_TEXT, fg=FG_MAIN, insertbackground=FG_MAIN, font=(FONT_FAMILY, 10))
        entry_new.pack(padx=20, pady=5)
        
        append_var = tk.BooleanVar(value=False)
        chk_append = tk.Checkbutton(dialog, text="Append as sub-group to each device's current group", variable=append_var, bg=BG_CARD, fg=FG_MAIN, selectcolor=BG_CARD, activebackground=BG_CARD, activeforeground=FG_MAIN)
        chk_append.pack(anchor="w", padx=20, pady=5)
        
        def do_assign():
            new_grp = entry_new.get().strip()
            sel_grp = combo_group.get()
            final_group = new_grp if new_grp else sel_grp
            
            if not final_group:
                messagebox.showerror("Error", "Please select or enter a group name.", parent=dialog)
                return
                
            try:
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()
                is_append = append_var.get()
                
                for ip, host in devices:
                    if is_append:
                        cursor.execute("SELECT prtg_group FROM devices WHERE scan_name = ? AND ip = ?", ("Current List", ip))
                        res = cursor.fetchone()
                        curr_group = res[0] if res and res[0] else ""
                        new_assignment = f"{curr_group}/{final_group}" if curr_group else final_group
                        cursor.execute("UPDATE devices SET prtg_group = ? WHERE scan_name = ? AND ip = ?", (new_assignment, "Current List", ip))
                    else:
                        cursor.execute("UPDATE devices SET prtg_group = ? WHERE scan_name = ? AND ip = ?", (final_group, "Current List", ip))
                conn.commit()
                conn.close()
                
                dialog.destroy()
                self.log(f"[SUCCESS] Assigned group '{final_group}' to {len(devices)} device(s).\n")
                self.load_devices() # Refresh list to apply changes
                
            except Exception as e:
                messagebox.showerror("Error", f"Failed to update group: {e}", parent=dialog)
                
        btn_save = ttk.Button(dialog, text="Save Assignment", command=do_assign, style="Action.TButton")
        btn_save.pack(pady=15)

    def show_add_device_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Add Network Device")
        dialog.geometry("350x220")
        dialog.configure(bg=BG_CARD)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        
        lbl_title = tk.Label(dialog, text="Add New Switch", font=(FONT_FAMILY, 12, "bold"), fg=ACCENT_BLUE, bg=BG_CARD)
        lbl_title.pack(pady=10)
        
        form_frame = tk.Frame(dialog, bg=BG_CARD)
        form_frame.pack(padx=20, pady=5, fill=tk.X)
        
        lbl_host = tk.Label(form_frame, text="Host Name:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD)
        lbl_host.grid(row=0, column=0, sticky="w", pady=5)
        entry_host = tk.Entry(form_frame, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10))
        entry_host.grid(row=0, column=1, sticky="ew", padx=(10, 0), pady=5)
        
        lbl_ip = tk.Label(form_frame, text="IP Address:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD)
        lbl_ip.grid(row=1, column=0, sticky="w", pady=5)
        entry_ip = tk.Entry(form_frame, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10))
        entry_ip.grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=5)
        
        form_frame.columnconfigure(1, weight=1)
        
        def save_device():
            host = entry_host.get().strip()
            ip = entry_ip.get().strip()
            
            if not host or not ip:
                messagebox.showwarning("Incomplete Data", "Please fill in both Host Name and IP Address.", parent=dialog)
                return
                
            parts = ip.split('.')
            if len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
                messagebox.showerror("Invalid IP", "Please enter a valid IPv4 address (e.g. 192.168.10.2).", parent=dialog)
                return
                
            try:
                # Read last line first to see if it needs a newline
                needs_newline = False
                try:
                    with open(get_base_path('fortigate_devices.csv'), 'r') as f_read:
                        content = f_read.read()
                        if content and not content.endswith('\n') and not content.endswith('\r'):
                            needs_newline = True
                except Exception:
                    pass
                
                with open(get_base_path('fortigate_devices.csv'), 'a', newline='') as f:
                    if needs_newline:
                        f.write('\n')
                    writer = csv.writer(f)
                    writer.writerow([ip, host])
                
                self.devices.append((ip, host))
                self.search_var.set("") # Clear filter to display all
                self.filter_devices()
                self.update_troubleshoot_dropdowns()
                self.update_vlan_dropdowns()
                self.update_ospf_dropdowns()
                self.update_stats()
                self.sync_devices_to_db()
                self.log(f"Added new device: {host} ({ip}) to list and CSV.\n")
                dialog.destroy()
            except Exception as e:
                messagebox.showerror("Save Error", f"Failed to save device to CSV:\n{e}", parent=dialog)
                
        btn_save = ttk.Button(dialog, text="Save Device", command=save_device, style="Modern.TButton")
        btn_save.pack(pady=15)

    def run_auto_detect_subnet_devices(self):
        # 1. Create a dialog to ask for the subnet and credentials
        dialog = tk.Toplevel(self.root)
        dialog.title("Auto-Detect switches in Subnet")
        dialog.geometry("400x320")
        dialog.configure(bg=BG_CARD)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        
        lbl_title = tk.Label(dialog, text="Auto-Detect Switches", font=(FONT_FAMILY, 12, "bold"), fg=ACCENT_BLUE, bg=BG_CARD)
        lbl_title.pack(pady=10)
        
        form_frame = tk.Frame(dialog, bg=BG_CARD)
        form_frame.pack(padx=25, pady=5, fill=tk.X)
        
        # Determine default subnet from existing devices if possible
        default_subnet = "192.168.10.0/24"
        if self.devices:
            first_ip = self.devices[0][0]
            parts = first_ip.split('.')
            if len(parts) == 4:
                default_subnet = f"{parts[0]}.{parts[1]}.{parts[2]}.0/24"
                
        lbl_subnet = tk.Label(form_frame, text="Subnet / IP Range:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD)
        lbl_subnet.grid(row=0, column=0, sticky="w", pady=8)
        entry_subnet = tk.Entry(form_frame, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10))
        entry_subnet.insert(0, default_subnet)
        entry_subnet.grid(row=0, column=1, sticky="ew", padx=(10, 0), pady=8)
        
        form_frame.columnconfigure(1, weight=1)
        
        def start_scan():
            subnet_str = entry_subnet.get().strip()
            
            if not subnet_str:
                messagebox.showwarning("Incomplete Data", "Please fill in all fields.", parent=dialog)
                return
                
            try:
                # Validate subnet
                if '/' not in subnet_str:
                    if subnet_str.endswith('.0'):
                        subnet_str = subnet_str + '/24'
                    else:
                        subnet_str = subnet_str + '/32'
                net = ipaddress.ip_network(subnet_str, strict=False)
                target_ips = [str(ip) for ip in net.hosts()]
                if not target_ips:
                    target_ips = [str(net.network_address)]
            except Exception as e:
                messagebox.showerror("Invalid Subnet", f"Could not parse subnet address:\n{e}", parent=dialog)
                return
                
            # Close dialog and start scan in background
            dialog.destroy()
            
            self.log("="*60 + "\n")
            self.log(f"STARTING AUTO-DETECTION ON SUBNET: {subnet_str}\n")
            self.log("="*60 + "\n")
            
            self.btn_detect_devices.config(state=tk.DISABLED)
            
            def worker():
                try:
                    current_ips = {ip for ip, host in self.devices}
                    # Filter out already added IPs from target scanning list
                    scan_ips = [ip for ip in target_ips if ip not in current_ips]
                    
                    self.log(f"[INFO] Scanning {len(scan_ips)} potential IP addresses for SSH port 22...\n")
                    
                    # 1. Fast Port 22 Scan in parallel
                    active_ips = []
                    def check_port_22(ip):
                        try:
                            with socket.create_connection((ip, 22), timeout=2.0) as sock:
                                return ip
                        except Exception:
                            return None
                            
                    with concurrent.futures.ThreadPoolExecutor(max_workers=80) as executor:
                        results = executor.map(check_port_22, scan_ips)
                        for res in results:
                            if res:
                                active_ips.append(res)
                                
                    self.log(f"[INFO] Found {len(active_ips)} active host(s) responding to SSH. Probing for switch hostnames using user credentials...\n")
                    
                    if not active_ips:
                        self.log("[INFO] No new active SSH hosts discovered on the subnet.\n")
                        self.root.after(0, lambda: messagebox.showinfo("Scan Complete", "No new active SSH hosts discovered on the subnet."))
                        self.root.after(0, lambda: self.btn_detect_devices.config(state=tk.NORMAL))
                        return
                        
                    # 2. Probe switches via SSH with the user-provided credentials
                    discovered_switches = []
                    def probe_switch(ip):
                        try:
                            ssh, shell = self.get_ssh_shell(ip, timeout_val=10)
                            shell.send("get system status\n")
                            time.sleep(1.5)
                            out = ""
                            while shell.recv_ready():
                                out += shell.recv(65535).decode('utf-8', errors='ignore')
                            ssh.close()
                            
                            hn_match = re.search(r'Hostname:\s+(\S+)', out, re.IGNORECASE)
                            if hn_match:
                                return ip, hn_match.group(1).strip()
                            
                            # Fallback: Extract from the FortiSwitch command prompt (e.g. "SITE-A-CORESW~ #")
                            prompt_match = re.search(r'\n([A-Za-z0-9_.-]+)(?:~)?\s*[#$]', out)
                            if prompt_match:
                                return ip, prompt_match.group(1).strip()
                                
                            self.log(f"[WARNING] {ip} responded to SSH but failed to parse Hostname. Output was: {out.strip()}\n")
                        except Exception as e:
                            self.log(f"[WARNING] Failed to probe {ip} via SSH: {e}\n")
                        return None
                        
                    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
                        probe_results = executor.map(probe_switch, active_ips)
                        for r in probe_results:
                            if r:
                                discovered_switches.append(r)
                                
                    self.log(f"[INFO] Probe completed. Discovered {len(discovered_switches)} new switch device(s).\n")
                    
                    if not discovered_switches:
                        self.log("[INFO] None of the active hosts responded with valid switch credentials.\n")
                        self.root.after(0, lambda: messagebox.showinfo("Scan Complete", "Discovered SSH hosts, but none of them responded to the provided credentials."))
                        self.root.after(0, lambda: self.btn_detect_devices.config(state=tk.NORMAL))
                        return
                        
                    # 3. Prompt user to add discovered switches
                    def prompt_user():
                        sw_list_str = "\n".join([f"- {host} ({ip})" for ip, host in discovered_switches])
                        msg = (
                            f"Auto-detection discovered the following {len(discovered_switches)} switch(es) on the subnet:\n\n"
                            f"{sw_list_str}\n\n"
                            "Do you want to add them to your switch list?"
                        )
                        ans = messagebox.askyesno("Discovered Switches", msg, parent=self.root)
                        if ans:
                            # Append to CSV and devices list
                            try:
                                needs_newline = False
                                try:
                                    with open(get_base_path('fortigate_devices.csv'), 'r') as f_read:
                                        content = f_read.read()
                                        if content and not content.endswith('\n') and not content.endswith('\r'):
                                            needs_newline = True
                                except Exception:
                                    pass
                                    
                                with open(get_base_path('fortigate_devices.csv'), 'a', newline='') as f:
                                    if needs_newline:
                                        f.write('\n')
                                    writer = csv.writer(f)
                                    for ip, host in discovered_switches:
                                        writer.writerow([ip, host])
                                        self.devices.append((ip, host))
                                        self.log(f"[SUCCESS] Added switch: {host} ({ip})\n")
                                        
                                self.search_var.set("") # Clear filter
                                self.filter_devices()
                                    
                                self.update_troubleshoot_dropdowns()
                                self.update_vlan_dropdowns()
                                self.update_ospf_dropdowns()
                                self.update_stats()
                                self.sync_devices_to_db()
                                self.update_terminal_dropdown()
                                messagebox.showinfo("Success", f"Successfully added {len(discovered_switches)} switch(es) to configuration and DB.")
                            except Exception as e:
                                messagebox.showerror("Save Error", f"Failed to save switches to CSV:\n{e}")
                                
                        self.btn_detect_devices.config(state=tk.NORMAL)
                        
                    self.root.after(0, prompt_user)
                    
                except Exception as e:
                    self.log(f"[ERROR] Auto-detection failed: {e}\n")
                    self.root.after(0, lambda: self.btn_detect_devices.config(state=tk.NORMAL))
                    
            threading.Thread(target=worker, daemon=True).start()
            
        btn_scan = ttk.Button(dialog, text="Scan & Auto-Detect", command=start_scan, style="Modern.TButton")
        btn_scan.pack(pady=15)

    def setup_ping_tab(self):
        tab = tk.Frame(self.notebook, bg=BG_CARD)
        self.notebook.add(tab, text=" Ping Test ")
        
        top_row = tk.Frame(tab, bg=BG_CARD)
        top_row.pack(fill=tk.X, pady=(10, 10), padx=15)
        
        btn_ping = ttk.Button(top_row, text="Ping Selected Devices", style="Action.TButton", command=self.run_ping_test)
        btn_ping.pack(side=tk.LEFT)
        
        lbl_hint = tk.Label(top_row, text="Pings selected switches locally to verify online reachability.", font=(FONT_FAMILY, 9, "italic"), fg=FG_MUTED, bg=BG_CARD)
        lbl_hint.pack(side=tk.LEFT, padx=15)
        
        table_frame = tk.Frame(tab, bg=BG_CARD)
        table_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=(0, 15))
        
        columns = ("device", "ip", "packets_sent", "packets_rcvd", "loss", "latency", "status")
        self.ping_table, _ = self.create_treeview_with_scrollbars(table_frame, columns)
        self.ping_table.heading("device", text="Switch Name", command=lambda: self.sort_treeview(self.ping_table, "device", False))
        self.ping_table.heading("ip", text="IP Address", command=lambda: self.sort_treeview(self.ping_table, "ip", False))
        self.ping_table.heading("packets_sent", text="Sent", command=lambda: self.sort_treeview(self.ping_table, "packets_sent", False))
        self.ping_table.heading("packets_rcvd", text="Received", command=lambda: self.sort_treeview(self.ping_table, "packets_rcvd", False))
        self.ping_table.heading("loss", text="Loss (%)", command=lambda: self.sort_treeview(self.ping_table, "loss", False))
        self.ping_table.heading("latency", text="Avg Latency", command=lambda: self.sort_treeview(self.ping_table, "latency", False))
        self.ping_table.heading("status", text="Reachability", command=lambda: self.sort_treeview(self.ping_table, "status", False))
        
        for col in columns:
            self.ping_table.column(col, width=120, anchor="center")

    def run_ping_test(self):
        selected = self.get_selected_devices()
        if not selected:
            return
            
        import subprocess
        import re
        
        def worker():
            self.log("="*60 + "\n")
            self.log("STARTING CONCURRENT PING REACHABILITY TESTS\n")
            self.log("="*60 + "\n")
            
            for row in self.ping_table.get_children():
                self.ping_table.delete(row)
                
            def ping_single_device(device):
                ip, host = device
                self.log(f"Pinging {host} ({ip})...\n")
                
                try:
                    startupinfo = subprocess.STARTUPINFO()
                    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                    proc = subprocess.Popen(
                        ['ping', '-n', '4', '-w', '1000', ip],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        startupinfo=startupinfo,
                        text=True
                    )
                    stdout, stderr = proc.communicate()
                    
                    sent = 4
                    received = 0
                    avg_latency = "N/A"
                    status = "Offline"
                    
                    # Count successful replies from the target host (avoiding gateway unreachable packets)
                    for line in stdout.splitlines():
                        if re.search(rf"reply from {re.escape(ip)}\b", line, re.IGNORECASE) and "unreachable" not in line.lower():
                            received += 1
                            
                    loss = int(((sent - received) / sent) * 100)
                    
                    match_avg = re.search(r"Average = (\d+ms)", stdout)
                    if match_avg and received > 0:
                        avg_latency = match_avg.group(1)
                    
                    if loss < 100 and received > 0:
                        status = "Online"
                        
                    return host, ip, sent, received, f"{loss}%", avg_latency, status
                except Exception as e:
                    return host, ip, 4, 0, "100%", "N/A", f"Error: {e}"

            total_scanned = len(selected)
            online_count = 0
            offline_count = 0
            
            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
                futures = [executor.submit(ping_single_device, dev) for dev in selected]
                for future in concurrent.futures.as_completed(futures):
                    host, ip, sent, rcvd, loss, latency, status = future.result()
                    self.log(f"[{host} ({ip})] status: {status}, Avg latency: {latency}, Loss: {loss}\n")
                    self.ping_table.insert("", tk.END, values=(host, ip, sent, rcvd, loss, latency, status))
                    if status == "Online":
                        online_count += 1
                    else:
                        offline_count += 1
                        
            self.log("\n" + "-"*40 + "\n")
            self.log("PING TEST OPERATION COMPLETED:\n")
            self.log(f"  - Switches Tested: {total_scanned}\n")
            self.log(f"  - Online Switches: {online_count}\n")
            self.log(f"  - Offline Switches: {offline_count}\n")
            self.log("-"*40 + "\n\n")
            self.root.after(0, lambda: self.update_stats(online_cnt=online_count))

        threading.Thread(target=worker, daemon=True).start()

    def sort_treeview(self, tree, col, reverse):
        l = [(tree.set(k, col), k) for k in tree.get_children("")]
        try:
            # Try sorting numerically if possible
            l.sort(key=lambda t: float(t[0].replace('%', '').replace('ms', '')), reverse=reverse)
        except ValueError:
            l.sort(key=lambda t: t[0].lower(), reverse=reverse)
            
        for index, (val, k) in enumerate(l):
            tree.move(k, "", index)
            
        tree.heading(col, command=lambda: self.sort_treeview(tree, col, not reverse))

    def apply_sfp_filter(self, *args):
        query = self.sfp_filter_var.get().lower().strip()
        for row in self.sfp_table.get_children():
            self.sfp_table.delete(row)
        for sfp in self.all_sfp_records:
            # sfp is (host, port, state, sfp_type, speed, transceiver, vendor, part_num)
            if any(query in str(field).lower() for field in sfp):
                self.sfp_table.insert("", tk.END, values=sfp)

    def export_sfp_csv(self):
        if not self.all_sfp_records:
            messagebox.showinfo("No Data", "There is no SFP inventory data to export. Please scan first.")
            return
            
        from tkinter import filedialog
        file_path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            title="Export SFP Inventory Details"
        )
        if not file_path:
            return
            
        try:
            with open(file_path, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(["Switch Name", "Port", "State", "SFP Type", "Speed", "Transceiver", "Vendor", "Part Number"])
                for sfp in self.all_sfp_records:
                    writer.writerow(sfp)
            messagebox.showinfo("Export Successful", f"SFP Inventory data successfully exported to:\n{file_path}")
        except Exception as e:
            messagebox.showerror("Export Failed", f"Failed to save CSV file:\n{e}")

    # --- TRANSIT LINK PING TROUBLESHOOTER TAB ---
    def setup_troubleshoot_tab(self):
        tab = self.create_scrollable_tab(" Transit Link Diagnostics ")
        
        lbl_title = tk.Label(tab, text="Transit Link Ping Troubleshooter", font=(FONT_FAMILY, 12, "bold"), fg=FG_MAIN, bg=BG_CARD)
        lbl_title.pack(anchor="w", pady=(15, 10), padx=20)
        
        # Main form frame
        form_frame = tk.Frame(tab, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        form_frame.pack(fill=tk.X, padx=20, pady=5, ipady=15)
        
        lbl_desc = tk.Label(form_frame, text="Diagnose Layer 2 (STP, VLAN, LACP, ARP) and Layer 3 ping issues between two switches.", font=(FONT_FAMILY, 9, "italic"), fg=FG_MUTED, bg="#2d2d3f")
        lbl_desc.grid(row=0, column=0, columnspan=4, sticky="w", padx=15, pady=(5, 15))
        
        # Row 1: Switch 1 Selection & IP Entry
        lbl_sw1 = tk.Label(form_frame, text="Switch 1 (Mgmt):", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_sw1.grid(row=1, column=0, sticky="w", padx=(15, 5), pady=10)
        
        self.cb_sw1 = ttk.Combobox(form_frame, width=30, state="readonly")
        self.cb_sw1.grid(row=1, column=1, sticky="w", padx=5, pady=10)
        
        lbl_tip1 = tk.Label(form_frame, text="Transit IP 1:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_tip1.grid(row=1, column=2, sticky="w", padx=(20, 5), pady=10)
        
        self.entry_tip1 = tk.Entry(form_frame, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10), width=18)
        self.entry_tip1.insert(0, "10.10.10.1")
        self.entry_tip1.grid(row=1, column=3, sticky="w", padx=5, pady=10)
        
        # Row 2: Switch 2 Selection & IP Entry
        lbl_sw2 = tk.Label(form_frame, text="Switch 2 (Mgmt):", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_sw2.grid(row=2, column=0, sticky="w", padx=(15, 5), pady=10)
        
        self.cb_sw2 = ttk.Combobox(form_frame, width=30, state="readonly")
        self.cb_sw2.grid(row=2, column=1, sticky="w", padx=5, pady=10)
        
        lbl_tip2 = tk.Label(form_frame, text="Transit IP 2:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_tip2.grid(row=2, column=2, sticky="w", padx=(20, 5), pady=10)
        
        self.entry_tip2 = tk.Entry(form_frame, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10), width=18)
        self.entry_tip2.insert(0, "10.10.10.2")
        self.entry_tip2.grid(row=2, column=3, sticky="w", padx=5, pady=10)
        
        # Row 3: Action Button
        btn_action = ttk.Button(form_frame, text="Run Troubleshoot Diagnostics", style="Action.TButton", command=self.run_ping_troubleshoot)
        btn_action.grid(row=3, column=0, columnspan=4, pady=(20, 5), padx=15, sticky="ew")
        
        # Populate switches in dropdowns after initial load
        self.update_troubleshoot_dropdowns()

    def update_troubleshoot_dropdowns(self):
        device_strs = [f"{host} ({ip})" for ip, host in self.devices]
        if hasattr(self, 'cb_sw1'):
            self.cb_sw1['values'] = device_strs
            if device_strs and not self.cb_sw1.get():
                self.cb_sw1.set(device_strs[0])
        if hasattr(self, 'cb_sw2'):
            self.cb_sw2['values'] = device_strs
            if len(device_strs) > 1 and not self.cb_sw2.get():
                self.cb_sw2.set(device_strs[1])
            elif device_strs and not self.cb_sw2.get():
                self.cb_sw2.set(device_strs[0])

    def ip_in_subnet(self, ip, ip_net, netmask):
        try:
            ip_num = struct.unpack("!I", socket.inet_aton(ip))[0]
            net_num = struct.unpack("!I", socket.inet_aton(ip_net))[0]
            mask_num = struct.unpack("!I", socket.inet_aton(netmask))[0]
            return (ip_num & mask_num) == (net_num & mask_num)
        except Exception:
            return False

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

    def check_stp_blocked(self, stp_summary_out, trunk_name):
        if not stp_summary_out or not trunk_name:
            return None, None
        short_name = trunk_name[:15]
        lines = stp_summary_out.split('\n')
        for line in lines:
            if short_name in line:
                parts = [p.strip() for p in re.split(r'\s{2,}', line.strip()) if p.strip()]
                if len(parts) >= 6:
                    role = parts[4]
                    state = parts[5]
                    return role, state
        return None, None

    def run_ping_troubleshoot(self):
        sw1_selection = self.cb_sw1.get().strip()
        sw2_selection = self.cb_sw2.get().strip()
        transit_ip_1 = self.entry_tip1.get().strip()
        transit_ip_2 = self.entry_tip2.get().strip()
        
        if not sw1_selection or not sw2_selection or not transit_ip_1 or not transit_ip_2:
            messagebox.showwarning("Missing Parameters", "Please select both switches and enter both transit IP addresses.")
            return
            
        ip1_match = re.search(r'\(([\d\.]+)\)', sw1_selection)
        ip2_match = re.search(r'\(([\d\.]+)\)', sw2_selection)
        
        if not ip1_match or not ip2_match:
            messagebox.showerror("Selection Error", "Failed to parse switch management IP addresses.")
            return
            
        mgmt_ip_1 = ip1_match.group(1)
        mgmt_ip_2 = ip2_match.group(1)
        
        if mgmt_ip_1 == mgmt_ip_2:
            messagebox.showwarning("Same Switch", "Please select two different switches to troubleshoot.")
            return
            
        def worker():
            self.log("="*80 + "\n")
            self.log("STARTING TRANSIT LINK TROUBLESHOOTING DIAGNOSTICS\n")
            self.log(f"  Switch 1 Management IP: {mgmt_ip_1} | Transit Link IP: {transit_ip_1}\n")
            self.log(f"  Switch 2 Management IP: {mgmt_ip_2} | Transit Link IP: {transit_ip_2}\n")
            self.log("="*80 + "\n")
            
            def run_ssh_diag(ip, commands):
                output_log = ""
                results = {}
                try:
                    self.log(f"Connecting to {ip}...\n")
                    ssh, shell = self.get_ssh_shell(ip)
                    
                    shell.send("config system console\n")
                    time.sleep(0.5)
                    shell.send("set output standard\n")
                    time.sleep(0.5)
                    shell.send("end\n")
                    time.sleep(1)
                    if shell.recv_ready():
                        shell.recv(65535)
                        
                    for label, cmd in commands:
                        self.log(f"  [{ip}] Running: {cmd}\n")
                        shell.send(cmd + '\n')
                        
                        cmd_out = ""
                        start_time = time.time()
                        timeout = 25.0 if "ping" in cmd else 15.0
                        
                        while time.time() - start_time < timeout:
                            if shell.recv_ready():
                                chunk = shell.recv(65535).decode('utf-8', errors='ignore')
                                cmd_out += chunk
                                lines = cmd_out.split('\n')
                                if len(lines) >= 1:
                                    last_line = lines[-1].strip()
                                    if re.search(r'[\w\-]+ #\s*$', last_line) or (len(lines) >= 2 and re.search(r'[\w\-]+ #\s*$', lines[-2].strip())):
                                        break
                            else:
                                time.sleep(0.1)
                        results[label] = cmd_out
                        output_log += f"\n--- Executing: {cmd} ---\n" + cmd_out
                        
                    ssh.close()
                    return results, output_log
                except Exception as e:
                    self.log(f"Connection to {ip} failed: {e}\n")
                    return None, str(e)
            
            cmds1 = [
                ('sys_status', 'get system status'),
                ('interfaces', 'show system interface'),
                ('switch_interfaces', 'show switch interface'),
                ('trunks', 'diagnose switch trunk list'),
                ('stp_summary', 'diagnose stp summary list'),
                ('arp', 'get system arp'),
                ('routing', 'get router info routing-table all'),
                ('ping', f'execute ping {transit_ip_2}'),
            ]
            
            cmds2 = [
                ('sys_status', 'get system status'),
                ('interfaces', 'show system interface'),
                ('switch_interfaces', 'show switch interface'),
                ('trunks', 'diagnose switch trunk list'),
                ('stp_summary', 'diagnose stp summary list'),
                ('arp', 'get system arp'),
                ('routing', 'get router info routing-table all'),
                ('ping', f'execute ping {transit_ip_1}'),
            ]
            
            self.log("[1/3] Collecting Switch 1 details...\n")
            res1, log1 = run_ssh_diag(mgmt_ip_1, cmds1)
            
            self.log("[2/3] Collecting Switch 2 details...\n")
            res2, log2 = run_ssh_diag(mgmt_ip_2, cmds2)
            
            if not res1 or not res2:
                self.log("\n[!] Diagnosis aborted: Could not connect to both devices.\n\n")
                return
                
            try:
                with open(get_base_path("troubleshoot_full_log.txt"), "w", encoding="utf-8") as f:
                    f.write("="*40 + f" DEVICE 1 LOG ({mgmt_ip_1}) " + "="*40 + "\n")
                    f.write(log1)
                    f.write("\n\n" + "="*40 + f" DEVICE 2 LOG ({mgmt_ip_2}) " + "="*40 + "\n")
                    f.write(log2)
                self.log("-> Detailed command trace saved to 'troubleshoot_full_log.txt'\n")
            except Exception as e:
                self.log(f"Failed to write log file: {e}\n")
                
            self.log("[3/3] Evaluating Layer 2 and Layer 3 Diagnostics...\n")
            
            report = []
            issues = []
            solutions = []
            
            hn1_m = re.search(r'Hostname:\s+(\S+)', res1['sys_status'])
            hn2_m = re.search(r'Hostname:\s+(\S+)', res2['sys_status'])
            hn1 = hn1_m.group(1) if hn1_m else mgmt_ip_1
            hn2 = hn2_m.group(1) if hn2_m else mgmt_ip_2
            
            report.append(f"Switch Names: {hn1} (Switch 1) | {hn2} (Switch 2)")
            
            ifaces1 = self.parse_interfaces(res1['interfaces'])
            ifaces2 = self.parse_interfaces(res2['interfaces'])
            
            intf1_name, intf1_data = None, None
            for name, data in ifaces1.items():
                if data['ip'] == transit_ip_1:
                    intf1_name, intf1_data = name, data
                    break
                    
            intf2_name, intf2_data = None, None
            for name, data in ifaces2.items():
                if data['ip'] == transit_ip_2:
                    intf2_name, intf2_data = name, data
                    break
                    
            if not intf1_data:
                issues.append(f"Transit IP {transit_ip_1} is not configured on any system interface on {hn1}.")
                solutions.append(f"Configure {transit_ip_1} on {hn1} under config system interface.")
            else:
                report.append(f"Switch 1 Interface: '{intf1_name}' has IP {transit_ip_1}/{intf1_data['netmask']} on VLAN {intf1_data['vlanid']}")
                
            if not intf2_data:
                issues.append(f"Transit IP {transit_ip_2} is not configured on any system interface on {hn2}.")
                solutions.append(f"Configure {transit_ip_2} on {hn2} under config system interface.")
            else:
                report.append(f"Switch 2 Interface: '{intf2_name}' has IP {transit_ip_2}/{intf2_data['netmask']} on VLAN {intf2_data['vlanid']}")
                
            if intf1_data and intf2_data:
                if intf1_data['netmask'] != intf2_data['netmask']:
                    issues.append(f"Subnet mask mismatch! {hn1} uses {intf1_data['netmask']} and {hn2} uses {intf2_data['netmask']}.")
                    solutions.append("Ensure both transit interfaces use the identical subnet mask.")
                else:
                    if not self.ip_in_subnet(transit_ip_2, transit_ip_1, intf1_data['netmask']):
                        issues.append(f"Transit IPs {transit_ip_1} and {transit_ip_2} are not in the same subnet ({transit_ip_1}/{intf1_data['netmask']}).")
                        solutions.append("Change transit IP configurations to place both switches in the same subnet.")
                    else:
                        report.append("L3 Check: Both transit IPs are in the same subnet.")
                        
            vlan1 = intf1_data['vlanid'] if intf1_data else None
            vlan2 = intf2_data['vlanid'] if intf2_data else None
            
            if vlan1 and vlan2:
                if vlan1 != vlan2:
                    issues.append(f"VLAN ID Mismatch! {hn1} transit interface is on VLAN {vlan1}, but {hn2} is on VLAN {vlan2}.")
                    solutions.append(f"Configure both transit interfaces to use the same VLAN ID (e.g., VLAN {vlan1}).")
                else:
                    report.append(f"L2 Check: Transit VLAN is {vlan1} on both switches.")
                    
            trunks1 = self.parse_trunks(res1['switch_interfaces'])
            trunks2 = self.parse_trunks(res2['switch_interfaces'])
            
            trunk1_name = None
            for name, vlans in trunks1.items():
                if "PROD" in name.upper() or (vlan1 and vlan1 in vlans):
                    trunk1_name = name
                    break
                    
            trunk2_name = None
            for name, vlans in trunks2.items():
                if "MGMT" in name.upper() or (vlan2 and vlan2 in vlans):
                    trunk2_name = name
                    break
                    
            if trunk1_name:
                vlans_allowed = trunks1[trunk1_name]
                if vlan1 and vlan1 not in vlans_allowed:
                    issues.append(f"VLAN {vlan1} is not allowed on trunk {trunk1_name} on {hn1}.")
                    solutions.append(f"Add VLAN {vlan1} to trunk {trunk1_name} allowed-vlans config on {hn1}.")
                elif vlan1:
                    report.append(f"L2 Check: VLAN {vlan1} is allowed on {hn1} trunk '{trunk1_name}'.")
            else:
                issues.append(f"Could not identify the trunk port channel to Device 2 on {hn1}.")
                solutions.append("Verify trunk config on Switch 1.")
                
            if trunk2_name:
                vlans_allowed = trunks2[trunk2_name]
                if vlan2 and vlan2 not in vlans_allowed:
                    issues.append(f"VLAN {vlan2} is not allowed on trunk {trunk2_name} on {hn2}.")
                    solutions.append(f"Add VLAN {vlan2} to trunk {trunk2_name} allowed-vlans config on {hn2}.")
                elif vlan2:
                    report.append(f"L2 Check: VLAN {vlan2} is allowed on {hn2} trunk '{trunk2_name}'.")
            else:
                issues.append(f"Could not identify the trunk port channel to Device 1 on {hn2}.")
                solutions.append("Verify trunk config on Switch 2.")
                
            if trunk1_name:
                lacp1 = self.parse_lacp_trunk(res1['trunks'], trunk1_name)
                if lacp1:
                    active = lacp1['active_ports']
                    blocked = lacp1['non_active_ports']
                    report.append(f"Switch 1 Trunk {trunk1_name} ports: Active={active}, Blocked/Down={list(blocked.keys())}")
                    if not active:
                        issues.append(f"All physical ports in trunk {trunk1_name} on {hn1} are DOWN/Blocked.")
                        solutions.append(f"Check physical connections, fiber cables, or SFPs for ports: {list(blocked.keys())} on {hn1}.")
                    elif blocked:
                        issues.append(f"Trunk {trunk1_name} on {hn1} is degraded! Ports {list(blocked.keys())} are DOWN/Blocked. Only {active} is Up.")
                        solutions.append(f"Inspect physical links or transceiver alarms on ports {list(blocked.keys())} on {hn1}.")
                else:
                    issues.append(f"Could not fetch LACP details for trunk {trunk1_name} on {hn1}.")
                    
            if trunk2_name:
                lacp2 = self.parse_lacp_trunk(res2['trunks'], trunk2_name)
                if lacp2:
                    active = lacp2['active_ports']
                    blocked = lacp2['non_active_ports']
                    report.append(f"Switch 2 Trunk {trunk2_name} ports: Active={active}, Blocked/Down={list(blocked.keys())}")
                    if not active:
                        issues.append(f"All physical ports in trunk {trunk2_name} on {hn2} are DOWN/Blocked.")
                        solutions.append(f"Check physical connections, fiber cables, or SFPs for ports: {list(blocked.keys())} on {hn2}.")
                    elif blocked:
                        issues.append(f"Trunk {trunk2_name} on {hn2} is degraded! Ports {list(blocked.keys())} are DOWN/Blocked. Only {active} is Up.")
                        solutions.append(f"Inspect physical links or transceiver alarms on ports {list(blocked.keys())} on {hn2}.")
                else:
                    issues.append(f"Could not fetch LACP details for trunk {trunk2_name} on {hn2}.")
                    
            if trunk1_name and 'stp_summary' in res1:
                role1, state1 = self.check_stp_blocked(res1['stp_summary'], trunk1_name)
                if state1:
                    report.append(f"STP Check: Trunk {trunk1_name} on {hn1} is in Role: {role1}, State: {state1}")
                    if state1.upper() in ["DISCARDING", "BLOCKING"]:
                        issues.append(f"STP Blocking: Spanning Tree has blocked trunk {trunk1_name} (State: {state1}) on {hn1} for Instance 0 (which carries VLAN {vlan1}).")
                        solutions.append(f"STP Solution 1 (Recommended): Map VLAN {vlan1} to a separate MSTP instance on both switches so it forwards independently.")
                        solutions.append(f"STP Solution 2 (Workaround): Disable STP on trunk {trunk1_name} on {hn1} and trunk {trunk2_name} on {hn2} (config switch interface -> edit -> set stp-state disabled). Only do this if there is no physical VLAN loop.")
                else:
                    report.append(f"STP Check: Could not parse STP state for {trunk1_name} on {hn1}.")
                    
            if trunk2_name and 'stp_summary' in res2:
                role2, state2 = self.check_stp_blocked(res2['stp_summary'], trunk2_name)
                if state2:
                    report.append(f"STP Check: Trunk {trunk2_name} on {hn2} is in Role: {role2}, State: {state2}")
                    if state2.upper() in ["DISCARDING", "BLOCKING"]:
                        issues.append(f"STP Blocking: Spanning Tree has blocked trunk {trunk2_name} (State: {state2}) on {hn2} for Instance 0 (which carries VLAN {vlan2}).")
                else:
                    report.append(f"STP Check: Could not parse STP state for {trunk2_name} on {hn2}.")
                    
            arp1_resolved = transit_ip_2 in res1['arp']
            arp2_resolved = transit_ip_1 in res2['arp']
            
            if arp1_resolved:
                report.append(f"ARP Check: {hn1} has resolved ARP for {transit_ip_2}.")
            else:
                issues.append(f"ARP Check: {hn1} has NO ARP entry for {transit_ip_2}.")
                
            if arp2_resolved:
                report.append(f"ARP Check: {hn2} has resolved ARP for {transit_ip_1}.")
            else:
                issues.append(f"ARP Check: {hn2} has NO ARP entry for {transit_ip_1}.")
                
            if not arp1_resolved or not arp2_resolved:
                issues.append("Layer 2 Broadcast/Unicast failure: Switches cannot communicate at Layer 2 over this VLAN/Trunk.")
                solutions.append("Check if Spanning Tree (STP) has placed the trunk ports in a discarding/blocking state, or if there is a native VLAN / tag mismatch.")
                
            ping1_ok = "0% packet loss" in res1['ping'] or " 5 packets received" in res1['ping'] or " 4 packets received" in res1['ping'] or " 3 packets received" in res1['ping']
            ping2_ok = "0% packet loss" in res2['ping'] or " 5 packets received" in res2['ping'] or " 4 packets received" in res2['ping'] or " 3 packets received" in res2['ping']
            
            if ping1_ok:
                report.append(f"Ping Check: Ping from {hn1} to {transit_ip_2} succeeded!")
            else:
                report.append(f"Ping Check: Ping from {hn1} to {transit_ip_2} FAILED.")
                
            if ping2_ok:
                report.append(f"Ping Check: Ping from {hn2} to {transit_ip_1} succeeded!")
            else:
                report.append(f"Ping Check: Ping from {hn2} to {transit_ip_1} FAILED.")
                
            self.log("\n" + "="*80 + "\n")
            self.log("                      TROUBLESHOOTING SUMMARY REPORT\n")
            self.log("="*80 + "\n")
            for line in report:
                self.log(f"[OK] {line}\n")
            self.log("-"*80 + "\n")
            
            if issues:
                self.log(f"\nFOUND {len(issues)} CONFIG/PORT ISSUES:\n")
                for idx, issue in enumerate(issues, 1):
                    self.log(f"  {idx}. {issue}\n")
                self.log("\nRECOMMENDED ACTIONS:\n")
                for idx, sol in enumerate(solutions, 1):
                    self.log(f"  {idx}. {sol}\n")
            else:
                self.log("\nNo config or network issues found! Transit link is fully operational.\n")
            self.log("="*80 + "\n")
            self.log("Diagnostics finished.\n\n")
            
            degraded_trunks = len([i for i in issues if "degraded" in i.lower() or "down/blocked" in i.lower()])
            self.root.after(0, lambda: self.update_stats(degraded_cnt=degraded_trunks))
            
        threading.Thread(target=worker, daemon=True).start()

    # --- VLAN CONFIGURATION TAB ---
    def setup_vlan_tab(self):
        tab = self.create_scrollable_tab(" VLAN Config ")
        
        lbl_title = tk.Label(tab, text="Add Switch VLAN & L3 Interface", font=(FONT_FAMILY, 12, "bold"), fg=FG_MAIN, bg=BG_CARD)
        lbl_title.pack(anchor="w", pady=(15, 10), padx=20)
        
        # Main form frame
        form_frame = tk.Frame(tab, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        form_frame.pack(fill=tk.X, padx=20, pady=5, ipady=15)
        
        lbl_desc = tk.Label(form_frame, text="Configure a new Layer 2 VLAN and optionally create a Layer 3 VLAN interface on the switch.", font=(FONT_FAMILY, 9, "italic"), fg=FG_MUTED, bg="#2d2d3f")
        lbl_desc.grid(row=0, column=0, columnspan=4, sticky="w", padx=15, pady=(5, 15))
        
        # Row 1: Target Switch
        lbl_sw = tk.Label(form_frame, text="Select Switch:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_sw.grid(row=1, column=0, sticky="w", padx=(15, 5), pady=10)
        
        self.cb_vlan_sw = ttk.Combobox(form_frame, width=30, state="readonly")
        self.cb_vlan_sw.grid(row=1, column=1, sticky="w", padx=5, pady=10)
        
        # Row 2: VLAN ID & Name
        lbl_vlan_id = tk.Label(form_frame, text="VLAN ID (1-4094):", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_vlan_id.grid(row=2, column=0, sticky="w", padx=(15, 5), pady=10)
        
        self.entry_vlan_id = tk.Entry(form_frame, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10), width=15)
        self.entry_vlan_id.insert(0, "200")
        self.entry_vlan_id.grid(row=2, column=1, sticky="w", padx=5, pady=10)
        
        lbl_vlan_name = tk.Label(form_frame, text="VLAN Name:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_vlan_name.grid(row=2, column=2, sticky="w", padx=(20, 5), pady=10)
        
        self.entry_vlan_name = tk.Entry(form_frame, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10), width=25)
        self.entry_vlan_name.insert(0, "vlan200")
        self.entry_vlan_name.grid(row=2, column=3, sticky="w", padx=5, pady=10)
        
        # Row 3: L3 Interface Checkbox
        self.var_configure_l3 = tk.BooleanVar(value=True)
        self.cb_l3 = tk.Checkbutton(
            form_frame, text="Configure L3 Interface?", variable=self.var_configure_l3,
            onvalue=True, offvalue=False, bg="#2d2d3f", fg=FG_MAIN, selectcolor="#2d2d3f",
            activebackground="#2d2d3f", activeforeground=FG_MAIN, font=(FONT_FAMILY, 10, "bold")
        )
        self.cb_l3.grid(row=3, column=0, columnspan=2, sticky="w", padx=(15, 5), pady=10)
        
        # Row 4: IP & Netmask
        lbl_vlan_ip = tk.Label(form_frame, text="IP Address:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_vlan_ip.grid(row=4, column=0, sticky="w", padx=(15, 5), pady=10)
        
        self.entry_vlan_ip = tk.Entry(form_frame, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10), width=18)
        self.entry_vlan_ip.insert(0, "10.200.200.1")
        self.entry_vlan_ip.grid(row=4, column=1, sticky="w", padx=5, pady=10)
        
        lbl_vlan_mask = tk.Label(form_frame, text="Subnet Mask:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_vlan_mask.grid(row=4, column=2, sticky="w", padx=(20, 5), pady=10)
        
        self.entry_vlan_mask = tk.Entry(form_frame, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10), width=18)
        self.entry_vlan_mask.insert(0, "255.255.255.0")
        self.entry_vlan_mask.grid(row=4, column=3, sticky="w", padx=5, pady=10)
        
        # Row 5: Action Button
        btn_action = ttk.Button(form_frame, text="Apply VLAN Configuration", style="Action.TButton", command=self.run_vlan_config)
        btn_action.grid(row=5, column=0, columnspan=4, pady=(20, 5), padx=15, sticky="ew")
        
        self.update_vlan_dropdowns()

    def update_vlan_dropdowns(self):
        device_strs = [f"{host} ({ip})" for ip, host in self.devices]
        if hasattr(self, 'cb_vlan_sw'):
            self.cb_vlan_sw['values'] = device_strs
            if device_strs and not self.cb_vlan_sw.get():
                self.cb_vlan_sw.set(device_strs[0])

    def run_vlan_config(self):
        sw_selection = self.cb_vlan_sw.get().strip()
        vlan_id = self.entry_vlan_id.get().strip()
        vlan_name = self.entry_vlan_name.get().strip()
        configure_l3 = self.var_configure_l3.get()
        ip_addr = self.entry_vlan_ip.get().strip()
        netmask = self.entry_vlan_mask.get().strip()
        
        if not sw_selection or not vlan_id or not vlan_name:
            messagebox.showwarning("Missing Parameters", "Please select a switch and fill in both VLAN ID and VLAN Name.")
            return
            
        if not vlan_id.isdigit() or not (1 <= int(vlan_id) <= 4094):
            messagebox.showerror("Invalid VLAN ID", "VLAN ID must be an integer between 1 and 4094.")
            return
            
        ip_match = re.search(r'\(([\d\.]+)\)', sw_selection)
        if not ip_match:
            messagebox.showerror("Selection Error", "Failed to parse switch management IP address.")
            return
        mgmt_ip = ip_match.group(1)
        
        host_name = sw_selection.split('(')[0].strip()
        
        if configure_l3:
            if not ip_addr or not netmask:
                messagebox.showwarning("Missing IP Parameters", "L3 interface config is enabled. Please enter IP Address and Subnet Mask.")
                return
            parts = ip_addr.split('.')
            if len(parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in parts):
                messagebox.showerror("Invalid IP", "Please enter a valid L3 IP Address (e.g. 10.200.200.1).")
                return
            mask_parts = netmask.split('.')
            if len(mask_parts) != 4 or not all(p.isdigit() and 0 <= int(p) <= 255 for p in mask_parts):
                messagebox.showerror("Invalid Netmask", "Please enter a valid Subnet Mask (e.g. 255.255.255.0).")
                return
                
        def worker():
            self.log("="*80 + "\n")
            self.log(f"STARTING VLAN CONFIGURATION PROCESS ON {host_name} ({mgmt_ip})\n")
            self.log(f"  Target VLAN ID  : {vlan_id}\n")
            self.log(f"  Target VLAN Name: {vlan_name}\n")
            if configure_l3:
                self.log(f"  L3 Interface IP : {ip_addr}/{netmask}\n")
            self.log("="*80 + "\n")
            
            try:
                self.log(f"Connecting to switch at {mgmt_ip}...\n")
                ssh, shell = self.get_ssh_shell(mgmt_ip)
                
                shell.send("config system console\n")
                time.sleep(0.5)
                shell.send("set output standard\n")
                time.sleep(0.5)
                shell.send("end\n")
                time.sleep(1)
                if shell.recv_ready():
                    shell.recv(65535)
                
                cmds = [
                    "config switch vlan",
                    f"edit {vlan_id}",
                    f"set description \"{vlan_name}\"",
                    "next",
                    "end"
                ]
                
                if configure_l3:
                    cmds.extend([
                        "config system interface",
                        f"edit \"{vlan_name}\"",
                        f"set ip {ip_addr} {netmask}",
                        f"set vlanid {vlan_id}",
                        "set interface \"internal\"",
                        "next",
                        "end"
                    ])
                
                output = ""
                for cmd in cmds:
                    self.log(f"  Running command: {cmd}\n")
                    shell.send(cmd + '\n')
                    time.sleep(0.5)
                    while shell.recv_ready():
                        output += shell.recv(65535).decode('utf-8', errors='ignore')
                
                time.sleep(1)
                while shell.recv_ready():
                    output += shell.recv(65535).decode('utf-8', errors='ignore')
                
                ssh.close()
                
                self.log("\n--- CLI Execution Output (Truncated) ---\n")
                lines = output.split('\n')
                show_lines = lines[-15:] if len(lines) > 15 else lines
                self.log("\n".join(show_lines) + "\n")
                
                self.log("\n" + "-"*40 + "\n")
                self.log(f"VLAN CONFIGURATION SUMMARY FOR {host_name}:\n")
                self.log(f"  [SUCCESS] Layer 2 VLAN {vlan_id} ('{vlan_name}') was successfully created.\n")
                if configure_l3:
                    self.log(f"  [SUCCESS] Layer 3 Interface '{vlan_name}' was configured with IP {ip_addr}/{netmask}.\n")
                self.log("-"*40 + "\n\n")
                
                # Update VLAN stats panel card dynamically
                current_vlans = self.lbl_stat_vlans.cget("text")
                if vlan_id not in current_vlans:
                    new_vlans = f"{current_vlans}, {vlan_id}" if "VLAN" in current_vlans else f"VLAN {current_vlans}, {vlan_id}"
                    self.root.after(0, lambda: self.update_stats(vlans_str=new_vlans))
                
            except Exception as e:
                self.log(f"\n[ERROR] Failed to configure VLAN: {e}\n\n")
                
        threading.Thread(target=worker, daemon=True).start()

    # --- DASHBOARD & FILTER HELPERS ---
    def setup_stats_panel(self, parent):
        stats_frame = tk.Frame(parent, bg=BG_MAIN)
        stats_frame.pack(fill=tk.X, pady=(5, 10))
        
        for i in range(4):
            stats_frame.columnconfigure(i, weight=1)
            
        # Card 1: Total Switches
        c1 = tk.Frame(stats_frame, bg=BG_CARD, highlightthickness=1, highlightbackground="#313244")
        c1.grid(row=0, column=0, padx=(0, 5), sticky="ew")
        lbl_c1_title = tk.Label(c1, text="TOTAL SWITCHES", font=(FONT_FAMILY, 8, "bold"), fg=FG_MUTED, bg=BG_CARD)
        lbl_c1_title.pack(anchor="w", padx=10, pady=(8, 2))
        self.lbl_stat_total = tk.Label(c1, text="0", font=(FONT_FAMILY, 16, "bold"), fg=ACCENT_BLUE, bg=BG_CARD)
        self.lbl_stat_total.pack(anchor="w", padx=10, pady=(0, 8))
        
        # Card 2: Online Status
        c2 = tk.Frame(stats_frame, bg=BG_CARD, highlightthickness=1, highlightbackground="#313244")
        c2.grid(row=0, column=1, padx=5, sticky="ew")
        lbl_c2_title = tk.Label(c2, text="ONLINE STATUS", font=(FONT_FAMILY, 8, "bold"), fg=FG_MUTED, bg=BG_CARD)
        lbl_c2_title.pack(anchor="w", padx=10, pady=(8, 2))
        self.lbl_stat_online = tk.Label(c2, text="0 / 0", font=(FONT_FAMILY, 16, "bold"), fg=ACCENT_GREEN, bg=BG_CARD)
        self.lbl_stat_online.pack(anchor="w", padx=10, pady=(0, 8))
        
        # Card 3: Configured VLANs
        c3 = tk.Frame(stats_frame, bg=BG_CARD, highlightthickness=1, highlightbackground="#313244")
        c3.grid(row=0, column=2, padx=5, sticky="ew")
        lbl_c3_title = tk.Label(c3, text="ACTIVE/CONFIGURED VLANS", font=(FONT_FAMILY, 8, "bold"), fg=FG_MUTED, bg=BG_CARD)
        lbl_c3_title.pack(anchor="w", padx=10, pady=(8, 2))
        self.lbl_stat_vlans = tk.Label(c3, text="208, 202, 30", font=(FONT_FAMILY, 11, "bold"), fg=ACCENT_BLUE, bg=BG_CARD)
        self.lbl_stat_vlans.pack(anchor="w", padx=10, pady=(0, 14))
        
        # Card 4: Degraded Trunks
        c4 = tk.Frame(stats_frame, bg=BG_CARD, highlightthickness=1, highlightbackground="#313244")
        c4.grid(row=0, column=3, padx=(5, 0), sticky="ew")
        lbl_c4_title = tk.Label(c4, text="DEGRADED TRUNKS", font=(FONT_FAMILY, 8, "bold"), fg=FG_MUTED, bg=BG_CARD)
        lbl_c4_title.pack(anchor="w", padx=10, pady=(8, 2))
        self.lbl_stat_trunks = tk.Label(c4, text="None Checked", font=(FONT_FAMILY, 13, "bold"), fg=FG_MAIN, bg=BG_CARD)
        self.lbl_stat_trunks.pack(anchor="w", padx=10, pady=(0, 11))

    def update_stats(self, online_cnt=None, total_cnt=None, vlans_str=None, degraded_cnt=None):
        if total_cnt is not None:
            self.lbl_stat_total.config(text=str(total_cnt))
        else:
            self.lbl_stat_total.config(text=str(len(self.devices)))
            
        if online_cnt is not None:
            self.lbl_stat_online.config(text=f"{online_cnt} / {len(self.devices)}")
        elif len(self.devices) > 0:
            self.lbl_stat_online.config(text=f"Scan to Check / {len(self.devices)}")
        else:
            self.lbl_stat_online.config(text="0 / 0")
            
        if vlans_str is not None:
            self.lbl_stat_vlans.config(text=vlans_str)
            
        if degraded_cnt is not None:
            if degraded_cnt > 0:
                self.lbl_stat_trunks.config(text=f"{degraded_cnt} Degraded", fg=ACCENT_RED)
            else:
                self.lbl_stat_trunks.config(text="All Healthy", fg=ACCENT_GREEN)

    def filter_devices(self, *args):
        if not hasattr(self, 'device_listbox'):
            return                      # called by the search var before the tree exists
        query = self.search_var.get().lower().strip()
        if query == getattr(self, '_search_placeholder', '').lower():
            query = ""                  # the grey "Quick connect..." hint is not a filter
        f_type = getattr(self, 'cb_filter_type', None)
        f_group = getattr(self, 'cb_filter_group', None)
        
        sel_type = f_type.get() if f_type else "All"
        sel_group = f_group.get() if f_group else "All"
        
        self.device_listbox.delete(*self.device_listbox.get_children())
        self.displayed_devices = []
        if not hasattr(self, 'tree_open_state'):
            self.tree_open_state = {}
        
        dtypes = getattr(self, 'device_types_cache', {})
        pgroups = getattr(self, 'prtg_groups_cache', {})

        for ip, host in self.devices:
            dtype = dtypes.get(ip, "")
            pgroup = pgroups.get(ip, "")
            
            if sel_type != "All" and dtype != sel_type:
                continue
            if sel_group != "All" and pgroup != sel_group:
                continue
                
            display_str = f"{host} ({ip}) - {dtype}" if dtype else f"{host} ({ip})"
            if not query or query in display_str.lower():
                self.displayed_devices.append((ip, host))
                
                parts = pgroup.split('/') if pgroup else ["Unassigned"]
                parent = ""
                for part in parts:
                    node_id = f"{parent}/{part}" if parent else part
                    if not self.device_listbox.exists(node_id):
                        is_open = self.tree_open_state.get(node_id, True)
                        self.device_listbox.insert(parent, "end", node_id, text=f"\U0001F4C1 {part}", open=is_open)
                    parent = node_id

                item_id = f"dev_{ip}"
                self.device_listbox.insert(parent, "end", item_id, text=f"\U0001F5A5 {display_str}", values=(ip, host))

    # --- OSPF STATUS TAB ---
    def setup_ospf_tab(self):
        tab = tk.Frame(self.notebook, bg=BG_CARD)
        self.notebook.add(tab, text=" OSPF Status ")
        
        lbl_title = tk.Label(tab, text="OSPF Diagnostics & Neighbors", font=(FONT_FAMILY, 12, "bold"), fg=FG_MAIN, bg=BG_CARD)
        lbl_title.pack(anchor="w", pady=(15, 10), padx=20)
        
        # Form frame
        form_frame = tk.Frame(tab, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        form_frame.pack(fill=tk.X, padx=20, pady=5, ipady=10)
        
        lbl_sw = tk.Label(form_frame, text="Select Switch:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_sw.pack(side=tk.LEFT, padx=(15, 10), pady=10)
        
        self.cb_ospf_sw = ttk.Combobox(form_frame, width=30, state="readonly")
        self.cb_ospf_sw.pack(side=tk.LEFT, padx=5, pady=10)
        
        btn_action = ttk.Button(form_frame, text="Fetch OSPF Details", style="Action.TButton", command=self.run_ospf_query)
        btn_action.pack(side=tk.LEFT, padx=15, pady=10)
        
        # Tables area (using vertical panedwindow to allocate space cleanly)
        paned = ttk.Panedwindow(tab, orient=tk.VERTICAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=20, pady=(10, 15))
        
        # OSPF Interfaces Frame
        intf_frame = tk.Frame(paned, bg=BG_CARD)
        paned.add(intf_frame, weight=1)
        
        lbl_intf = tk.Label(intf_frame, text="OSPF Enabled Interfaces (Click headers to sort)", font=(FONT_FAMILY, 9, "bold"), fg=FG_MAIN, bg=BG_CARD)
        lbl_intf.pack(anchor="w", pady=(5, 2))
        
        intf_cols = ("name", "ip", "cost", "state", "type", "neighbors")
        self.ospf_intf_table, _ = self.create_treeview_with_scrollbars(intf_frame, intf_cols)
        self.ospf_intf_table.heading("name", text="Interface", command=lambda: self.sort_treeview(self.ospf_intf_table, "name", False))
        self.ospf_intf_table.heading("ip", text="Internet Address", command=lambda: self.sort_treeview(self.ospf_intf_table, "ip", False))
        self.ospf_intf_table.heading("cost", text="Cost", command=lambda: self.sort_treeview(self.ospf_intf_table, "cost", False))
        self.ospf_intf_table.heading("state", text="State", command=lambda: self.sort_treeview(self.ospf_intf_table, "state", False))
        self.ospf_intf_table.heading("type", text="Network Type", command=lambda: self.sort_treeview(self.ospf_intf_table, "type", False))
        self.ospf_intf_table.heading("neighbors", text="Neighbors Count", command=lambda: self.sort_treeview(self.ospf_intf_table, "neighbors", False))
        
        self.ospf_intf_table.column("name", width=120, anchor="center")
        self.ospf_intf_table.column("ip", width=140, anchor="center")
        self.ospf_intf_table.column("cost", width=60, anchor="center")
        self.ospf_intf_table.column("state", width=100, anchor="center")
        self.ospf_intf_table.column("type", width=120, anchor="center")
        self.ospf_intf_table.column("neighbors", width=120, anchor="center")
        
        # OSPF Neighbors Frame
        neigh_frame = tk.Frame(paned, bg=BG_CARD)
        paned.add(neigh_frame, weight=1)
        
        lbl_neigh = tk.Label(neigh_frame, text="OSPF Active Neighbors (Click headers to sort)", font=(FONT_FAMILY, 9, "bold"), fg=FG_MAIN, bg=BG_CARD)
        lbl_neigh.pack(anchor="w", pady=(10, 2))
        
        neigh_cols = ("neigh_id", "priority", "state", "up_time", "dead_time", "address", "interface")
        self.ospf_neigh_table, _ = self.create_treeview_with_scrollbars(neigh_frame, neigh_cols)
        self.ospf_neigh_table.heading("neigh_id", text="Neighbor ID", command=lambda: self.sort_treeview(self.ospf_neigh_table, "neigh_id", False))
        self.ospf_neigh_table.heading("priority", text="Priority", command=lambda: self.sort_treeview(self.ospf_neigh_table, "priority", False))
        self.ospf_neigh_table.heading("state", text="State", command=lambda: self.sort_treeview(self.ospf_neigh_table, "state", False))
        self.ospf_neigh_table.heading("up_time", text="Up Time", command=lambda: self.sort_treeview(self.ospf_neigh_table, "up_time", False))
        self.ospf_neigh_table.heading("dead_time", text="Dead Time", command=lambda: self.sort_treeview(self.ospf_neigh_table, "dead_time", False))
        self.ospf_neigh_table.heading("address", text="IP Address", command=lambda: self.sort_treeview(self.ospf_neigh_table, "address", False))
        self.ospf_neigh_table.heading("interface", text="Local Interface", command=lambda: self.sort_treeview(self.ospf_neigh_table, "interface", False))
        
        self.ospf_neigh_table.column("neigh_id", width=110, anchor="center")
        self.ospf_neigh_table.column("priority", width=60, anchor="center")
        self.ospf_neigh_table.column("state", width=90, anchor="center")
        self.ospf_neigh_table.column("up_time", width=90, anchor="center")
        self.ospf_neigh_table.column("dead_time", width=90, anchor="center")
        self.ospf_neigh_table.column("address", width=120, anchor="center")
        self.ospf_neigh_table.column("interface", width=200, anchor="center")
        
        self.update_ospf_dropdowns()

    def update_ospf_dropdowns(self):
        device_strs = [f"{host} ({ip})" for ip, host in self.devices]
        if hasattr(self, 'cb_ospf_sw'):
            self.cb_ospf_sw['values'] = device_strs
            if device_strs and not self.cb_ospf_sw.get():
                self.cb_ospf_sw.set(device_strs[0])

    def run_ospf_query(self):
        sw_selection = self.cb_ospf_sw.get().strip()
        if not sw_selection:
            messagebox.showwarning("Missing Parameters", "Please select a switch to query.")
            return
            
        ip_match = re.search(r'\(([\d\.]+)\)', sw_selection)
        if not ip_match:
            messagebox.showerror("Selection Error", "Failed to parse switch management IP address.")
            return
        mgmt_ip = ip_match.group(1)
        host_name = sw_selection.split('(')[0].strip()
        
        def worker():
            self.log("="*80 + "\n")
            self.log(f"FETCHING OSPF OPERATIONAL STATUS FOR {host_name} ({mgmt_ip})\n")
            self.log("="*80 + "\n")
            
            # Clear tables thread-safely
            self.root.after(0, lambda: [self.ospf_intf_table.delete(row) for row in self.ospf_intf_table.get_children()])
            self.root.after(0, lambda: [self.ospf_neigh_table.delete(row) for row in self.ospf_neigh_table.get_children()])
            
            try:
                self.log(f"Connecting to switch at {mgmt_ip}...\n")
                ssh, shell = self.get_ssh_shell(mgmt_ip)
                
                # Standardize console
                shell.send("config system console\nset output standard\nend\n")
                time.sleep(1)
                if shell.recv_ready():
                    shell.recv(65535)
                
                # Command 1: Interfaces
                self.log("  Running: get router info ospf interface\n")
                shell.send("get router info ospf interface\n")
                time.sleep(2)
                out_intf = ""
                while shell.recv_ready():
                    out_intf += shell.recv(65535).decode('utf-8', errors='ignore')
                
                # Command 2: Neighbors
                self.log("  Running: get router info ospf neighbor\n")
                shell.send("get router info ospf neighbor\n")
                time.sleep(2)
                out_neigh = ""
                while shell.recv_ready():
                    out_neigh += shell.recv(65535).decode('utf-8', errors='ignore')
                    
                ssh.close()
                
                # Parse Interfaces
                interfaces = []
                blocks = re.split(r'(\S+) is up', out_intf)
                if len(blocks) >= 2:
                    for i in range(1, len(blocks), 2):
                        name = blocks[i]
                        body = blocks[i+1]
                        
                        ip_match = re.search(r'Internet Address ([\d\.\/]+)', body)
                        cost_match = re.search(r'Cost:\s*(\d+)', body)
                        state_match = re.search(r'State\s+([\w\-]+)', body)
                        type_match = re.search(r'Network Type\s+([\w\-]+)', body)
                        neigh_match = re.search(r'Neighbor Count is\s*(\d+)', body)
                        adj_match = re.search(r'Adjacent neighbor count is\s*(\d+)', body)
                        
                        ip_addr = ip_match.group(1) if ip_match else "N/A"
                        cost = cost_match.group(1) if cost_match else "N/A"
                        state = state_match.group(1) if state_match else "N/A"
                        net_type = type_match.group(1) if type_match else "N/A"
                        neigh_count = neigh_match.group(1) if neigh_match else "0"
                        adj_count = adj_match.group(1) if adj_match else "0"
                        
                        interfaces.append((name, ip_addr, cost, state, net_type, f"{neigh_count} (Adj: {adj_count})"))
                
                # Parse Neighbors
                neighbors = []
                lines = out_neigh.strip().split('\n')
                for line in lines:
                    line = line.strip()
                    if not line or line.startswith("Neighbor ID") or line.startswith("get router") or "neighbor" in line.lower():
                        continue
                    parts = re.split(r'\s+', line)
                    if len(parts) >= 7:
                        neigh_id = parts[0]
                        priority = parts[1]
                        state = parts[2]
                        up_time = parts[3]
                        dead_time = parts[4]
                        address = parts[5]
                        interface = parts[6]
                        neighbors.append((neigh_id, priority, state, up_time, dead_time, address, interface))
                
                # Populate tables thread-safely
                def populate():
                    for intf in interfaces:
                        self.ospf_intf_table.insert("", tk.END, values=intf)
                    for neigh in neighbors:
                        self.ospf_neigh_table.insert("", tk.END, values=neigh)
                
                self.root.after(0, populate)
                
                self.log("\n" + "-"*40 + "\n")
                self.log(f"OSPF STATUS SUMMARY FOR {host_name}:\n")
                self.log(f"  [SUCCESS] Discovered {len(interfaces)} OSPF enabled interfaces.\n")
                self.log(f"  [SUCCESS] Discovered {len(neighbors)} active OSPF neighbors:\n")
                for neigh in neighbors:
                    self.log(f"    * Neighbor ID: {neigh[0]} | State: {neigh[2]} | IP: {neigh[5]} on {neigh[6]}\n")
                self.log("-"*40 + "\n\n")
                
            except Exception as e:
                self.log(f"\n[ERROR] Failed to fetch OSPF status: {e}\n\n")
                
        threading.Thread(target=worker, daemon=True).start()


    def run_export_serial_inventory(self):
        if not self.devices:
            messagebox.showerror("Error", "No devices in current list. Please add/detect devices first.")
            return

        from tkinter import filedialog
        csv_path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile="fortiswitch_serial_inventory.csv",
            title="Export IP & Serial Inventory"
        )
        if not csv_path:
            return

        self.log("\n--- Starting IP & Serial Inventory Export ---\n")
        self.log(f"Exporting data to: {csv_path}\n")
        self.btn_export_serial.configure(state='disabled')

        def task():
            # Inject standard credentials if missing
            standard_creds = [dict(c) for c in CONFIG["default_credentials"]]
            if not hasattr(self, 'credentials_list'):
                self.credentials_list = []
            for cred in standard_creds:
                if cred not in self.credentials_list:
                    self.credentials_list.append(cred)

            inventory = []
            for ip, host in self.devices:
                self.log(f"Fetching serial for {ip} ({host})...\n")
                serial_num = "N/A"
                if getattr(self, 'abort_scan', False):
                    break
                    
                try:
                    res = self.get_ssh_shell(ip, timeout_val=5)
                    if res:
                        ssh, shell = res
                        if shell:
                            output = self.read_until_prompt(shell, "get system status", timeout=10)
                            ssh.close()
                            
                            import re
                            match = re.search(r'Serial-Number:\s*(\S+)', output, re.IGNORECASE)
                            if match:
                                serial_num = match.group(1)
                                self.log(f"  -> Found Serial: {serial_num}\n")
                            else:
                                self.log(f"  -> Could not find Serial-Number in output.\n")
                        else:
                            self.log(f"  -> Failed to open shell.\n")
                    else:
                        self.log(f"  -> Failed to connect.\n")
                except Exception as e:
                    self.log(f"  -> Exception: {e}\n")
                
                inventory.append([ip, host, serial_num])
            
            try:
                import csv
                with open(csv_path, 'w', newline='', encoding='utf-8') as f:
                    writer = csv.writer(f)
                    writer.writerow(["IP Address", "Hostname", "Serial Number"])
                    writer.writerows(inventory)
                self.log(f"[SUCCESS] Exported {len(inventory)} devices to {csv_path}\n")
                self.root.after(0, lambda: messagebox.showinfo("Success", f"Serial inventory exported to:\n{csv_path}"))
            except Exception as e:
                self.log(f"[ERROR] Failed to write CSV: {e}\n")
            
            self.root.after(0, lambda: self.btn_export_serial.configure(state='normal'))
            self.log("--- Export Finished ---\n")

        self.abort_scan = False
        import threading
        threading.Thread(target=task, daemon=True).start()

    def run_fetch_prtg_devices(self):
        import requests, urllib3, threading
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        
        dialog = tk.Toplevel(self.root)
        dialog.title("Fetch from PRTG")
        dialog.geometry("450x400")
        dialog.configure(bg=BG_CARD)
        dialog.transient(self.root)
        dialog.grab_set()
        
        tk.Label(dialog, text="PRTG Server IP:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD).pack(pady=(10,0))
        entry_ip = tk.Entry(dialog, width=30)
        entry_ip.insert(0, CONFIG["prtg_host"])
        entry_ip.pack()
        
        tk.Label(dialog, text="PRTG Username:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD).pack(pady=(5,0))
        entry_user = tk.Entry(dialog, width=30)
        entry_user.insert(0, "admin")
        entry_user.pack()
        
        tk.Label(dialog, text="PRTG Passhash:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD).pack(pady=(5,0))
        entry_hash = tk.Entry(dialog, width=30, show='*')
        entry_hash.insert(0, "4080619915")
        entry_hash.pack()
        
        tk.Label(dialog, text="Target Group:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD).pack(pady=(15,0))
        combo_group = ttk.Combobox(dialog, width=40, state="readonly")
        combo_group.pack()
        
        groups_dict = {}
        
        def load_groups():
            btn_load.config(text="Loading...", state=tk.DISABLED)
            
            ip_val = entry_ip.get().strip()
            user_val = entry_user.get().strip()
            hash_val = entry_hash.get().strip()
            
            def _load():
                try:
                    url = f"https://{ip_val}/api/table.json"
                    params = {
                        "content": "groups",
                        "columns": "objid,group,probe",
                        "username": user_val,
                        "passhash": hash_val
                    }
                    r = requests.get(url, params=params, verify=False, timeout=10)
                    r.raise_for_status()
                    data = r.json()
                    
                    nonlocal groups_dict
                    groups_dict = {}
                    for g in data.get("groups", []):
                        name = f"{g.get('group', 'Unknown')} (ID: {g.get('objid')})"
                        groups_dict[name] = g.get('objid')
                        
                    dialog.after(0, lambda: combo_group.config(values=list(groups_dict.keys())))
                    if groups_dict: dialog.after(0, lambda: combo_group.current(0))
                    dialog.after(0, lambda: btn_load.config(text="Load Groups", state=tk.NORMAL))
                except Exception as e:
                    dialog.after(0, lambda: messagebox.showerror("Error", f"Failed to load PRTG groups:\n{e}", parent=dialog))
                    dialog.after(0, lambda: btn_load.config(text="Load Groups", state=tk.NORMAL))
            threading.Thread(target=_load, daemon=True).start()
            
        btn_load = ttk.Button(dialog, text="Load Groups", command=load_groups)
        btn_load.pack(pady=5)
        
        def fetch_devices():
            sel = combo_group.get()
            if not sel or sel not in groups_dict:
                messagebox.showwarning("Warning", "Please select a group first.", parent=dialog)
                return
                
            group_id = groups_dict[sel]
            
            ip_val = entry_ip.get().strip()
            user_val = entry_user.get().strip()
            hash_val = entry_hash.get().strip()
            
            dialog.destroy()
            
            self.log(f"[INFO] Fetching devices from PRTG Group ID {group_id}...\n")
            self.btn_fetch_prtg.config(state=tk.DISABLED)
            
            def _fetch():
                try:
                    url = f"https://{ip_val}/api/table.json"
                    params = {
                        "content": "devices",
                        "columns": "objid,device,host",
                        "id": group_id,
                        "username": user_val,
                        "passhash": hash_val
                    }
                    r = requests.get(url, params=params, verify=False, timeout=15)
                    r.raise_for_status()
                    devices = r.json().get("devices", [])
                    
                    target_ips = []
                    for d in devices:
                        host = d.get('host', '').strip()
                        if host and host.replace('.','').isdigit(): # Simple IP check
                            target_ips.append(host)
                            
                    if not target_ips:
                        self.log(f"[WARNING] No valid IP addresses found in group {group_id}.\n")
                        self.root.after(0, lambda: self.btn_fetch_prtg.config(state=tk.NORMAL))
                        return
                        
                    self.log(f"[INFO] Found {len(target_ips)} IPs in PRTG group. Probing for FortiSwitches...\n")
                    
                    import concurrent.futures
                    discovered_switches = []
                    def probe_switch(ip):
                        try:
                            ssh, shell = self.get_ssh_shell(ip, timeout_val=8)
                            shell.send("get system status\n")
                            import time
                            time.sleep(1.5)
                            out = ""
                            while shell.recv_ready():
                                out += shell.recv(65535).decode('utf-8', errors='ignore')
                            ssh.close()
                            
                            hn_match = re.search(r'Hostname:\s+(\S+)', out, re.IGNORECASE)
                            if hn_match:
                                return ip, hn_match.group(1).strip()
                            
                            prompt_match = re.search(r'\n([A-Za-z0-9_.-]+)(?:~)?\s*[#$]', out)
                            if prompt_match:
                                return ip, prompt_match.group(1).strip()
                                
                            self.log(f"[WARNING] {ip} responded to SSH but didn't look like a FortiSwitch.\n")
                        except Exception as e:
                            self.log(f"[WARNING] Failed to probe PRTG device {ip} via SSH: {e}\n")
                        return None
                        
                    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
                        results = executor.map(probe_switch, set(target_ips))
                        for r in results:
                            if r:
                                discovered_switches.append(r)
                                
                    self.log(f"[INFO] Probe completed. Found {len(discovered_switches)} valid FortiSwitch(es) from PRTG.\n")
                    
                    if discovered_switches:
                        def _update_ui():
                            added = 0
                            for ip, host in discovered_switches:
                                if not any(d[0] == ip for d in self.devices):
                                    self.devices.append((ip, host))
                                    added += 1
                            if added > 0:
                                self.sync_devices_to_db()
                                try:
                                    conn = sqlite3.connect(self.db_path)
                                    cursor = conn.cursor()
                                    for ip, host in discovered_switches:
                                        cursor.execute("UPDATE devices SET prtg_group = ? WHERE scan_name = ? AND ip = ?", (sel, "Current List", ip))
                                    conn.commit()
                                    conn.close()
                                except: pass
                                
                                # Save newly added devices to the CSV so they persist on reload
                                try:
                                    with open(get_base_path('fortigate_devices.csv'), 'w', newline='') as f:
                                        writer = csv.writer(f)
                                        writer.writerow(["IP Address", "Host Name"])
                                        for d_ip, d_host in self.devices:
                                            writer.writerow([d_ip, d_host])
                                except Exception as e:
                                    self.log(f"[ERROR] Failed to update CSV: {e}\n")

                                self.log(f"[SUCCESS] Successfully imported {added} new FortiSwitches from PRTG!\n")
                                self.root.after(0, self.load_devices) # Refresh GUI to populate groups
                            else:
                                self.log(f"[INFO] All {len(discovered_switches)} switches were already in the local database.\n")
                            self.btn_fetch_prtg.config(state=tk.NORMAL)
                        self.root.after(0, _update_ui)
                    else:
                        self.root.after(0, lambda: self.btn_fetch_prtg.config(state=tk.NORMAL))
                        
                except Exception as e:
                    self.log(f"[ERROR] PRTG fetch failed: {e}\n")
                    self.root.after(0, lambda: self.btn_fetch_prtg.config(state=tk.NORMAL))
                    
            threading.Thread(target=_fetch, daemon=True).start()

        ttk.Button(dialog, text="Scan Selected Group", command=fetch_devices, style="Action.TButton").pack(pady=15)

    def run_fetch_solarwinds_devices(self):
        import urllib3, threading
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        
        dialog = tk.Toplevel(self.root)
        dialog.title("Fetch from SolarWinds")
        dialog.geometry("450x300")
        dialog.configure(bg=BG_CARD)
        dialog.transient(self.root)
        dialog.grab_set()
        
        tk.Label(dialog, text="SolarWinds IP:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD).pack(pady=(10,0))
        entry_ip = tk.Entry(dialog, width=30)
        entry_ip.insert(0, CONFIG["solarwinds_host"])
        entry_ip.pack()
        
        tk.Label(dialog, text="Username:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD).pack(pady=(5,0))
        entry_user = tk.Entry(dialog, width=30)
        entry_user.insert(0, "admin")
        entry_user.pack()
        
        tk.Label(dialog, text="Password:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD).pack(pady=(5,0))
        entry_pass = tk.Entry(dialog, width=30, show='*')
        entry_pass.insert(0, "hkt,j;f.k.sgd,ak!B1")
        entry_pass.pack()
        
        def do_fetch():
            ip_val = entry_ip.get().strip()
            user_val = entry_user.get().strip()
            pass_val = entry_pass.get().strip()
            
            dialog.destroy()
            self.log(f"[INFO] Fetching FortiSwitch nodes from SolarWinds {ip_val}...\n")
            self.btn_fetch_solarwinds.config(state=tk.DISABLED)
            
            def _fetch():
                try:
                    from orionsdk import SwisClient
                    swis = SwisClient(ip_val, user_val, pass_val)
                    
                    query = '''
                    SELECT n.Caption AS SwitchName, n.IPAddress, n.MachineType
                    FROM Orion.Nodes n
                    WHERE n.Vendor = 'Fortinet, Inc.'
                    '''
                    results = swis.query(query)
                    data = results.get('results', [])
                    
                    if not data:
                        self.log("[WARNING] No Fortinet nodes found in SolarWinds.\n")
                        self.root.after(0, lambda: self.btn_fetch_solarwinds.config(state=tk.NORMAL))
                        return
                    
                    discovered_switches = []
                    for node in data:
                        host = node.get("SwitchName", "").strip()
                        ip_addr = node.get("IPAddress", "").strip()
                        if host and ip_addr:
                            # Grouping logic: Take the first part of the name before the first '-'
                            group_name = host.split('-')[0].strip() if '-' in host else "SolarWinds"
                            discovered_switches.append((ip_addr, host, group_name))
                            
                    self.log(f"[INFO] Found {len(discovered_switches)} FortiSwitch(es) from SolarWinds. Syncing to DB...\n")
                    
                    def _update_ui():
                        added = 0
                        for ip, host, grp in discovered_switches:
                            if not any(d[0] == ip for d in self.devices):
                                self.devices.append((ip, host))
                                added += 1
                        
                        if added > 0 or len(discovered_switches) > 0:
                            self.sync_devices_to_db()
                            try:
                                conn = sqlite3.connect(self.db_path)
                                cursor = conn.cursor()
                                for ip, host, grp in discovered_switches:
                                    cursor.execute("UPDATE devices SET prtg_group = ? WHERE scan_name = ? AND ip = ?", (grp, "Current List", ip))
                                conn.commit()
                                conn.close()
                            except Exception as e:
                                self.log(f"[ERROR] DB Update Error: {e}\n")
                            
                            try:
                                import csv
                                with open(get_base_path('fortigate_devices.csv'), 'w', newline='') as f:
                                    writer = csv.writer(f)
                                    writer.writerow(["IP Address", "Host Name"])
                                    for d_ip, d_host in self.devices:
                                        writer.writerow([d_ip, d_host])
                            except Exception as e:
                                self.log(f"[ERROR] Failed to update CSV: {e}\n")
                                
                            self.log(f"[SUCCESS] Import completed. Added {added} new FortiSwitches from SolarWinds! Assigned groups based on name prefix.\n")
                            self.root.after(0, self.load_devices)
                        else:
                            self.log(f"[INFO] All fetched switches were already in the local database.\n")
                        
                        self.btn_fetch_solarwinds.config(state=tk.NORMAL)
                        
                    self.root.after(0, _update_ui)
                    
                except Exception as e:
                    self.log(f"[ERROR] SolarWinds fetch failed: {e}\n")
                    self.root.after(0, lambda: self.btn_fetch_solarwinds.config(state=tk.NORMAL))
                    
            threading.Thread(target=_fetch, daemon=True).start()
            
        ttk.Button(dialog, text="Fetch Devices", command=do_fetch, style="Action.TButton").pack(pady=20)

    def change_database_file(self):
        from tkinter import filedialog
        file_path = filedialog.askopenfilename(
            defaultextension=".db",
            filetypes=[("SQLite Database", "*.db"), ("All files", "*.*")],
            title="Select Switch Configuration Database File"
        )
        if not file_path:
            return
            
        import os
        self.db_path = file_path
        
        # Display clean filename
        db_name = os.path.basename(file_path)
        self.lbl_active_db.config(text=f"Active DB: {db_name}")
        
        # Ensure database tables exist
        self.init_sqlite_db()
        
        # Reload dropdowns and load the data
        self.update_all_scan_dropdowns()
        
        # Force reload map
        self.load_map_from_db()
        
        # Force reload mind anomalies
        self.load_mind_data()
        
        # Refresh the config DB table view if needed
        self.run_db_search()
        
        self.log(f"[SUCCESS] Changed active database to: {file_path}\n")
        messagebox.showinfo("Database Changed", f"Database successfully changed to:\n{file_path}\nAll views reloaded.")

    def normalize_mac(self, mac_str):
        hex_chars = "".join(c for c in mac_str.lower() if c in "0123456789abcdef")
        if len(hex_chars) == 12:
            return ":".join(hex_chars[i:i+2] for i in range(0, 12, 2))
        return mac_str.strip().lower()

    def show_mac_search_dialog(self):
        from tkinter import simpledialog
        mac_input = simpledialog.askstring(
            "Search MAC Address", 
            "Enter MAC Address (e.g. 0011.2233.4455, 00:11:22:33:44:55):",
            parent=self.root
        )
        if not mac_input:
            return
            
        self.run_mac_search(mac_input)

    def run_mac_search(self, mac_input):
        normalized = self.normalize_mac(mac_input)
        scan_name = self.cb_mind_scan.get().strip()
        if not scan_name:
            scan_name = "Current List"
            
        results = []
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Query L2 FDB table
            cursor.execute(
                "SELECT ip, vlanid, type, port FROM mac_table WHERE scan_name = ? AND mac = ?",
                (scan_name, normalized)
            )
            l2_rows = cursor.fetchall()
            
            # Query L3 ARP table
            cursor.execute(
                "SELECT ip, arp_ip, interface FROM arp WHERE scan_name = ? AND mac = ?",
                (scan_name, normalized)
            )
            l3_rows = cursor.fetchall()
            
            # Resolve switch names
            ip_to_host = {ip: host for ip, host in self.devices}
            if not ip_to_host:
                cursor.execute("SELECT ip, host FROM devices WHERE scan_name=?", (scan_name,))
                ip_to_host = {r[0]: r[1] for r in cursor.fetchall()}
                
            conn.close()
            
            for ip, vlan, mtype, port in l2_rows:
                sw_name = ip_to_host.get(ip, ip)
                results.append({
                    "switch": sw_name,
                    "switch_ip": ip,
                    "layer": "Layer 2 (FDB)",
                    "vlan": str(vlan),
                    "port_iface": port,
                    "details": f"Learned as {mtype}"
                })
                
            for ip, arp_ip, interface in l3_rows:
                sw_name = ip_to_host.get(ip, ip)
                results.append({
                    "switch": sw_name,
                    "switch_ip": ip,
                    "layer": "Layer 3 (ARP)",
                    "vlan": "-",
                    "port_iface": interface,
                    "details": f"Resolved IP: {arp_ip}"
                })
                
        except Exception as e:
            messagebox.showerror("Database Error", f"Failed to search database: {e}")
            return
            
        self.show_mac_search_results_window(mac_input, normalized, results)

    def show_mac_search_results_window(self, mac_input, normalized, results):
        dialog = tk.Toplevel(self.root)
        dialog.title(f"MAC Address Search: {normalized}")
        dialog.geometry("750x420")
        dialog.configure(bg=BG_CARD)
        dialog.transient(self.root)
        dialog.grab_set()
        
        lbl_title = tk.Label(
            dialog, 
            text=f"MAC Locator Results for: {mac_input}", 
            font=(FONT_FAMILY, 12, "bold"), 
            fg=ACCENT_BLUE, 
            bg=BG_CARD
        )
        lbl_title.pack(anchor="w", padx=20, pady=(15, 5))
        
        lbl_normalized = tk.Label(
            dialog, 
            text=f"Normalized Format: {normalized}  |  Search Cache Count: {len(results)}", 
            font=(FONT_FAMILY, 9, "italic"), 
            fg=FG_MUTED, 
            bg=BG_CARD
        )
        lbl_normalized.pack(anchor="w", padx=20, pady=(0, 10))
        
        grid_frame = tk.Frame(dialog, bg=BG_CARD)
        grid_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 15))
        
        table, table_frame = self.create_treeview_with_scrollbars(
            grid_frame, 
            ("switch", "layer", "vlan", "port_iface", "details")
        )
        table.heading("switch", text="Switch Name")
        table.heading("layer", text="Layer/Source")
        table.heading("vlan", text="VLAN")
        table.heading("port_iface", text="Port/Interface")
        table.heading("details", text="Details")
        
        table.column("switch", width=150, anchor="w")
        table.column("layer", width=120, anchor="center")
        table.column("vlan", width=80, anchor="center")
        table.column("port_iface", width=120, anchor="center")
        table.column("details", width=220, anchor="w")
        
        for r in results:
            table.insert(
                "", 
                tk.END, 
                values=(r["switch"], r["layer"], r["vlan"], r["port_iface"], r["details"])
            )
            
        btn_frame = tk.Frame(dialog, bg=BG_CARD)
        btn_frame.pack(fill=tk.X, padx=20, pady=(0, 15))
        
        btn_live = ttk.Button(
            btn_frame, 
            text="Run Live Switch Port Search", 
            style="Action.TButton",
            command=lambda: self.run_live_mac_search(normalized, table, dialog)
        )
        btn_live.pack(side=tk.LEFT, padx=(0, 10))
        
        btn_close = ttk.Button(btn_frame, text="Close", style="Modern.TButton", command=dialog.destroy)
        btn_close.pack(side=tk.RIGHT)

    def run_live_mac_search(self, normalized, table_widget, parent_window):
        dialog = tk.Toplevel(parent_window)
        dialog.title("Live Switch Search Credentials")
        dialog.geometry("400x200")
        dialog.configure(bg=BG_CARD)
        dialog.transient(parent_window)
        dialog.grab_set()
        dialog.resizable(False, False)
        
        lbl_info = tk.Label(dialog, text="Enter login credentials for live switch query:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg=BG_CARD)
        lbl_info.pack(pady=(15, 10))
        
        form_frame = tk.Frame(dialog, bg=BG_CARD)
        form_frame.pack(padx=20, fill=tk.X)
        
        lbl_user = tk.Label(form_frame, text="Username:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD)
        lbl_user.grid(row=0, column=0, sticky="w", pady=5)
        entry_user = tk.Entry(form_frame, font=(FONT_FAMILY, 10), bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat")
        entry_user.grid(row=0, column=1, sticky="ew", padx=10, pady=5)
        entry_user.insert(0, "admin")
        
        lbl_pwd = tk.Label(form_frame, text="Password:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD)
        lbl_pwd.grid(row=1, column=0, sticky="w", pady=5)
        entry_pwd = tk.Entry(form_frame, font=(FONT_FAMILY, 10), bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", show="*")
        entry_pwd.grid(row=1, column=1, sticky="ew", padx=10, pady=5)
        
        form_frame.columnconfigure(1, weight=1)
        
        def run_live():
            user = entry_user.get().strip()
            pwd = entry_pwd.get()
            dialog.destroy()
            
            self.log(f"[INFO] Launching live switch MAC locator thread for: {normalized}...\n")
            
            switches = self.devices
            if not switches:
                try:
                    conn = sqlite3.connect(self.db_path)
                    cursor = conn.cursor()
                    cursor.execute("SELECT ip, host FROM devices WHERE scan_name=?", (self.cb_mind_scan.get(),))
                    switches = cursor.fetchall()
                    conn.close()
                except Exception:
                    pass
                    
            if not switches:
                messagebox.showerror("Error", "No switches found to query live.")
                return
                
            def worker():
                found_count = 0
                for ip, host in switches:
                    try:
                        ssh, shell = self.get_ssh_shell(ip, username=user, password=pwd)
                        shell.send(f"get switch mac-address-table | grep -i {normalized}\n")
                        time.sleep(1.5)
                        out = ""
                        while shell.recv_ready():
                            out += shell.recv(65535).decode('utf-8', errors='ignore')
                        ssh.close()
                        
                        for line in out.split('\n'):
                            line = line.strip()
                            if normalized in line.lower() and ("dynamic" in line.lower() or "static" in line.lower()):
                                parts = re.split(r'\s+', line)
                                if len(parts) >= 4:
                                    mac_addr = parts[0].strip().lower()
                                    vlan = parts[1].strip()
                                    mtype = parts[2].strip()
                                    port = parts[3].strip()
                                    
                                    self.root.after(0, lambda h=host, i=ip, v=vlan, p=port, t=mtype: table_widget.insert(
                                        "", 0, values=(h, "Live (FDB)", v, p, f"Found Live: {t}")
                                    ))
                                    found_count += 1
                                    
                    except Exception as err:
                        self.log(f"[WARNING] Failed to connect to switch {host} ({ip}) for live MAC search: {err}\n")
                        
                if found_count > 0:
                    self.root.after(0, lambda: messagebox.showinfo("Live Search Complete", f"Live MAC search finished. Found {found_count} matches in MAC Tables!"))
                else:
                    self.root.after(0, lambda: messagebox.showinfo("Live Search Complete", "Live MAC search finished. No active MAC table matches found."))
            
            threading.Thread(target=worker, daemon=True).start()
            
        btn_submit = ttk.Button(dialog, text="Start Search", command=run_live, style="Modern.TButton")
        btn_submit.pack(pady=10)

    def show_add_admin_user_dialog(self):
        selected = self.get_selected_devices()
        if not selected:
            return

        dlg = tk.Toplevel(self.root)
        dlg.title("Add / Update Admin User")
        dlg.configure(bg=BG_CARD)
        dlg.transient(self.root)
        dlg.grab_set()

        tk.Label(dlg, text=f"Add a local admin to {len(selected)} selected switch(es)",
                 font=(FONT_FAMILY, 11, "bold"), fg=ACCENT_YELLOW, bg=BG_CARD).grid(row=0, column=0, columnspan=2, padx=15, pady=(15, 10), sticky="w")

        rows = [("Username:", tk.StringVar()), ("Password:", tk.StringVar()), ("Confirm password:", tk.StringVar())]
        for i, (label, var) in enumerate(rows, start=1):
            tk.Label(dlg, text=label, font=(FONT_FAMILY, 9), fg=FG_MAIN, bg=BG_CARD).grid(row=i, column=0, padx=15, pady=4, sticky="e")
            tk.Entry(dlg, textvariable=var, bg=BG_TEXT, fg=FG_MAIN, insertbackground=FG_MAIN,
                     bd=1, relief="flat", width=28, show="" if i == 1 else "*").grid(row=i, column=1, padx=15, pady=4, sticky="w")
        user_var, pass_var, confirm_var = (v for _, v in rows)

        tk.Label(dlg, text="Access profile:", font=(FONT_FAMILY, 9), fg=FG_MAIN, bg=BG_CARD).grid(row=4, column=0, padx=15, pady=4, sticky="e")
        prof_var = tk.StringVar(value="super_admin")
        cb_prof = ttk.Combobox(dlg, textvariable=prof_var, width=26,
                               values=["super_admin", "prof_admin"])
        cb_prof.grid(row=4, column=1, padx=15, pady=4, sticky="w")

        tk.Label(dlg, text="Trusted host (optional):", font=(FONT_FAMILY, 9), fg=FG_MAIN, bg=BG_CARD).grid(row=5, column=0, padx=15, pady=4, sticky="e")
        trust_var = tk.StringVar()
        tk.Entry(dlg, textvariable=trust_var, bg=BG_TEXT, fg=FG_MAIN, insertbackground=FG_MAIN,
                 bd=1, relief="flat", width=28).grid(row=5, column=1, padx=15, pady=4, sticky="w")
        tk.Label(dlg, text="e.g. 10.0.0.0/24 - blank means any source",
                 font=(FONT_FAMILY, 8), fg=FG_MUTED, bg=BG_CARD).grid(row=6, column=1, padx=15, sticky="w")

        tk.Label(dlg, text="Comment:", font=(FONT_FAMILY, 9), fg=FG_MAIN, bg=BG_CARD).grid(row=7, column=0, padx=15, pady=4, sticky="e")
        comment_var = tk.StringVar(value=f"added by FortiSwitch Console {time.strftime('%Y-%m-%d')}")
        tk.Entry(dlg, textvariable=comment_var, bg=BG_TEXT, fg=FG_MAIN, insertbackground=FG_MAIN,
                 bd=1, relief="flat", width=28).grid(row=7, column=1, padx=15, pady=4, sticky="w")

        update_var = tk.BooleanVar(value=True)
        verify_var = tk.BooleanVar(value=True)
        addlist_var = tk.BooleanVar(value=True)
        force_var = tk.BooleanVar(value=False)
        for r, (text, var) in enumerate([
                ("Update password if the user already exists", update_var),
                ("Verify by logging in with the new credential", verify_var),
                ("Add to Global Credentials when verified", addlist_var),
                ("Force password change at first login (breaks SSH tools)", force_var)], start=8):
            tk.Checkbutton(dlg, text=text, variable=var, font=(FONT_FAMILY, 9), fg=FG_MAIN, bg=BG_CARD,
                           selectcolor=BG_TEXT, activebackground=BG_CARD, activeforeground=ACCENT_BLUE,
                           highlightthickness=0, bd=0).grid(row=r, column=0, columnspan=2, padx=15, sticky="w")

        btn_row = tk.Frame(dlg, bg=BG_CARD)
        btn_row.grid(row=12, column=0, columnspan=2, pady=15)

        def submit():
            user, pwd = user_var.get().strip(), pass_var.get()
            if not user or not pwd:
                messagebox.showerror("Missing details", "Username and password are required.", parent=dlg)
                return
            if pwd != confirm_var.get():
                messagebox.showerror("Password mismatch", "The two passwords do not match.", parent=dlg)
                return
            if len(pwd) < 8:
                messagebox.showerror("Password too short", "FortiSwitch policy requires at least 8 characters.", parent=dlg)
                return
            opts = {"accprofile": prof_var.get().strip() or "super_admin",
                    "trusthost": trust_var.get().strip(), "comment": comment_var.get().strip(),
                    "force_change": force_var.get(), "update_existing": update_var.get(),
                    "verify": verify_var.get(), "add_to_list": addlist_var.get()}
            names = "\n".join(f"  - {h} ({i})" for i, h in selected[:12])
            more = "" if len(selected) <= 12 else f"\n  ... and {len(selected) - 12} more"
            if not messagebox.askyesno(
                    "Confirm change",
                    f"Create/update admin '{user}' with profile '{opts['accprofile']}' on "
                    f"{len(selected)} switch(es)?\n\nThis writes to the device configuration.\n\n{names}{more}",
                    parent=dlg):
                return
            dlg.destroy()
            threading.Thread(target=self.add_admin_user_worker,
                             args=(selected, user, pwd, opts), daemon=True).start()

        ttk.Button(btn_row, text="Apply", style="Action.TButton", command=submit).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_row, text="Cancel", style="Modern.TButton", command=dlg.destroy).pack(side=tk.LEFT, padx=5)

    def add_admin_user_worker(self, devices, user, password, opts):
        self.log("=" * 60 + "\n")
        self.log(f"ADDING ADMIN USER '{user}' (profile {opts['accprofile']}) TO {len(devices)} SWITCH(ES)\n")
        self.log("=" * 60 + "\n")
        cmds = self.build_admin_user_commands(user, password, opts["accprofile"], opts["trusthost"],
                                              opts["comment"], opts["force_change"])
        done = failed = skipped = 0

        def apply_one(device):
            ip, host = device
            try:
                ssh, shell = self.get_ssh_shell(ip)
                try:
                    existing = self.parse_admin_users(self.collect_shell_output(shell, "show system admin"))
                    if user in existing and not opts["update_existing"]:
                        return host, ip, "skipped", f"user already exists (profile {existing[user]})"
                    output = ""
                    for cmd in cmds:
                        output += self.collect_shell_output(shell, cmd, wait=6)
                    # FortiOS reports problems inline rather than by exit code
                    bad = [l.strip() for l in output.splitlines()
                           if re.search(r'command parse error|unknown action|invalid|not allowed|error', l, re.I)]
                    after = self.parse_admin_users(self.collect_shell_output(shell, "show system admin"))
                    if user not in after:
                        return host, ip, "failed", "user not present after the change: " + (bad[0] if bad else "no error shown")
                    if bad:
                        return host, ip, "failed", bad[0]
                    profile = after.get(user, "")
                finally:
                    try:
                        shell.close()
                        ssh.close()
                    except Exception:
                        pass
            except Exception as e:
                return host, ip, "failed", str(e)

            if not opts["verify"]:
                return host, ip, "ok", f"configured (profile {profile})"
            # Log in with the new credential on a fresh session to prove it works
            try:
                v_ssh, v_shell = self.get_ssh_shell(ip, username=user, password=password)
                try:
                    check = self.collect_shell_output(v_shell, "get system status", wait=8)
                finally:
                    try:
                        v_shell.close()
                        v_ssh.close()
                    except Exception:
                        pass
                if "New Password" in check or "password has expired" in check.lower():
                    return host, ip, "failed", "login works but the switch demands a password change"
                return host, ip, "ok", f"verified login (profile {profile})"
            except Exception as e:
                return host, ip, "failed", f"configured but login failed: {e}"

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            for host, ip, status, detail in pool.map(apply_one, devices):
                if status == "ok":
                    done += 1
                    self.log(f"  [SUCCESS] {host} ({ip}): {detail}\n")
                elif status == "skipped":
                    skipped += 1
                    self.log(f"  [INFO] {host} ({ip}): {detail}\n")
                else:
                    failed += 1
                    self.log(f"  [ERROR] {host} ({ip}): {detail}\n")

        if done and opts["add_to_list"]:
            if not any(c["user"] == user and c["pass"] == password for c in self.credentials_list):
                self.credentials_list.append({"user": user, "pass": password})
                self.root.after(0, self.save_credentials)
                self.root.after(0, self.refresh_cred_combo)
                self.log(f"  [INFO] '{user}' added to Global Credentials.\n")

        self.log("-" * 40 + "\n")
        self.log(f"ADMIN USER PUSH COMPLETE. Succeeded: {done}   Skipped: {skipped}   Failed: {failed}\n")
        self.log("-" * 40 + "\n\n")

    def show_loop_solve_dialog(self):
        selected = self.get_selected_devices()
        if not selected:
            return
            
        dialog = tk.Toplevel(self.root)
        dialog.title("L2/L3 Loop Solver Credentials & Count")
        dialog.geometry("400x260")
        dialog.configure(bg=BG_CARD)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        
        lbl_info = tk.Label(dialog, text="Enter login credentials and switches count:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg=BG_CARD)
        lbl_info.pack(pady=(15, 10))
        
        form_frame = tk.Frame(dialog, bg=BG_CARD)
        form_frame.pack(padx=20, fill=tk.X)
        
        lbl_user = tk.Label(form_frame, text="Username:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD)
        lbl_user.grid(row=0, column=0, sticky="w", pady=5)
        entry_user = tk.Entry(form_frame, font=(FONT_FAMILY, 10), bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat")
        entry_user.grid(row=0, column=1, sticky="ew", padx=10, pady=5)
        entry_user.insert(0, "admin")
        
        lbl_pwd = tk.Label(form_frame, text="Password:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD)
        lbl_pwd.grid(row=1, column=0, sticky="w", pady=5)
        entry_pwd = tk.Entry(form_frame, font=(FONT_FAMILY, 10), bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", show="*")
        entry_pwd.grid(row=1, column=1, sticky="ew", padx=10, pady=5)
        pass  # no default password
        
        lbl_count = tk.Label(form_frame, text="Switches Count:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD)
        lbl_count.grid(row=2, column=0, sticky="w", pady=5)
        
        max_val = len(selected)
        spin_count = tk.Spinbox(form_frame, from_=1, to=max_val, font=(FONT_FAMILY, 10), bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", justify="center")
        spin_count.grid(row=2, column=1, sticky="w", padx=10, pady=5, width=10)
        spin_count.delete(0, "end")
        spin_count.insert(0, str(max_val))
        
        form_frame.columnconfigure(1, weight=1)
        
        def start_solve():
            user = entry_user.get().strip()
            pwd = entry_pwd.get()
            try:
                target_count = int(spin_count.get())
            except ValueError:
                messagebox.showerror("Error", "Switches count must be an integer.", parent=dialog)
                return
                
            if target_count < 1 or target_count > max_val:
                messagebox.showerror("Error", f"Switches count must be between 1 and {max_val}.", parent=dialog)
                return
                
            dialog.destroy()
            
            # Start background thread
            threading.Thread(
                target=self.run_loop_remediation, 
                args=(selected[:target_count], user, pwd), 
                daemon=True
            ).start()
            
        btn_submit = ttk.Button(dialog, text="Audit & Fix L2/L3 Loops", command=start_solve, style="Modern.TButton")
        btn_submit.pack(pady=15)

    def run_loop_remediation(self, target_switches, username, password):
        self.log("="*60 + "\n")
        self.log("STARTING STP & L3 LOOP AUDIT & REMEDIATION WORKER\n")
        self.log("="*60 + "\n")
        
        remediated_count = 0
        inspected_count = 0
        scan_name = self.cb_mind_scan.get().strip() or "Current List"
        
        for ip, host in target_switches:
            inspected_count += 1
            self.log(f"\n--- Checking Loop Config on {host} ({ip}) ---\n")
            ssh = None
            try:
                ssh, shell = self.get_ssh_shell(ip, username=username, password=password)
                
                # Disable console pagination
                shell.send("config system console\n")
                time.sleep(0.5)
                shell.send("set output standard\n")
                time.sleep(0.5)
                shell.send("end\n")
                time.sleep(1)
                if shell.recv_ready():
                    shell.recv(65535)
                
                # Query trunks
                shell.send("show switch trunk\n")
                time.sleep(2)
                out_trunks = ""
                while shell.recv_ready():
                    out_trunks += shell.recv(65535).decode('utf-8', errors='ignore')
                
                # Query routing table for Layer 3 loop checking
                self.log(f"  [{host}] Running: get router info routing-table all for L3 loop check\n")
                shell.send("get router info routing-table all\n")
                time.sleep(1.5)
                out_routing = ""
                while shell.recv_ready():
                    out_routing += shell.recv(65535).decode('utf-8', errors='ignore')
                
                try:
                    conn = sqlite3.connect(self.db_path)
                    cursor = conn.cursor()
                    cursor.execute("DELETE FROM routes WHERE scan_name = ? AND ip = ?", (scan_name, ip))
                    
                    for line in out_routing.strip().split('\n'):
                        line = line.strip()
                        if not line or line.startswith("Codes:") or line.startswith("Gateway") or ("via" not in line and "connected" not in line):
                            continue
                        code_match = re.match(r'^([A-Z\*\s]+)\s+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}/\d+)', line)
                        if code_match:
                            code = code_match.group(1).strip()
                            dest = code_match.group(2).strip()
                            if "directly connected" in line:
                                gw = "0.0.0.0"
                                intf_part = line.split("connected,")[-1].strip()
                                intf = intf_part.split(',')[0].strip()
                            else:
                                via_part = line.split("via")[-1].strip()
                                via_subparts = [p.strip() for p in via_part.split(',')]
                                gw = via_subparts[0] if len(via_subparts) > 0 else "0.0.0.0"
                                intf = via_subparts[1] if len(via_subparts) > 1 else "N/A"
                                
                            cursor.execute(
                                "INSERT OR REPLACE INTO routes (scan_name, ip, code, destination, gateway, interface) VALUES (?, ?, ?, ?, ?, ?)",
                                (scan_name, ip, code, dest, gw, intf)
                            )
                    conn.commit()
                    conn.close()
                    self.log(f"  [OK] Saved routing table to database for L3 loop check.\n")
                except Exception as db_err:
                    self.log(f"  [ERROR] Failed to save routes to DB: {db_err}\n")

                trunk_names = re.findall(r'edit "([^"]+)"', out_trunks)
                if not trunk_names:
                    self.log(f"  [INFO] No configured trunk interfaces found on {host}.\n")
                    ssh.close()
                    continue
                    
                self.log(f"  Found trunk interfaces: {', '.join(trunk_names)}\n")
                
                trunks_to_remediate = []
                for trunk in trunk_names:
                    # Query trunk configurations
                    shell.send(f"show full-configuration switch interface \"{trunk}\"\n")
                    time.sleep(1.5)
                    out_iface = ""
                    while shell.recv_ready():
                        out_iface += shell.recv(65535).decode('utf-8', errors='ignore')
                        
                    stp_disabled = "set stp-state disabled" in out_iface
                    edge_enabled = "set edge-port enabled" in out_iface
                    
                    if stp_disabled or edge_enabled:
                        trunks_to_remediate.append({
                            "name": trunk,
                            "stp_disabled": stp_disabled,
                            "edge_enabled": edge_enabled
                        })
                        
                if not trunks_to_remediate:
                    self.log(f"  [OK] All trunks on {host} have healthy STP settings (STP enabled, edge-port disabled).\n")
                else:
                    self.log(f"  [WARNING] Detected loop vulnerabilities on {host} trunks:\n")
                    for t in trunks_to_remediate:
                        issues_found = []
                        if t["stp_disabled"]: issues_found.append("STP Disabled")
                        if t["edge_enabled"]: issues_found.append("Edge-Port Enabled")
                        self.log(f"    * Trunk '{t['name']}': {', '.join(issues_found)}\n")
                        
                    # Apply configurations to remediate them
                    self.log(f"  Applying STP loop remediation configs to {host}...\n")
                    for t in trunks_to_remediate:
                        cmds = ["config switch interface", f"edit \"{t['name']}\""]
                        if t["stp_disabled"]:
                            cmds.append("set stp-state enabled")
                        if t["edge_enabled"]:
                            cmds.append("set edge-port disabled")
                        cmds.append("next")
                        cmds.append("end")
                        
                        for cmd in cmds:
                            shell.send(cmd + "\n")
                            time.sleep(0.5)
                        time.sleep(1)
                        if shell.recv_ready():
                            shell.recv(65535)
                            
                        self.log(f"    [SUCCESS] Fixed STP settings on trunk '{t['name']}'.\n")
                        remediated_count += 1
                        
                ssh.close()
            except Exception as e:
                self.log(f"  [ERROR] Connection failed or check aborted: {e}\n")
                if ssh:
                    try: ssh.close()
                    except Exception: pass
                    
        self.log("\n" + "-"*40 + "\n")
        self.log(f"STP & L3 LOOP SOLVER PROCESS COMPLETED\n")
        self.log(f"  - Switches Inspected: {inspected_count}\n")
        self.log(f"  - Trunks Remediated/Corrected: {remediated_count}\n")
        self.log("-"*40 + "\n\n")
        
        # Check for L3 routing loops after completing remediation
        self.log("\n" + "="*40 + "\n")
        self.log("AUDITING LAYER 3 ROUTING LOOPS\n")
        self.log("="*40 + "\n")
        
        l3_loops_found = []
        try:
            engine = NetworkMindEngine(self.db_path, scan_name)
            l3_loops = engine.check_layer3_loops()
            if l3_loops:
                self.log(f"  [CRITICAL] Found {len(l3_loops)} Layer 3 routing loop(s):\n")
                for loop in l3_loops:
                    self.log(f"    * {loop['description']}\n")
                    l3_loops_found.append(loop['description'])
            else:
                self.log("  [OK] No active Layer 3 routing loops detected.\n")
        except Exception as e:
            self.log(f"  [ERROR] Failed L3 routing loop check: {e}\n")
            
        l3_msg = "No Layer 3 routing loops detected."
        if l3_loops_found:
            l3_msg = f"WARNING: Found {len(l3_loops_found)} Layer 3 routing loop(s)!"
            
        self.root.after(0, lambda: messagebox.showinfo(
            "L2/L3 Loop Solver Complete", 
            f"L2/L3 Loop Solve completed successfully!\n\nSwitches Inspected: {inspected_count}\nTrunks Remediated (L2): {remediated_count}\n\nLayer 3 Check: {l3_msg}"
        ))

    def show_topology_diagram_window(self):
        import os
        img_path = get_base_path("topology_diagram.png")
        if not os.path.exists(img_path):
            messagebox.showerror("Error", f"Topology reference image '{img_path}' not found in the workspace directory.")
            return
            
        dialog = tk.Toplevel(self.root)
        dialog.title("Network Topology Reference Diagram")
        dialog.geometry("900x520")
        dialog.configure(bg=BG_CARD)
        dialog.transient(self.root)
        dialog.grab_set()
        
        lbl_title = tk.Label(dialog, text="Network Topology & Loop Prevention Mechanism", font=(FONT_FAMILY, 12, "bold"), fg=ACCENT_BLUE, bg=BG_CARD)
        lbl_title.pack(anchor="w", padx=20, pady=(15, 10))
        
        lbl_desc = tk.Label(
            dialog, 
            text="Spanning Tree Protocol (STP) automatically detects physical loops (redundant connections) between switches and blocks one side (sets to DISCARDING) to prevent broadcast storms. Inter-switch trunks must participate in STP (stp-state enabled) and must not be flagged as hosts (edge-port disabled).",
            font=(FONT_FAMILY, 9, "italic"),
            fg=FG_MUTED,
            bg=BG_CARD,
            wraplength=860,
            justify=tk.LEFT
        )
        lbl_desc.pack(anchor="w", padx=20, pady=(0, 15))
        
        try:
            self.topo_img = tk.PhotoImage(file=img_path)
            img_label = tk.Label(dialog, image=self.topo_img, bg=BG_TEXT, bd=1, relief="solid")
            img_label.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 15))
        except Exception as e:
            lbl_err = tk.Label(dialog, text=f"Failed to load topology image: {e}", font=(FONT_FAMILY, 10), fg=ACCENT_RED, bg=BG_CARD)
            lbl_err.pack(pady=20)

    def show_stp_live_map(self, stp_data, lldp_data=None, trunk_data=None):
        dialog = tk.Toplevel(self.root)
        dialog.title("Live STP Topology Map")
        dialog.geometry("1000x750")
        dialog.configure(bg=BG_CARD)
        
        lbl_title = tk.Label(dialog, text="Live Spanning Tree Protocol (STP) State", font=(FONT_FAMILY, 12, "bold"), fg=ACCENT_BLUE, bg=BG_CARD)
        lbl_title.pack(anchor="w", padx=20, pady=10)
        
        # Legend
        legend_frame = tk.Frame(dialog, bg=BG_CARD)
        legend_frame.pack(fill=tk.X, padx=20, pady=5)
        
        def add_legend(parent, color, text):
            f = tk.Frame(parent, bg=BG_CARD)
            f.pack(side=tk.LEFT, padx=10)
            c = tk.Canvas(f, width=30, height=20, bg=BG_CARD, highlightthickness=0)
            c.pack(side=tk.LEFT)
            if color == "#f38ba8":
                c.create_line(0, 10, 30, 10, fill=color, width=3, dash=(5, 3))
                c.create_oval(15-5, 10-5, 15+5, 10+5, fill=color)
            elif color == "#a6e3a1":
                c.create_line(0, 10, 30, 10, fill=color, width=3)
                c.create_oval(15-5, 10-5, 15+5, 10+5, fill=color)
            else:
                c.create_line(0, 10, 30, 10, fill=color, width=3)
            tk.Label(f, text=text, fg=FG_MAIN, bg=BG_CARD).pack(side=tk.LEFT, padx=5)
            
        add_legend(legend_frame, "#a6e3a1", "Root Port")
        add_legend(legend_frame, "#89b4fa", "Designated (Forwarding)")
        add_legend(legend_frame, "#f38ba8", "Discarding (Blocked)")
        add_legend(legend_frame, "#45475a", "Unknown / Disabled")
        
        frame_canvas = tk.Frame(dialog, bg=BG_MAIN, highlightthickness=1, highlightbackground="#45475a")
        frame_canvas.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
        
        canvas = tk.Canvas(frame_canvas, bg=BG_MAIN, highlightthickness=0)
        canvas.pack(fill=tk.BOTH, expand=True)
        
        nodes = {}
        links = []
        trunk_map = {}
        
        if lldp_data:
            # Build dynamic topology based on scanned LLDP data
            ip_to_host = {}
            for item in lldp_data:
                ip_to_host[item["ip"]] = item["host"]
                
            def norm(name):
                return self.normalize_hostname(name) if hasattr(self, 'normalize_hostname') else name.split('.')[0]
                
            norm_to_host = {norm(h): h for h in ip_to_host.values()}
            
            import networkx as nx
            G = nx.Graph()
            for host in ip_to_host.values():
                G.add_node(host)
                
            added_links = set()
            for item in lldp_data:
                h1 = item["host"]
                n_host = norm(item["neighbor_host"])
                h2 = norm_to_host.get(n_host)
                if not h2:
                    h2 = item["neighbor_host"]
                    G.add_node(h2)
                    
                p1 = item["local_port"]
                p2 = item["neighbor_port"]
                
                link_sig = tuple(sorted([f"{h1}:{p1}", f"{h2}:{p2}"]))
                if link_sig not in added_links:
                    G.add_edge(h1, h2)
                    links.append((h1, h2, p1, p2))
                    added_links.add(link_sig)
                    
            # Auto-position layout
            pos = nx.spring_layout(G, k=1.5, iterations=150)
            if pos:
                min_x = min(p[0] for p in pos.values())
                max_x = max(p[0] for p in pos.values())
                min_y = min(p[1] for p in pos.values())
                max_y = max(p[1] for p in pos.values())
                
                if max_x == min_x: max_x = min_x + 1
                if max_y == min_y: max_y = min_y + 1
                
                for node_name, (x, y) in pos.items():
                    norm_x = (x - min_x) / (max_x - min_x)
                    norm_y = (y - min_y) / (max_y - min_y)
                    # Scale to fit comfortably in 1000x750 canvas
                    nodes[node_name] = {"ip": "", "x": 100 + norm_x * 750, "y": 100 + norm_y * 500}
                    
            trunk_map = trunk_data or {}
        else:
            # Fallback to loading topology from database
            try:
                import sqlite3
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()
                
                scan_n = getattr(self, 'scan_name', 'Current List')
                cursor.execute("SELECT host, ip, x, y FROM topology_nodes WHERE scan_name=?", (scan_n,))
                nodes = {row[0]: {"ip": row[1], "x": row[2], "y": row[3]} for row in cursor.fetchall()}
                
                cursor.execute("SELECT node1, node2, node1_port, node2_port FROM topology_links WHERE scan_name=?", (scan_n,))
                links = cursor.fetchall()
                
                cursor.execute("SELECT ip, name, active_ports FROM trunks WHERE scan_name=?", (scan_n,))
                trunks_data = cursor.fetchall()
                
                for t_ip, t_name, t_ports in trunks_data:
                    t_host = next((h for h, d in nodes.items() if d["ip"] == t_ip), None)
                    if t_host and t_ports:
                        if t_host not in trunk_map:
                            trunk_map[t_host] = {}
                        for p in str(t_ports).split(','):
                            trunk_map[t_host][p.strip()] = t_name
                conn.close()
            except Exception as e:
                messagebox.showerror("DB Error", f"Failed to load topology: {e}")
                return
            
        # Draw links with STP state
        for n1_host, n2_host, p1, p2 in links:
            if n1_host in nodes and n2_host in nodes:
                x1, y1 = nodes[n1_host]["x"] * zoom, nodes[n1_host]["y"] * zoom
                x2, y2 = nodes[n2_host]["x"] * zoom, nodes[n2_host]["y"] * zoom
                
                n1_state = stp_data.get(n1_host, {}).get(p1, {})
                n2_state = stp_data.get(n2_host, {}).get(p2, {})
                
                # Resolve physical ports to trunks if needed
                if not n1_state and n1_host in trunk_map and p1 in trunk_map[n1_host]:
                    t_name = trunk_map[n1_host][p1].replace("PO", "P0") # Handle O vs 0 typo
                    for stp_p, state in stp_data.get(n1_host, {}).items():
                        clean_stp = stp_p.rstrip('>')
                        if t_name.startswith(clean_stp) or clean_stp.startswith(t_name):
                            n1_state = state
                            break
                            
                if not n2_state and n2_host in trunk_map and p2 in trunk_map[n2_host]:
                    t_name = trunk_map[n2_host][p2].replace("PO", "P0")
                    for stp_p, state in stp_data.get(n2_host, {}).items():
                        clean_stp = stp_p.rstrip('>')
                        if t_name.startswith(clean_stp) or clean_stp.startswith(t_name):
                            n2_state = state
                            break
                
                color = "#45475a"
                dash = None
                line_w = 2
                
                if n1_state.get('state') == 'DISCARDING' or n2_state.get('state') == 'DISCARDING' or n1_state.get('role') == 'Alternate' or n2_state.get('role') == 'Alternate':
                    color = "#f38ba8"
                    dash = (5, 5)
                    line_w = 3
                elif n1_state.get('role') == 'Root' or n2_state.get('role') == 'Root':
                    color = "#a6e3a1"
                    line_w = 3
                elif n1_state.get('state') == 'FORWARDING' or n2_state.get('state') == 'FORWARDING':
                    color = "#89b4fa"
                    line_w = 2
                    
                canvas.create_line(x1, y1, x2, y2, fill=color, width=line_w, dash=dash)
                
                def draw_indicator(px, py, cx, cy, state_dict):
                    import math
                    dx, dy = cx - px, cy - py
                    dist = math.hypot(dx, dy)
                    if dist > 0:
                        ox, oy = px + (dx/dist)*30, py + (dy/dist)*30
                        if state_dict.get('state') == 'DISCARDING' or state_dict.get('role') == 'Alternate':
                            canvas.create_oval(ox-5, oy-5, ox+5, oy+5, fill="#f38ba8", outline=BG_MAIN)
                        elif state_dict.get('role') == 'Root':
                            canvas.create_oval(ox-5, oy-5, ox+5, oy+5, fill="#a6e3a1", outline=BG_MAIN)
                
                draw_indicator(x1, y1, x2, y2, n1_state)
                draw_indicator(x2, y2, x1, y1, n2_state)

        # Draw nodes
        for host, data in nodes.items():
            x, y = data["x"] * zoom, data["y"] * zoom
            canvas.create_oval(x-18, y-18, x+18, y+18, fill="#1e1e2e", outline=ACCENT_BLUE, width=2)
            canvas.create_text(x, y+25, text=host, fill=FG_MAIN, font=(FONT_FAMILY, 9, "bold"))

    def init_sqlite_db(self):
        import os
        try:
            if os.path.exists(self.db_path):
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()
                try:
                    cursor.execute("SELECT scan_name FROM devices LIMIT 1")
                    conn.close()
                except sqlite3.OperationalError:
                    conn.close()
                    try:
                        os.remove(self.db_path)
                    except Exception:
                        pass
        except Exception:
            pass

        # Ensure prtg_group exists if DB was already created
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            try:
                cursor.execute("ALTER TABLE devices ADD COLUMN prtg_group TEXT")
            except sqlite3.OperationalError:
                pass
            conn.commit()
            conn.close()
        except Exception:
            pass

        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS devices (
                    scan_name TEXT,
                    ip TEXT,
                    host TEXT,
                    device_type TEXT,
                    PRIMARY KEY (scan_name, ip)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS interfaces (
                    scan_name TEXT,
                    ip TEXT,
                    name TEXT,
                    ip_addr TEXT,
                    netmask TEXT,
                    vlanid INTEGER,
                    PRIMARY KEY (scan_name, ip, name)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS vlans (
                    scan_name TEXT,
                    ip TEXT,
                    vlanid INTEGER,
                    description TEXT,
                    PRIMARY KEY (scan_name, ip, vlanid)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS trunks (
                    scan_name TEXT,
                    ip TEXT,
                    name TEXT,
                    allowed_vlans TEXT,
                    active_ports TEXT,
                    blocked_ports TEXT,
                    stp_state TEXT,
                    PRIMARY KEY (scan_name, ip, name)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS ospf_interfaces (
                    scan_name TEXT,
                    ip TEXT,
                    name TEXT,
                    ip_addr TEXT,
                    cost INTEGER,
                    state TEXT,
                    type TEXT,
                    neighbors TEXT,
                    PRIMARY KEY (scan_name, ip, name)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS ospf_neighbors (
                    scan_name TEXT,
                    ip TEXT,
                    neigh_id TEXT,
                    priority INTEGER,
                    state TEXT,
                    up_time TEXT,
                    dead_time TEXT,
                    address TEXT,
                    local_interface TEXT,
                    PRIMARY KEY (scan_name, ip, neigh_id, local_interface)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS arp (
                    scan_name TEXT,
                    ip TEXT,
                    arp_ip TEXT,
                    mac TEXT,
                    interface TEXT,
                    PRIMARY KEY (scan_name, ip, arp_ip)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS routes (
                    scan_name TEXT,
                    ip TEXT,
                    code TEXT,
                    destination TEXT,
                    gateway TEXT,
                    interface TEXT,
                    PRIMARY KEY (scan_name, ip, destination, gateway)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS topology_nodes (
                    scan_name TEXT,
                    host TEXT,
                    ip TEXT,
                    x REAL,
                    y REAL,
                    PRIMARY KEY (scan_name, host)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS topology_links (
                    scan_name TEXT,
                    link_id TEXT,
                    node1 TEXT,
                    node2 TEXT,
                    description TEXT,
                    PRIMARY KEY (scan_name, link_id)
                )
            """)
            
            # Dynamically add the new port columns if they are not present
            try:
                cursor.execute("PRAGMA table_info(topology_links)")
                columns = [info[1] for info in cursor.fetchall()]
                new_cols = [
                    ("node1_port", "TEXT"),
                    ("node2_port", "TEXT"),
                    ("node1_active_ports", "TEXT"),
                    ("node2_active_ports", "TEXT")
                ]
                for col_name, col_type in new_cols:
                    if col_name not in columns:
                        cursor.execute(f"ALTER TABLE topology_links ADD COLUMN {col_name} {col_type}")
            except Exception as e_alter:
                print(f"Failed to alter topology_links: {e_alter}")
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS mac_table (
                    scan_name TEXT,
                    ip TEXT,
                    mac TEXT,
                    vlanid INTEGER,
                    type TEXT,
                    port TEXT,
                    PRIMARY KEY (scan_name, ip, mac, port)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS vrrp (
                    scan_name TEXT,
                    ip TEXT,
                    interface TEXT,
                    vrid INTEGER,
                    vrip TEXT,
                    priority INTEGER,
                    state TEXT,
                    vrmac TEXT,
                    PRIMARY KEY (scan_name, ip, interface, vrid)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS lldp_neighbors (
                    scan_name TEXT,
                    ip TEXT,
                    local_port TEXT,
                    neighbor_host TEXT,
                    neighbor_port TEXT,
                    PRIMARY KEY (scan_name, ip, local_port)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS device_backups (
                    scan_name TEXT,
                    ip TEXT,
                    config TEXT,
                    PRIMARY KEY (scan_name, ip)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS sfp_optical_power (
                    ip TEXT,
                    host TEXT,
                    port_name TEXT,
                    lane TEXT,
                    module_type TEXT,
                    transceiver TEXT,
                    vendor TEXT,
                    part_number TEXT,
                    serial TEXT,
                    description TEXT,
                    temp_c REAL,
                    voltage_v REAL,
                    bias_ma REAL,
                    tx_dbm REAL,
                    rx_dbm REAL,
                    status TEXT,
                    severity TEXT,
                    scanned_at TEXT,
                    PRIMARY KEY (ip, port_name, lane)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS physical_ports (
                    scan_name TEXT,
                    ip TEXT,
                    port_name TEXT,
                    status TEXT,
                    description TEXT,
                    speed TEXT,
                    PRIMARY KEY (scan_name, ip, port_name)
                )
            """)
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"Failed to initialize SQLite DB: {e}")

    def sync_devices_to_db(self):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            for ip, host in self.devices:
                # INSERT OR IGNORE: only inserts new rows, never overwrites existing ones
                # This preserves prtg_group (and any other metadata) on existing rows
                cursor.execute("INSERT OR IGNORE INTO devices (scan_name, ip, host) VALUES (?, ?, ?)", ("Current List", ip, host))
                # Separately update host name in case it changed, but never touch prtg_group
                cursor.execute("UPDATE devices SET host = ? WHERE scan_name = ? AND ip = ?", (host, "Current List", ip))
            conn.commit()
            conn.close()
            self.update_db_scan_dropdown()
        except Exception as e:
            self.log(f"[ERROR] Failed to sync devices list to DB: {e}\n")

    def create_treeview_with_scrollbars(self, parent, columns, show="headings"):
        frame = tk.Frame(parent, bg=BG_CARD)
        
        tree = ttk.Treeview(frame, columns=columns, show=show)
        
        vsb = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=tree.yview)
        hsb = ttk.Scrollbar(frame, orient=tk.HORIZONTAL, command=tree.xview)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        
        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        
        frame.pack(fill=tk.BOTH, expand=True)
        return tree, frame

    def create_scrollable_tab(self, tab_text):
        tab_container = tk.Frame(self.notebook, bg=BG_CARD)
        self.notebook.add(tab_container, text=tab_text)
        
        canvas = tk.Canvas(tab_container, borderwidth=0, highlightthickness=0, bg=BG_CARD)
        vsb = ttk.Scrollbar(tab_container, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        content_frame = tk.Frame(canvas, bg=BG_CARD)
        content_frame_id = canvas.create_window((0, 0), window=content_frame, anchor="nw")
        
        def on_frame_configure(event):
            canvas.configure(scrollregion=canvas.bbox("all"))
            
        content_frame.bind("<Configure>", on_frame_configure)
        
        def on_canvas_configure(event):
            canvas.itemconfig(content_frame_id, width=event.width)
            
        canvas.bind("<Configure>", on_canvas_configure)
        
        return content_frame

    def bind_global_mousewheel(self):
        def _on_mousewheel(event):
            if not event.widget:
                return
            if isinstance(event.widget, (tk.Text, tk.Listbox, ttk.Treeview)):
                return
            
            widget = event.widget
            while widget:
                if isinstance(widget, tk.Canvas):
                    widget.yview_scroll(int(-1 * (event.delta / 120)), "units")
                    break
                widget = getattr(widget, "master", None)
                
        self.root.bind_all("<MouseWheel>", _on_mousewheel)

    def setup_db_tab(self):
        tab = tk.Frame(self.notebook, bg=BG_CARD)
        self.notebook.add(tab, text=" Switch DB Browser ")
        
        lbl_title = tk.Label(tab, text="Central Switch Config Database", font=(FONT_FAMILY, 12, "bold"), fg=FG_MAIN, bg=BG_CARD)
        lbl_title.pack(anchor="w", pady=(15, 10), padx=20)
        
        form_frame = tk.Frame(tab, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        form_frame.pack(fill=tk.X, padx=20, pady=5, ipady=10)
        
        # Scan Selection
        lbl_scan = tk.Label(form_frame, text="Scan/Database:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_scan.pack(side=tk.LEFT, padx=(15, 5), pady=10)
        
        self.cb_db_scan = ttk.Combobox(form_frame, width=22, state="readonly")
        self.cb_db_scan.pack(side=tk.LEFT, padx=5, pady=10)
        self.cb_db_scan.bind("<<ComboboxSelected>>", self.on_db_scan_selected)
        
        btn_load_scan = ttk.Button(form_frame, text="Load Database", style="Modern.TButton", command=self.run_db_search)
        btn_load_scan.pack(side=tk.LEFT, padx=5, pady=10)
        
        lbl_cat = tk.Label(form_frame, text="Category:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_cat.pack(side=tk.LEFT, padx=(15, 5), pady=10)
        
        self.cb_db_category = ttk.Combobox(
            form_frame, 
            values=["Physical Ports", "L3 Interfaces", "L2 VLANs", "L2 Trunks", "OSPF Interfaces", "OSPF Neighbors", "ARP Table", "Routing Table", "VRRP Diagnostics", "LLDP Neighbors", "Switches/Devices", "Config Backups"],
            width=18, 
            state="readonly"
        )
        self.cb_db_category.pack(side=tk.LEFT, padx=5, pady=10)
        self.cb_db_category.set("L3 Interfaces")
        self.cb_db_category.bind("<<ComboboxSelected>>", self.on_db_category_change)
        
        lbl_search = tk.Label(form_frame, text="Search:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_search.pack(side=tk.LEFT, padx=(15, 5), pady=10)
        
        self.entry_db_search = tk.Entry(form_frame, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10), width=20)
        self.entry_db_search.pack(side=tk.LEFT, padx=5, pady=10)
        self.entry_db_search.bind("<Return>", lambda e: self.run_db_search())
        self.entry_db_search.bind("<KeyRelease>", lambda e: self.run_db_search())
        
        btn_search = ttk.Button(form_frame, text="Search", style="Modern.TButton", command=self.run_db_search)
        btn_search.pack(side=tk.LEFT, padx=5, pady=10)
        
        btn_sync = ttk.Button(form_frame, text="Sync Selected Switches to DB", style="Action.TButton", command=self.run_db_sync)
        btn_sync.pack(side=tk.RIGHT, padx=15, pady=10)
        
        btn_backup = ttk.Button(form_frame, text="Extract Backup", style="Action.TButton", command=self.extract_db_backup)
        btn_backup.pack(side=tk.RIGHT, padx=5, pady=10)
        
        btn_export_ai = ttk.Button(form_frame, text="Export AI Context", style="Action.TButton", command=lambda: self.export_ai_agent_context())
        btn_export_ai.pack(side=tk.RIGHT, padx=5, pady=10)
        
        grid_frame = tk.Frame(tab, bg=BG_CARD)
        grid_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=(10, 15))
        
        self.db_table, _ = self.create_treeview_with_scrollbars(grid_frame, ("ip", "name", "ip_addr", "netmask", "vlanid"))
        
        self.update_db_scan_dropdown()
        
        self.on_db_category_change()

    def on_db_category_change(self, event=None):
        category = self.cb_db_category.get()
        mappings = {
            "Physical Ports": {
                "table": "physical_ports",
                "cols": ("ip", "port_name", "status", "speed", "description"),
                "headings": ("Switch IP", "Port Name", "Link Status", "Speed", "Description")
            },
            "L3 Interfaces": {
                "table": "interfaces",
                "cols": ("ip", "name", "ip_addr", "netmask", "vlanid"),
                "headings": ("Switch IP", "Interface Name", "IP Address", "Netmask", "VLAN ID")
            },
            "L2 VLANs": {
                "table": "vlans",
                "cols": ("ip", "vlanid", "description"),
                "headings": ("Switch IP", "VLAN ID", "Description")
            },
            "L2 Trunks": {
                "table": "trunks",
                "cols": ("ip", "name", "allowed_vlans", "active_ports", "blocked_ports", "stp_state"),
                "headings": ("Switch IP", "Trunk Name", "Allowed VLANs", "Active Ports", "Blocked Ports", "STP State")
            },
            "OSPF Interfaces": {
                "table": "ospf_interfaces",
                "cols": ("ip", "name", "ip_addr", "cost", "state", "type", "neighbors"),
                "headings": ("Switch IP", "Interface Name", "IP Address", "Cost", "State", "Network Type", "Neighbors")
            },
            "OSPF Neighbors": {
                "table": "ospf_neighbors",
                "cols": ("ip", "neigh_id", "priority", "state", "up_time", "dead_time", "address", "local_interface"),
                "headings": ("Switch IP", "Neighbor ID", "Priority", "State", "Up Time", "Dead Time", "IP Address", "Local Interface")
            },
            "ARP Table": {
                "table": "arp",
                "cols": ("ip", "arp_ip", "mac", "interface"),
                "headings": ("Switch IP", "IP Address", "MAC Address", "Interface")
            },
            "Routing Table": {
                "table": "routes",
                "cols": ("ip", "code", "destination", "gateway", "interface"),
                "headings": ("Switch IP", "Code", "Destination", "Gateway", "Interface")
            },
            "VRRP Diagnostics": {
                "table": "vrrp",
                "cols": ("ip", "interface", "vrid", "vrip", "priority", "state", "vrmac"),
                "headings": ("Switch IP", "Interface", "VRID", "Virtual IP", "Priority", "State", "Virtual MAC")
            },
            "LLDP Neighbors": {
                "table": "lldp_neighbors",
                "cols": ("ip", "local_port", "neighbor_host", "neighbor_port"),
                "headings": ("Switch IP", "Local Port", "Neighbor Host", "Neighbor Port")
            },
            "Switches/Devices": {
                "table": "devices",
                "cols": ("ip", "host"),
                "headings": ("Switch IP", "Hostname")
            },
            "Config Backups": {
                "table": "device_backups",
                "cols": ("ip", "size", "config"),
                "headings": ("Switch IP", "Backup Size", "Configuration Snippet")
            }
        }
        
        info = mappings.get(category)
        if not info:
            return
            
        self.db_table.configure(columns=info["cols"])
        self.db_table.configure(show="headings")
        
        for col, heading in zip(info["cols"], info["headings"]):
            self.db_table.heading(col, text=heading, command=lambda c=col: self.sort_treeview(self.db_table, c, False))
            if col == "ip":
                self.db_table.column(col, width=120, anchor="center")
            elif col in ("allowed_vlans", "active_ports", "blocked_ports", "description", "local_interface", "config"):
                self.db_table.column(col, width=280, anchor="w" if col == "config" else "center")
            else:
                self.db_table.column(col, width=110, anchor="center")
                
        self.run_db_search()

    def run_db_search(self):
        category = self.cb_db_category.get()
        search_query = self.entry_db_search.get().strip()
        selected_scan = self.cb_db_scan.get().strip()
        
        if not selected_scan:
            self.db_table.delete(*self.db_table.get_children())
            return
            
        mappings = {
            "Physical Ports": {
                "table": "physical_ports",
                "cols": ["ip", "port_name", "status", "speed", "description"]
            },
            "L3 Interfaces": {
                "table": "interfaces",
                "cols": ["ip", "name", "ip_addr", "netmask", "vlanid"]
            },
            "L2 VLANs": {
                "table": "vlans",
                "cols": ["ip", "vlanid", "description"]
            },
            "L2 Trunks": {
                "table": "trunks",
                "cols": ["ip", "name", "allowed_vlans", "active_ports", "blocked_ports", "stp_state"]
            },
            "OSPF Interfaces": {
                "table": "ospf_interfaces",
                "cols": ["ip", "name", "ip_addr", "cost", "state", "type", "neighbors"]
            },
            "OSPF Neighbors": {
                "table": "ospf_neighbors",
                "cols": ["ip", "neigh_id", "priority", "state", "up_time", "dead_time", "address", "local_interface"]
            },
            "ARP Table": {
                "table": "arp",
                "cols": ["ip", "arp_ip", "mac", "interface"]
            },
            "Routing Table": {
                "table": "routes",
                "cols": ["ip", "code", "destination", "gateway", "interface"]
            },
            "VRRP Diagnostics": {
                "table": "vrrp",
                "cols": ["ip", "interface", "vrid", "vrip", "priority", "state", "vrmac"]
            },
            "LLDP Neighbors": {
                "table": "lldp_neighbors",
                "cols": ["ip", "local_port", "neighbor_host", "neighbor_port"]
            },
            "Switches/Devices": {
                "table": "devices",
                "cols": ["ip", "host"]
            },
            "Config Backups": {
                "table": "device_backups",
                "cols": ["ip", "config"]
            }
        }
        
        info = mappings.get(category)
        if not info:
            return
            
        table = info["table"]
        cols = info["cols"]
        
        self.db_table.delete(*self.db_table.get_children())
        
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            sql = f"SELECT {', '.join(cols)} FROM {table} WHERE scan_name = ?"
            params = [selected_scan]
            if search_query:
                conditions = []
                for col in cols:
                    conditions.append(f"CAST({col} AS TEXT) LIKE ?")
                    params.append(f"%{search_query}%")
                sql += " AND (" + " OR ".join(conditions) + ")"
                
            cursor.execute(sql, params)
            rows = cursor.fetchall()
            conn.close()
            
            for row in rows:
                if category == "Config Backups":
                    ip, config_text = row[0], row[1] or ""
                    size_kb = len(config_text) / 1024.0
                    lines_count = len(config_text.splitlines())
                    snippet_lines = [line.strip() for line in config_text.splitlines() if line.strip()][:3]
                    snippet_str = "; ".join(snippet_lines)
                    display_row = (ip, f"{size_kb:.2f} KB ({lines_count} lines)", snippet_str)
                    self.db_table.insert("", tk.END, values=display_row)
                else:
                    self.db_table.insert("", tk.END, values=row)
                
        except Exception as e:
            self.log(f"[ERROR] Failed to query database: {e}\n")

    def update_all_scan_dropdowns(self):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT scan_name FROM devices ORDER BY scan_name DESC")
            scans = [r[0] for r in cursor.fetchall()]
            conn.close()
            
            current_scan = None
            for cb_attr in ['cb_mind_scan', 'cb_map_scan', 'cb_db_scan', 'cb_live_map_scan']:
                if hasattr(self, cb_attr):
                    val = getattr(self, cb_attr).get()
                    if val and val in scans:
                        current_scan = val
                        break
            
            if not current_scan and scans:
                current_scan = scans[0]
                
            for cb_attr in ['cb_db_scan', 'cb_mind_scan', 'cb_map_scan', 'cb_live_map_scan']:
                if hasattr(self, cb_attr):
                    cb = getattr(self, cb_attr)
                    cb['values'] = scans
                    if current_scan:
                        cb.set(current_scan)
                    else:
                        cb.set("")
        except Exception as e:
            print(f"Failed to update scan dropdowns: {e}")

    def update_db_scan_dropdown(self):
        self.update_all_scan_dropdowns()

    def setup_network_mind_tab(self):
        tab = tk.Frame(self.notebook, bg=BG_CARD)
        self.notebook.add(tab, text=" Network Mind ")
        
        top_bar = tk.Frame(tab, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        top_bar.pack(fill=tk.X, padx=20, pady=10, ipady=5)
        
        lbl_scan = tk.Label(top_bar, text="Target Scan:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_scan.pack(side=tk.LEFT, padx=15, pady=10)
        
        self.cb_mind_scan = ttk.Combobox(top_bar, width=25, state="readonly")
        self.cb_mind_scan.pack(side=tk.LEFT, padx=5, pady=10)
        self.cb_mind_scan.bind("<<ComboboxSelected>>", self.on_mind_scan_selected)
        
        btn_load = ttk.Button(top_bar, text="Load Data", style="Modern.TButton", command=self.load_mind_data)
        btn_load.pack(side=tk.LEFT, padx=10, pady=10)
        
        btn_diag = ttk.Button(top_bar, text="Run Full Diagnostics Check", style="Action.TButton", command=self.run_mind_full_diagnostics)
        btn_diag.pack(side=tk.LEFT, padx=15, pady=10)
        
        btn_gemini = ttk.Button(top_bar, text="Gemini AI Check", style="Action.TButton", command=self.run_gemini_check)
        btn_gemini.pack(side=tk.LEFT, padx=10, pady=10)
        
        btn_live_check = ttk.Button(top_bar, text="Live Switch Check", style="Action.TButton", command=self.show_live_device_check_dialog)
        btn_live_check.pack(side=tk.LEFT, padx=10, pady=10)
        
        btn_compare = ttk.Button(top_bar, text="Compare Live vs DB", style="Action.TButton", command=self.show_live_compare_dialog)
        btn_compare.pack(side=tk.LEFT, padx=10, pady=10)
        
        btn_export = ttk.Button(top_bar, text="Export Report", style="Modern.TButton", command=self.export_mind_anomalies_csv)
        btn_export.pack(side=tk.LEFT, padx=10, pady=10)
        
        # AI Connection Status Indicator
        self.lbl_ai_status = tk.Label(top_bar, text="AI: Checking...", font=(FONT_FAMILY, 10, "bold"), fg=FG_MUTED, bg="#2d2d3f")
        self.lbl_ai_status.pack(side=tk.RIGHT, padx=15, pady=10)
        
        self.btn_ai_config = ttk.Button(top_bar, text="Configure AI Key", style="Modern.TButton", command=self.show_ai_config_dialog)
        self.btn_ai_config.pack(side=tk.RIGHT, padx=10, pady=10)

        
        paned = ttk.Panedwindow(tab, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 15))
        
        left_frame = tk.Frame(paned, bg=BG_CARD)
        paned.add(left_frame, weight=2)
        
        lbl_left = tk.Label(left_frame, text="Detected Network Anomalies", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg=BG_CARD)
        lbl_left.pack(anchor="w", pady=(0, 5))
        
        self.mind_issues_table, _ = self.create_treeview_with_scrollbars(left_frame, ("severity", "category", "description"))
        self.mind_issues_table.heading("severity", text="Severity")
        self.mind_issues_table.heading("category", text="Category")
        self.mind_issues_table.heading("description", text="Audit Finding Detail")
        self.mind_issues_table.column("severity", width=80, anchor="center")
        self.mind_issues_table.column("category", width=120, anchor="center")
        self.mind_issues_table.column("description", width=300, anchor="w")
        
        right_frame = tk.Frame(paned, bg=BG_CARD)
        paned.add(right_frame, weight=3)
        
        lbl_right = tk.Label(right_frame, text="Ask Network Mind Agent", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg=BG_CARD)
        lbl_right.pack(anchor="w", pady=(0, 5))
        
        chat_container = tk.Frame(right_frame, bg=BG_TEXT, highlightthickness=1, highlightbackground="#313244")
        
        self.mind_chat_text = scrolledtext.ScrolledText(chat_container, wrap=tk.WORD, font=(FONT_FAMILY, 10), bg=BG_TEXT, fg=FG_MAIN, bd=0)
        self.mind_chat_text.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        self.mind_chat_text.tag_config("user", foreground=ACCENT_BLUE, font=(FONT_FAMILY, 10, "bold"))
        self.mind_chat_text.tag_config("agent", foreground=ACCENT_GREEN, font=(FONT_FAMILY, 10, "bold"))
        self.mind_chat_text.tag_config("critical", foreground=ACCENT_RED, font=(FONT_FAMILY, 10, "bold"))
        self.mind_chat_text.tag_config("warning", foreground="#FFB86C", font=(FONT_FAMILY, 10, "bold"))
        self.mind_chat_text.tag_config("success", foreground=ACCENT_GREEN)
        self.mind_chat_text.tag_config("info", foreground=FG_MUTED)
        
        input_bar = tk.Frame(right_frame, bg=BG_CARD)
        
        self.entry_mind_query = tk.Entry(input_bar, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 11))
        self.entry_mind_query.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6)
        self.entry_mind_query.bind("<Return>", lambda e: self.send_mind_query())
        
        btn_send = ttk.Button(input_bar, text="Ask Agent", style="Action.TButton", command=self.send_mind_query)
        btn_send.pack(side=tk.RIGHT, padx=(5, 0))
        
        suggest_frame = tk.Frame(right_frame, bg=BG_CARD)
        
        btn_s1 = tk.Button(suggest_frame, text="Audit Trunks", font=(FONT_FAMILY, 8), bg="#313244", fg=FG_MAIN, bd=0, padx=8, pady=3,
                           command=lambda: self.entry_mind_query.delete(0, tk.END) or self.entry_mind_query.insert(0, "vlan issues") or self.send_mind_query())
        btn_s1.pack(side=tk.LEFT, padx=2)
        
        btn_s2 = tk.Button(suggest_frame, text="OSPF Health", font=(FONT_FAMILY, 8), bg="#313244", fg=FG_MAIN, bd=0, padx=8, pady=3,
                           command=lambda: self.entry_mind_query.delete(0, tk.END) or self.entry_mind_query.insert(0, "ospf status") or self.send_mind_query())
        btn_s2.pack(side=tk.LEFT, padx=2)
        
        btn_s3 = tk.Button(suggest_frame, text="IP Conflicts", font=(FONT_FAMILY, 8), bg="#313244", fg=FG_MAIN, bd=0, padx=8, pady=3,
                           command=lambda: self.entry_mind_query.delete(0, tk.END) or self.entry_mind_query.insert(0, "subnet conflicts") or self.send_mind_query())
        btn_s3.pack(side=tk.LEFT, padx=2)

        # Pack bottom frames first (bottom-to-top layout)
        suggest_frame.pack(side=tk.BOTTOM, fill=tk.X, pady=(5, 0))
        input_bar.pack(side=tk.BOTTOM, fill=tk.X, pady=(10, 0))
        
        # Pack the expanding chat container in the remaining central space
        chat_container.pack(fill=tk.BOTH, expand=True)

        self.update_mind_scan_dropdown()
        self.mind_welcome_message()
        self.update_ai_connection_status()

    def update_mind_scan_dropdown(self):
        self.update_all_scan_dropdowns()

    def mind_welcome_message(self):
        self.mind_chat_text.config(state=tk.NORMAL)
        self.mind_chat_text.delete(1.0, tk.END)
        self.mind_chat_text.insert(tk.END, "[Mind] Network Mind Agent:\n", "agent")
        self.mind_chat_text.insert(tk.END, "Welcome to the Network Mind Operations & Troubleshooting console!\n\n")
        self.mind_chat_text.insert(tk.END, "I automatically analyze switch configurations from the selected database scan to identify:\n")
        self.mind_chat_text.insert(tk.END, "  * VLAN Trunk Allowed VLAN mismatches\n")
        self.mind_chat_text.insert(tk.END, "  * STP Blocked Ports / Loop issues\n")
        self.mind_chat_text.insert(tk.END, "  * Suboptimal OSPF Neighbor Adjacency states\n")
        self.mind_chat_text.insert(tk.END, "  * Subnet mismatch and IP conflicts\n\n")
        self.mind_chat_text.insert(tk.END, "-> Select a target scan at the top and click 'Load Data' or type a query below (e.g. 'path from SITE-A-CORESW to SITE-B-CORESW') to troubleshoot paths.\n")
        self.mind_chat_text.insert(tk.END, "-"*50 + "\n\n")
        self.mind_chat_text.config(state=tk.DISABLED)

    def setup_network_map_tab(self):
        tab = tk.Frame(self.notebook, bg=BG_CARD)
        self.notebook.add(tab, text=" Network Map ")
        
        self.map_nodes = {}
        self.map_links = []
        self.map_mode = "select"
        self.selected_node_for_link = None
        self.selected_link_idx = None
        self.selected_node_host = None
        
        top_bar = tk.Frame(tab, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        top_bar.pack(fill=tk.X, padx=20, pady=10, ipady=5)
        
        lbl_scan = tk.Label(top_bar, text="Target Scan:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_scan.pack(side=tk.LEFT, padx=15, pady=10)
        
        self.cb_map_scan = ttk.Combobox(top_bar, width=25, state="readonly")
        self.cb_map_scan.pack(side=tk.LEFT, padx=5, pady=10)
        self.cb_map_scan.bind("<<ComboboxSelected>>", self.on_map_scan_selected)
        
        btn_load = ttk.Button(top_bar, text="Load Map", style="Modern.TButton", command=self.load_map_from_db)
        btn_load.pack(side=tk.LEFT, padx=5, pady=10)
        
        # Zoom Controls
        btn_zoom_out = ttk.Button(top_bar, text=" - ", width=3, style="Modern.TButton", command=self.zoom_out)
        btn_zoom_out.pack(side=tk.LEFT, padx=(10, 2), pady=10)
        
        self.lbl_zoom_pct = tk.Label(top_bar, text="Zoom: 100%", font=(FONT_FAMILY, 9, "bold"), fg=FG_MUTED, bg="#2d2d3f", width=10)
        self.lbl_zoom_pct.pack(side=tk.LEFT, pady=10)
        
        btn_zoom_in = ttk.Button(top_bar, text=" + ", width=3, style="Modern.TButton", command=self.zoom_in)
        btn_zoom_in.pack(side=tk.LEFT, padx=(2, 10), pady=10)
        
        btn_auto = ttk.Button(top_bar, text="Auto-Generate from Scan", style="Action.TButton", command=self.auto_generate_map)
        btn_auto.pack(side=tk.LEFT, padx=5, pady=10)
        
        btn_autodraw = ttk.Button(top_bar, text="Auto-Draw from DB", style="Action.TButton", command=self.auto_draw_from_db)
        btn_autodraw.pack(side=tk.LEFT, padx=5, pady=10)
        
        btn_add = ttk.Button(top_bar, text="Add Switch", style="Modern.TButton", command=self.show_add_map_node_dialog)
        btn_add.pack(side=tk.LEFT, padx=5, pady=10)
        
        btn_connect = ttk.Button(top_bar, text="Connect Switches", style="Modern.TButton", command=self.enter_connect_mode)
        btn_connect.pack(side=tk.LEFT, padx=5, pady=10)
        
        btn_delete = ttk.Button(top_bar, text="Delete Selected", style="Modern.TButton", command=self.delete_selected_map_element)
        btn_delete.pack(side=tk.LEFT, padx=5, pady=10)
        
        btn_save = ttk.Button(top_bar, text="Save Topology", style="Action.TButton", command=self.save_map_to_db)
        btn_save.pack(side=tk.LEFT, padx=15, pady=10)
        
        btn_export = ttk.Button(top_bar, text="Export Topology", style="Modern.TButton", command=self.export_topology)
        btn_export.pack(side=tk.LEFT, padx=5, pady=10)
        
        btn_export_ai = ttk.Button(top_bar, text="Export AI Context", style="Action.TButton", command=lambda: self.export_ai_agent_context())
        btn_export_ai.pack(side=tk.LEFT, padx=5, pady=10)
        
        self.lbl_map_mode = tk.Label(top_bar, text="Mode: Select & Move", font=(FONT_FAMILY, 10, "bold"), fg=ACCENT_BLUE, bg="#2d2d3f")
        self.lbl_map_mode.pack(side=tk.RIGHT, padx=15, pady=10)
        
        canvas_frame = tk.Frame(tab, bg=BG_CARD)
        canvas_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 20))
        
        self.map_canvas = tk.Canvas(canvas_frame, bg="#1e1e2e", highlightthickness=1, highlightbackground="#45475a")
        vsb = ttk.Scrollbar(canvas_frame, orient=tk.VERTICAL, command=self.map_canvas.yview)
        hsb = ttk.Scrollbar(canvas_frame, orient=tk.HORIZONTAL, command=self.map_canvas.xview)
        self.map_canvas.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        
        self.map_canvas.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        
        canvas_frame.columnconfigure(0, weight=1)
        canvas_frame.rowconfigure(0, weight=1)
        
        self.map_canvas.configure(scrollregion=(0, 0, 1600, 1200))
        
        self.draw_canvas_grid()
        
        self.map_canvas.bind("<ButtonPress-1>", self.on_canvas_click)
        self.map_canvas.bind("<B1-Motion>", self.on_canvas_drag)
        self.map_canvas.bind("<ButtonRelease-1>", self.on_canvas_release)
        self.map_canvas.bind("<Double-Button-1>", self.on_canvas_double_click)
        
        # Enable MouseWheel scrolling (vertical & horizontal)
        self.map_canvas.bind("<MouseWheel>", lambda event: self.map_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units"))
        self.map_canvas.bind("<Shift-MouseWheel>", lambda event: self.map_canvas.xview_scroll(int(-1 * (event.delta / 120)), "units"))
        self.map_canvas.bind("<Control-MouseWheel>", self.on_canvas_zoom)
        
        self.update_map_scan_dropdown()


    def setup_secure_terminal_tab(self):
        tab = tk.Frame(self.notebook, bg=BG_CARD)
        self.notebook.add(tab, text=" SecureCRT Console ")
        
        # Top Bar for connection
        top_bar = tk.Frame(tab, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        top_bar.pack(fill=tk.X, padx=20, pady=10, ipady=5)
        
        lbl_dev = tk.Label(top_bar, text="Select Switch:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_dev.pack(side=tk.LEFT, padx=15, pady=10)
        
        # Editable so it can be searched SecureCRT-style: type to filter the list
        self.cb_term_device = ttk.Combobox(top_bar, width=30, state="normal")
        self.cb_term_device.pack(side=tk.LEFT, padx=5, pady=10)
        self._term_device_opts = []
        self._term_pop = None            # custom filter popup (Toplevel + Listbox)
        self._term_listbox = None
        self._term_hide_after = None
        self.cb_term_device.bind("<KeyRelease>", self.on_term_device_search)
        self.cb_term_device.bind("<FocusIn>", self._on_term_device_focus)
        self.cb_term_device.bind("<Return>", self.on_term_device_return)
        self.cb_term_device.bind("<Down>", self._term_popup_nav)
        self.cb_term_device.bind("<Up>", self._term_popup_nav)
        self.cb_term_device.bind("<Escape>", lambda e: self._hide_term_popup())
        self.cb_term_device.bind("<FocusOut>", self._on_term_device_focusout)
        
        self.btn_term_connect = ttk.Button(top_bar, text="Connect", style="Action.TButton", command=self.connect_terminal)
        self.btn_term_connect.pack(side=tk.LEFT, padx=5, pady=10)
        
        self.btn_term_disconnect = ttk.Button(top_bar, text="Disconnect (Close Tab)", style="Modern.TButton", command=self.disconnect_terminal)
        self.btn_term_disconnect.pack(side=tk.LEFT, padx=5, pady=10)

        # Colour palette picker + legend
        tk.Label(top_bar, text="Colors:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f").pack(side=tk.LEFT, padx=(20, 5), pady=10)
        self.term_palette_name = self.load_terminal_palette()
        self.cb_term_palette = ttk.Combobox(top_bar, width=20, state="readonly", values=list(TERM_PALETTES))
        self.cb_term_palette.set(self.term_palette_name)
        self.cb_term_palette.pack(side=tk.LEFT, padx=5, pady=10)
        self.cb_term_palette.bind("<<ComboboxSelected>>", self.on_terminal_palette_changed)

        legend = tk.Frame(top_bar, bg="#2d2d3f")
        legend.pack(side=tk.LEFT, padx=10, pady=10)
        self.term_legend_frame = legend
        top_bar.bind("<Configure>", self._reflow_term_topbar)
        top_bar.bind("<Map>", lambda e: self._reflow_term_topbar())   # reflow when the tab is first shown
        self.term_legend_labels = {}
        for key, label in TERM_HL_LEGEND:
            lbl = tk.Label(legend, text=label, font=("Consolas", 9, "bold"), padx=6, pady=1)
            lbl.pack(side=tk.LEFT, padx=2)
            self.term_legend_labels[key] = lbl
        self.update_terminal_legend()

        self.lbl_term_status = tk.Label(top_bar, text="Status: Select a switch and connect", font=(FONT_FAMILY, 10, "bold"), fg=FG_MUTED, bg="#2d2d3f")
        self.lbl_term_status.pack(side=tk.RIGHT, padx=15, pady=10)
        
        # Terminal display (Middle panel - Now a Notebook for multiple sessions)
        term_frame = tk.Frame(tab, bg="#1e1e2e", highlightthickness=1, highlightbackground="#313244")
        term_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 10))
        
        self.term_notebook = ttk.Notebook(term_frame, style="Modern.TNotebook")
        self.term_notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.term_notebook.bind("<<NotebookTabChanged>>", self.on_terminal_tab_changed)
        # MobaXterm-style tab strip: trailing "+" opens a session, middle-click closes one
        self._term_plus_tab = tk.Frame(self.term_notebook, bg="#1e1e2e")
        self.term_notebook.add(self._term_plus_tab, text="  +  ")
        self._term_prev_tab = None
        self.term_notebook.bind("<Button-1>", self.on_term_tab_click, add="+")
        self.term_notebook.bind("<Button-2>", self.on_term_tab_middle_click)
        
        # Bottom Button Bar (10 Colored Shortcut Buttons)
        button_bar_frame = tk.LabelFrame(tab, text=" SecureCRT Quick Actions Button Bar ", font=(FONT_FAMILY, 9, "bold"), fg=ACCENT_BLUE, bg=BG_CARD, bd=1, relief="solid")
        button_bar_frame.pack(fill=tk.X, padx=20, pady=(0, 15), ipady=5)
        
        shortcuts = [
            ('execute ping 8.8.8.8', 'Ping 8.8.8.8', '#f38ba8'),
            ('get switch physical-port', 'Ports Status', '#a6e3a1'),
            ('get system interface', 'IP Interfaces', '#89b4fa'),
            ('get router info ospf neighbor', 'OSPF Neighbors', '#f9e2af'),
            ('get router info ospf route', 'OSPF Routes', '#cba6f7'),
            ('get router info routing-table all', 'Routing Table', '#fab387'),
            ('get router info arp', 'ARP Table', '#89dceb'),
            ('get switch lldp neighbors-detail', 'LLDP Detail', '#94e2d5'),
            ('get switch modules status', 'SFP Status', '#b4befe'),
            (self.sfp_power_report, 'SFP Power', '#74c7ec'),
            ('get system status', 'System Status', '#eba0f2')
        ]

        for idx in range(len(shortcuts)):
            button_bar_frame.columnconfigure(idx, weight=1, uniform="equal")
            
        for idx, (cmd, label, bg_color) in enumerate(shortcuts):
            btn = tk.Button(
                button_bar_frame, 
                text=label,
                command=lambda c=cmd: c() if callable(c) else self.send_terminal_command(c),
                bg=bg_color,
                fg="#1e1e2e",
                activebackground="#cdd6f4",
                activeforeground="#1e1e2e",
                font=(FONT_FAMILY, 8, "bold"),
                bd=0,
                padx=5,
                pady=6,
                cursor="hand2"
            )
            btn.grid(row=0, column=idx, padx=3, pady=5, sticky="ew")

    def _is_plus_tab(self, tab_id):
        plus = getattr(self, "_term_plus_tab", None)
        return plus is not None and tab_id == str(plus)

    def _open_session_from_plus(self):
        # Clicking "+" starts a session for the switch chosen in the dropdown
        before = set(self.terminal_sessions)
        self.connect_terminal()
        if set(self.terminal_sessions) == before:
            # nothing opened; go back to where the user was
            tabs = [t for t in self.term_notebook.tabs() if not self._is_plus_tab(t)]
            target = self._term_prev_tab if self._term_prev_tab in tabs else (tabs[-1] if tabs else None)
            if target:
                self.term_notebook.select(target)

    def on_term_tab_click(self, event):
        # Clicking "+" opens a new session instead of selecting an empty tab
        try:
            idx = self.term_notebook.index(f"@{event.x},{event.y}")
        except Exception:
            return
        tabs = self.term_notebook.tabs()
        if idx < len(tabs) and self._is_plus_tab(tabs[idx]):
            self.term_notebook.after_idle(self._open_session_from_plus)
            return "break"

    def on_term_tab_middle_click(self, event):
        try:
            idx = self.term_notebook.index(f"@{event.x},{event.y}")
        except Exception:
            return
        tabs = self.term_notebook.tabs()
        if idx < len(tabs) and not self._is_plus_tab(tabs[idx]):
            self.close_terminal_tab(tabs[idx])
        return "break"

    def on_device_double_click(self, event):
        # Double-clicking a device in the session list opens its terminal
        item = self.device_listbox.identify_row(event.y)
        if not item or not item.startswith("dev_"):
            return
        vals = self.device_listbox.item(item, "values")
        if not vals:
            return
        ip, host = vals[0], vals[1]
        entry = f"{host} ({ip})"
        if hasattr(self, "cb_term_device"):
            self.cb_term_device.set(entry)
        # bring the console tab forward, then connect
        for i in range(self.notebook.index("end")):
            if "SecureCRT" in self.notebook.tab(i, "text"):
                self.notebook.select(i)
                break
        self.connect_terminal()

    def _search_clear_placeholder(self, event=None):
        if self.entry_search.get() == getattr(self, "_search_placeholder", ""):
            self.entry_search.delete(0, tk.END)
            self.entry_search.config(fg=FG_MAIN)

    def _search_show_placeholder(self, event=None):
        if not self.entry_search.get():
            self.entry_search.insert(0, getattr(self, "_search_placeholder", ""))
            self.entry_search.config(fg=FG_MUTED)

    def on_terminal_tab_changed(self, event):
        tab_id = self.term_notebook.select()
        if not tab_id:
            self.lbl_term_status.config(text="Status: No Active Sessions", fg=FG_MUTED)
            return

        if self._is_plus_tab(tab_id):
            # "+" is opened by clicking it (see on_term_tab_click), never by landing on it
            self.lbl_term_status.config(text="Status: No Active Sessions", fg=FG_MUTED)
            return
        self._term_prev_tab = tab_id

        session = self.terminal_sessions.get(tab_id)
        if session and session['active']:
            self.lbl_term_status.config(text=f"Status: Connected to {session['hostname']}", fg=ACCENT_GREEN)
            session['text_widget'].focus_set()
        else:
            self.lbl_term_status.config(text="Status: Disconnected", fg=FG_MUTED)

    def send_terminal_command(self, cmd):
        tab_id = self.term_notebook.select()
        if not tab_id:
            messagebox.showwarning("Not Connected", "Please connect to a device terminal session first.")
            return
            
        session = self.terminal_sessions.get(tab_id)
        if session and session['shell'] and session['active']:
            try:
                session['shell'].send(cmd + '\r')
                session['text_widget'].focus_set()
            except Exception as e:
                self.write_to_terminal(f"\n[ERROR] Failed to send command: {e}\n", session['text_widget'])
        else:
            messagebox.showwarning("Not Connected", "This session is no longer active.")

    def sfp_power_report(self):
        # Port + description + optical power needs two commands, so build the table here
        tab_id = self.term_notebook.select()
        session = self.terminal_sessions.get(tab_id) if tab_id else None
        if not session or not session.get('active'):
            messagebox.showwarning("Not Connected", "Please connect to a device terminal session first.")
            return
        self.write_to_terminal("\r\n[SFP Power] reading module power and port descriptions...\r\n", session['text_widget'])
        threading.Thread(target=self.sfp_power_worker, args=(session,), daemon=True).start()

    def sfp_power_worker(self, session):
        ip, hostname, tw = session.get('ip'), session.get('hostname', ''), session['text_widget']
        try:
            # own read-only session (the tab keeps its own), retried if the switch drops us
            modules, config = self.run_commands_with_retry(
                ip, ["get switch modules status", "show switch physical-port"])
            report = self.build_sfp_power_report(hostname, ip, modules, config)
        except Exception as e:
            report = f"\r\n[SFP Power] failed: {e}\r\n"

        def done():
            self.write_to_terminal(report, tw)
            if session.get('active') and session.get('shell'):
                try:
                    session['shell'].send('\r')          # draw a fresh prompt under the report
                except Exception:
                    pass
        self.root.after(0, done)

    def collect_shell_output(self, shell, cmd, wait=12):
        shell.send(cmd + '\r')
        out, deadline = "", time.time() + wait
        while time.time() < deadline:
            if shell.recv_ready():
                chunk = shell.recv(65535).decode('utf-8', errors='ignore')
                out += chunk
                deadline = time.time() + 1.5
                if '--More--' in chunk[-40:]:
                    shell.send(' ')
            else:
                time.sleep(0.05)
                if out.rstrip().endswith('#'):
                    break
        return out

    def build_sfp_power_report(self, hostname, ip, modules_out, config_out):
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

        rows = []
        for m in re.finditer(r'Port\((\S+?)\)(.*?)(?=Port\(|\Z)', modules_out, re.S):
            port, body = m.group(1), m.group(2)
            if re.search(r'^\s*Empty\s*$', body, re.M):
                continue
            tx = re.search(r'tx_power\s+(-?[\d.]+)', body)
            rx = re.search(r'rx_power\s+(-?[\d.]+)', body)
            temp = re.search(r'temperature\s+(-?[\d.]+)', body)
            volt = re.search(r'voltage\s+(-?[\d.]+)', body)
            if not tx and not rx:
                continue
            rows.append((port, desc.get(port) or lldp.get(port) or "-",
                         f"{temp.group(1)} C" if temp else "-", f"{volt.group(1)} V" if volt else "-",
                         f"{tx.group(1)} dBm" if tx else "-", f"{rx.group(1)} dBm" if rx else "-"))
        rows.sort(key=lambda r: int(re.search(r'\d+', r[0]).group()) if re.search(r'\d+', r[0]) else 0)

        if not rows:
            return f"\r\n[SFP Power] {hostname}: no optical modules with power readings found.\r\n"
        w_port = max(4, max(len(r[0]) for r in rows))
        w_desc = max(11, max(len(r[1]) for r in rows))
        head = (f"{'Port':<{w_port}}  {'Description':<{w_desc}}  {'Temp':>9}  {'Voltage':>9}"
                f"  {'TX power':>12}  {'RX power':>12}")
        lines = ["", f"SFP Power - {hostname} ({ip}) - {len(rows)} module(s)", "", head, "-" * len(head)]
        for port, label, temp, volt, tx, rx in rows:
            lines.append(f"{port:<{w_port}}  {label:<{w_desc}}  {temp:>9}  {volt:>9}  {tx:>12}  {rx:>12}")
        return "\r\n".join(lines) + "\r\n"

    def connect_terminal(self):
        selected_text = self.cb_term_device.get()
        if not selected_text:
            messagebox.showwarning("Warning", "Please select a switch device first.")
            return
            
        match = re.search(r'\(([^)]+)\)', selected_text)
        if match:
            ip = match.group(1)
        else:
            ip = selected_text.strip()
            
        hostname = selected_text.split(' ')[0]
        
        # Create new tab in notebook
        new_tab = tk.Frame(self.term_notebook, bg="#1e1e2e")
        self.term_notebook.add(new_tab, text=hostname)
        plus = getattr(self, "_term_plus_tab", None)
        if plus is not None:
            self.term_notebook.insert("end", plus)      # keep "+" as the last tab
        self.term_notebook.select(new_tab)
        
        tab_id = str(new_tab)
        
        term_text = scrolledtext.ScrolledText(new_tab, wrap=tk.CHAR, font=("Consolas", 11), bg="#1e1e2e", fg="#cdd6f4", insertbackground="#cdd6f4", bd=0)
        term_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        term_text._term_hostname = hostname
        term_text._term_hl_re = build_terminal_highlight_regex(hostname)
        self.apply_terminal_palette(term_text)
        term_text.config(state=tk.DISABLED)
        term_text.bind("<Key>", self.on_terminal_key)
        # Select text to auto-copy; right-click to paste from clipboard into the shell
        term_text.bind("<ButtonRelease-1>", self.on_terminal_select_copy)
        term_text.bind("<Double-Button-1>", self.on_terminal_select_copy)
        term_text.bind("<B1-Motion>", self.on_terminal_select_copy)
        term_text.bind("<Button-3>", self.on_terminal_right_click_paste)

        # Initial state
        self.terminal_sessions[tab_id] = {
            'ssh': None,
            'shell': None,
            'text_widget': term_text,
            'active': False,
            'hostname': hostname,
            'ip': ip
        }
        
        self.write_to_terminal(f"Connecting to {hostname} ({ip})...\n", term_text)
        
        def worker(tid, target_ip, target_host):
            try:
                ssh, shell = self.get_ssh_shell(target_ip)
                if tid in self.terminal_sessions:
                    self.terminal_sessions[tid]['ssh'] = ssh
                    self.terminal_sessions[tid]['shell'] = shell
                    self.terminal_sessions[tid]['active'] = True
                    
                    threading.Thread(target=self.read_terminal_shell, args=(tid,), daemon=True).start()
                    shell.send('\r')  # get_ssh_shell swallowed the login prompt; ask for a fresh one
                    self.root.after(0, lambda: self.on_terminal_connect_success(tid, target_host))
            except Exception as e:
                self.root.after(0, lambda: self.on_terminal_connect_failure(tid, str(e)))
                
        threading.Thread(target=worker, args=(tab_id, ip, hostname), daemon=True).start()

    def on_terminal_connect_success(self, tab_id, hostname):
        tab_selected = self.term_notebook.select()
        if tab_selected == tab_id:
            self.lbl_term_status.config(text=f"Status: Connected to {hostname}", fg=ACCENT_GREEN)
            
        session = self.terminal_sessions.get(tab_id)
        if session:
            session['text_widget'].focus_set()
        
    def on_terminal_connect_failure(self, tab_id, err_msg):
        tab_selected = self.term_notebook.select()
        if tab_selected == tab_id:
            self.lbl_term_status.config(text="Status: Connection Failed", fg=ACCENT_RED)
            
        session = self.terminal_sessions.get(tab_id)
        if session:
            self.write_to_terminal(f"\n[ERROR] Connection failed: {err_msg}\n", session['text_widget'])

    def disconnect_terminal(self):
        tab_id = self.term_notebook.select()
        if not tab_id or self._is_plus_tab(tab_id):
            return
        self.close_terminal_tab(tab_id)

    def close_terminal_tab(self, tab_id):
        if not tab_id or self._is_plus_tab(tab_id):
            return
        session = self.terminal_sessions.get(tab_id)
        if session:
            session['active'] = False
            if session['shell']:
                try:
                    session['shell'].close()
                except Exception:
                    pass
            if session['ssh']:
                try:
                    session['ssh'].close()
                except Exception:
                    pass
            
            self.term_notebook.forget(tab_id)
            del self.terminal_sessions[tab_id]
            self.on_terminal_tab_changed(None)

    def read_terminal_shell(self, tab_id):
        session = self.terminal_sessions.get(tab_id)
        if not session:
            return
            
        while session['active']:
            try:
                if session['shell'] and session['shell'].recv_ready():
                    data = session['shell'].recv(65535).decode('utf-8', errors='ignore')
                    if data:
                        self.root.after(0, lambda d=data, tw=session['text_widget']: self.write_to_terminal(d, tw))
                else:
                    time.sleep(0.01)
            except Exception:
                break
                
        session['active'] = False
        self.root.after(0, lambda: self.write_to_terminal("\n--- Session Disconnected ---\n", session['text_widget']))

    def on_terminal_key(self, event):
        text_widget = event.widget
        # Find which session this widget belongs to
        session = None
        for s in self.terminal_sessions.values():
            if s['text_widget'] == text_widget:
                session = s
                break
                
        if not session or not session['shell'] or not session['active']:
            return "break"
            
        shell = session['shell']
        key = event.keysym
        char = event.char
        
        # Check Ctrl combos
        if event.state & 0x0004:
            if key.lower() == 'c':
                shell.send('\x03')
                return "break"
            elif key.lower() == 'v':
                try:
                    clipboard = self.root.clipboard_get()
                    if clipboard:
                        shell.send(clipboard)
                except Exception:
                    pass
                return "break"
        
        # Backspace and Delete handling
        if key == "BackSpace":
            try:
                shell.send('\x7f')
            except Exception:
                pass
            return "break"
        elif key == "Delete":
            try:
                shell.send('\x1b[3~')
            except Exception:
                pass
            return "break"
        elif key == "Return":
            shell.send('\r')
            return "break"
        elif key == "Tab":
            shell.send('\t')
            return "break"
        elif key == "Up":
            shell.send('\x1b[A')
            return "break"
        elif key == "Down":
            shell.send('\x1b[B')
            return "break"
        elif key == "Right":
            shell.send('\x1b[C')
            return "break"
        elif key == "Left":
            shell.send('\x1b[D')
            return "break"
        elif key == "Escape":
            shell.send('\x1b')
            return "break"
        else:
            if char:
                try:
                    shell.send(char)
                except Exception:
                    pass
            return "break"

    def _session_for_widget(self, widget):
        for s in self.terminal_sessions.values():
            if s['text_widget'] == widget:
                return s
        return None

    def on_terminal_select_copy(self, event):
        # Copy the current selection to the clipboard automatically (SecureCRT-style)
        tw = event.widget
        try:
            if tw.tag_ranges(tk.SEL):
                selected = tw.get(tk.SEL_FIRST, tk.SEL_LAST)
                if selected:
                    self.root.clipboard_clear()
                    self.root.clipboard_append(selected)
        except tk.TclError:
            pass
        # Keep typing working after a mouse selection
        tw.focus_set()

    def on_terminal_right_click_paste(self, event):
        # Right-click pastes the clipboard into the shell
        tw = event.widget
        session = self._session_for_widget(tw)
        if not session or not session.get('shell') or not session.get('active'):
            return "break"
        try:
            clipboard = self.root.clipboard_get()
        except tk.TclError:
            clipboard = ""
        if clipboard:
            try:
                session['shell'].send(clipboard)
            except Exception:
                pass
        tw.focus_set()
        return "break"

    def update_terminal_dropdown(self):
        if not hasattr(self, "cb_term_device"):
            return
        opts = []
        for dev in self.devices:
            ip, hostname = dev[0], dev[1]
            if ip:
                opts.append(f"{hostname} ({ip})")
        self._term_device_opts = opts
        self.cb_term_device["values"] = opts
        if opts and not self.cb_term_device.get():
            self.cb_term_device.current(0)

    def _term_matches(self, typed):
        if not typed:
            return list(self._term_device_opts)
        low = typed.lower()
        return [o for o in self._term_device_opts if low in o.lower()]

    def on_term_device_search(self, event):
        # Navigation/selection keys are handled elsewhere; don't re-filter on them
        if event.keysym in ("Up", "Down", "Left", "Right", "Return", "Escape", "Tab",
                             "Shift_L", "Shift_R", "Control_L", "Control_R"):
            return
        matches = self._term_matches(self.cb_term_device.get())
        self.cb_term_device["values"] = matches or self._term_device_opts
        self._show_term_popup(matches)

    def _ensure_term_popup(self):
        if self._term_pop is not None and self._term_pop.winfo_exists():
            return
        cb = self.cb_term_device
        pop = tk.Toplevel(cb)
        pop.wm_overrideredirect(True)
        try:
            pop.attributes("-topmost", True)
        except Exception:
            pass
        lb = tk.Listbox(pop, activestyle="none", bg="#1e1e2e", fg="#cdd6f4",
                        selectbackground="#89b4fa", selectforeground="#1e1e2e",
                        highlightthickness=1, highlightbackground="#45475a", bd=0,
                        font=(FONT_FAMILY, 10), exportselection=False)
        lb.pack(fill=tk.BOTH, expand=True)
        lb.bind("<ButtonPress-1>", lambda e: self._cancel_term_hide())
        lb.bind("<ButtonRelease-1>", self._term_popup_click)
        self._term_pop, self._term_listbox = pop, lb

    def _show_term_popup(self, matches):
        self._cancel_term_hide()
        if not matches:
            self._hide_term_popup()
            return
        self._ensure_term_popup()
        cb, lb = self.cb_term_device, self._term_listbox
        lb.delete(0, tk.END)
        for m in matches:
            lb.insert(tk.END, m)
        lb.selection_clear(0, tk.END)
        lb.selection_set(0)
        lb.see(0)
        cb.update_idletasks()
        x, y = cb.winfo_rootx(), cb.winfo_rooty() + cb.winfo_height()
        w = cb.winfo_width()
        h = min(len(matches), 12) * 20 + 4
        self._term_pop.wm_geometry(f"{w}x{h}+{x}+{y}")
        self._term_pop.deiconify()

    def _hide_term_popup(self):
        self._cancel_term_hide()
        if self._term_pop is not None and self._term_pop.winfo_exists():
            self._term_pop.withdraw()

    def _cancel_term_hide(self):
        if getattr(self, "_term_hide_after", None) is not None:
            try:
                self.root.after_cancel(self._term_hide_after)
            except Exception:
                pass
            self._term_hide_after = None

    def _popup_visible(self):
        pop = getattr(self, "_term_pop", None)
        return pop is not None and pop.winfo_exists() and pop.winfo_ismapped()

    def _term_popup_nav(self, event):
        # Arrow keys move the highlight in the popup while focus stays in the entry
        if not self._popup_visible():
            return
        lb = self._term_listbox
        size = lb.size()
        if not size:
            return
        cur = lb.curselection()
        idx = cur[0] if cur else 0
        idx = min(size - 1, idx + 1) if event.keysym == "Down" else max(0, idx - 1)
        lb.selection_clear(0, tk.END)
        lb.selection_set(idx)
        lb.see(idx)
        return "break"

    def _term_popup_click(self, event):
        lb = self._term_listbox
        idx = lb.nearest(event.y)
        if idx >= 0:
            self.cb_term_device.set(lb.get(idx))
            self.cb_term_device.icursor(tk.END)
        self._hide_term_popup()
        self.cb_term_device.focus_set()

    def on_term_device_return(self, event):
        # Enter takes the highlighted popup row (or the first match), then connects
        chosen = None
        if self._popup_visible():
            cur = self._term_listbox.curselection()
            if cur:
                chosen = self._term_listbox.get(cur[0])
        if chosen is None:
            matches = self._term_matches(self.cb_term_device.get())
            if matches and self.cb_term_device.get() not in matches:
                chosen = matches[0]
        if chosen:
            self.cb_term_device.set(chosen)
        self._hide_term_popup()
        self.connect_terminal()
        return "break"

    def _on_term_device_focus(self, event):
        # Show the full list and select all text so the first keystroke replaces
        # the current switch (SecureCRT-style "click and just type")
        if self._term_device_opts:
            self.cb_term_device["values"] = self._term_device_opts
        self.cb_term_device.select_range(0, tk.END)

    def _on_term_device_focusout(self, event):
        # Close shortly after leaving; a click on the list cancels this first
        self._cancel_term_hide()
        self._term_hide_after = self.root.after(200, self._hide_term_popup)

    def write_to_terminal(self, text, text_widget):
        # Minimal VT100 emulation: the device redraws its line editor (Tab completion,
        # Backspace, history) with \r, \b and CSI codes, so we must track a cursor and
        # overwrite in place instead of appending.
        import re
        tw = text_widget
        tw.config(state=tk.NORMAL)

        CUR = "term_cur"
        if CUR not in tw.mark_names():
            tw.mark_set(CUR, "end-1c")
            tw.mark_gravity(CUR, tk.RIGHT)
        first_line = int(tw.index(CUR).split('.')[0])

        # Re-join an escape sequence that was split across recv() chunks
        text = getattr(tw, "_term_pending", "") + text
        tw._term_pending = ""
        tail = re.search(r'\x1b(\[[0-9;?]*)?$', text)
        if tail:
            tw._term_pending = tail.group(0)
            text = text[:tail.start()]

        def col(index):
            return int(tw.index(index).split('.')[1])

        def put(run):
            # Overwrite characters from the cursor to end-of-line, insert the rest
            overwrite = min(len(run), col(f"{CUR} lineend") - col(CUR))
            if overwrite:
                tw.delete(CUR, f"{CUR}+{overwrite}c")
            tw.insert(CUR, run)

        token_re = re.compile(r'\x1b\[([0-9;?]*)([@-~])|\x1b.|\r|\n|[\x08\x7f]|\x07|[^\x1b\r\n\x08\x7f\x07]+', re.S)
        for m in token_re.finditer(text):
            tok = m.group(0)
            if m.group(2):
                params = m.group(1).lstrip('?')
                n = int(params.split(';')[0]) if params.split(';')[0].isdigit() else 0
                cmd = m.group(2)
                if cmd == 'K':  # erase in line
                    if n == 0:
                        tw.delete(CUR, f"{CUR} lineend")
                    elif n == 1:
                        width = col(CUR)
                        tw.delete(f"{CUR} linestart", CUR)
                        tw.insert(f"{CUR} linestart", " " * width)
                    else:
                        tw.delete(f"{CUR} linestart", f"{CUR} lineend")
                elif cmd == 'J':  # erase below
                    if n == 0:
                        tw.delete(CUR, "end-1c")
                elif cmd == 'D':  # cursor left
                    tw.mark_set(CUR, f"{CUR}-{min(max(n, 1), col(CUR))}c")
                elif cmd == 'C':  # cursor right (pad with spaces past end of line)
                    step = max(n, 1)
                    start = tw.index(CUR)
                    room = col(f"{CUR} lineend") - col(CUR)
                    if step > room:
                        tw.insert(f"{CUR} lineend", " " * (step - room))
                    tw.mark_set(CUR, f"{start}+{step}c")
                elif cmd == 'G':  # cursor to column
                    target = max(n, 1) - 1
                    # The device counts columns on its shortened prompt; add what the full hostname widened it by
                    delta = getattr(tw, "_term_prompt_delta", 0)
                    if delta and tw.get(f"{CUR} linestart", f"{CUR} lineend").startswith(getattr(tw, "_term_hostname", "") + " "):
                        target += delta
                    line_len = col(f"{CUR} lineend")
                    if target > line_len:
                        tw.insert(f"{CUR} lineend", " " * (target - line_len))
                    tw.mark_set(CUR, f"{CUR} linestart+{target}c")
                elif cmd == 'P':  # delete chars at cursor
                    tw.delete(CUR, f"{CUR}+{max(n, 1)}c")
                elif cmd == '@':  # insert blanks at cursor
                    tw.insert(CUR, " " * max(n, 1))
                    tw.mark_set(CUR, f"{CUR}-{max(n, 1)}c")
                # colours / modes / other CSI codes are ignored
            elif tok.startswith('\x1b') or tok == '\x07':
                pass
            elif tok == '\r':
                tw.mark_set(CUR, f"{CUR} linestart")
            elif tok == '\n':
                if tw.compare(f"{CUR} lineend", ">=", "end-1c"):
                    tw.mark_set(CUR, "end-1c")
                    tw.insert(CUR, "\n")
                else:
                    tw.mark_set(CUR, f"{CUR} +1l linestart")
            elif tok in ('\x08', '\x7f'):
                if col(CUR) > 0:
                    tw.mark_set(CUR, f"{CUR}-1c")
            else:
                put(tok)

        self.postprocess_terminal_lines(tw, first_line)
        tw.see(tk.END)
        tw.config(state=tk.DISABLED)

    def postprocess_terminal_lines(self, tw, first_line):
        # FortiSwitchOS shortens long hostnames in its prompt ("Site-A-Access-Swit~ #");
        # show the full device name, then (re)apply highlight tags to the lines just written.
        host = getattr(tw, "_term_hostname", "")
        regex = getattr(tw, "_term_hl_re", None) or build_terminal_highlight_regex(host)
        last_line = int(tw.index("end-1c").split('.')[0])
        for key, _ in TERM_HL_LEGEND:
            tw.tag_remove(f"hl_{key}", f"{first_line}.0", "end")

        for ln in range(first_line, last_line + 1):
            line = tw.get(f"{ln}.0", f"{ln}.end")
            if not line:
                continue
            if host and "~" in line:
                m = re.match(r"([^\s~]+)~(?=\s+(?:\([^)]*\)\s*)?[#$])", line)
                if m and len(m.group(1)) >= 3 and len(host) > len(m.group(1)) and host.lower().startswith(m.group(1).lower()):
                    tw.delete(f"{ln}.0", f"{ln}.{m.end()}")
                    tw.insert(f"{ln}.0", host)
                    tw._term_prompt_delta = len(host) - m.end()
                    line = host + line[m.end():]
            for m in regex.finditer(line):
                tw.tag_add(f"hl_{m.lastgroup}", f"{ln}.{m.start()}", f"{ln}.{m.end()}")
            for key, value_re in TERM_HL_VALUE_RULES:
                for m in value_re.finditer(line):
                    tw.tag_add(f"hl_{key}", f"{ln}.{m.start('v')}", f"{ln}.{m.end('v')}")

    def apply_terminal_palette(self, tw):
        pal = TERM_PALETTES.get(getattr(self, "term_palette_name", ""), TERM_PALETTES[TERM_DEFAULT_PALETTE])
        tw.config(bg=pal["bg"], fg=pal["fg"], insertbackground=pal["fg"])
        try:
            tw.frame.config(bg=pal["bg"])
            tw.frame.master.config(bg=pal["bg"])
        except Exception:
            pass
        fsize = self.term_font_size()
        try:
            tw.config(font=("Consolas", fsize))
        except Exception:
            pass
        for key, _ in TERM_HL_LEGEND:
            color = pal.get(key) or pal["fg"]
            weight = "bold" if key == "host" and pal.get(key) else "normal"
            tw.tag_configure(f"hl_{key}", foreground=color, font=("Consolas", fsize, weight))
        # Number colours must win over the interface/keyword colour of the word they sit in
        tw.tag_raise("hl_vlan")
        tw.tag_raise("hl_port")

    def initial_sash_x(self, window_width, min_px=250, max_px=420, frac=0.22):
        return max(min_px, min(int(window_width * frac), max_px))

    def _set_initial_sash(self):
        try:
            paned = getattr(self, "main_paned", None)
            if paned is None or not paned.winfo_exists():
                return
            width = paned.winfo_width()
            if width <= 1:                       # not laid out yet, try again shortly
                self.root.after(120, self._set_initial_sash)
                return
            paned.sashpos(0, self.initial_sash_x(width))
        except Exception:
            pass

    def term_topbar_needs_legend_hidden(self, bar_width):
        # The colour legend is the first thing to drop when the bar gets tight,
        # so the connection status on the right stays readable.
        return bar_width < 1250

    def _reflow_term_topbar(self, event=None):
        legend = getattr(self, "term_legend_frame", None)
        if legend is None or not legend.winfo_exists():
            return
        width = event.width if event is not None else legend.master.winfo_width()
        hide = self.term_topbar_needs_legend_hidden(width)
        shown = bool(legend.winfo_manager())
        if hide and shown:
            legend.pack_forget()
        elif not hide and not shown:
            # re-pack in its original slot: after the palette box, before the status label
            legend.pack(side=tk.LEFT, padx=10, pady=10)

    def update_terminal_legend(self):
        pal = TERM_PALETTES.get(self.term_palette_name, TERM_PALETTES[TERM_DEFAULT_PALETTE])
        for key, lbl in self.term_legend_labels.items():
            lbl.config(bg=pal["bg"], fg=pal.get(key) or pal["fg"])

    def load_terminal_palette(self):
        import json
        try:
            with open(get_base_path("fortiswitch_term_settings.json"), encoding="utf-8") as f:
                name = json.load(f).get("palette")
            if name in TERM_PALETTES:
                return name
        except Exception:
            pass
        return TERM_DEFAULT_PALETTE

    def on_terminal_palette_changed(self, event=None):
        import json
        self.term_palette_name = self.cb_term_palette.get()
        try:
            with open(get_base_path("fortiswitch_term_settings.json"), "w", encoding="utf-8") as f:
                json.dump({"palette": self.term_palette_name}, f)
        except Exception as e:
            self.log(f"[ERROR] Failed to save terminal palette: {e}\n")
        for session in self.terminal_sessions.values():
            self.apply_terminal_palette(session['text_widget'])
        self.update_terminal_legend()
        # Give keyboard focus back to the active terminal
        tab_id = self.term_notebook.select()
        if tab_id in self.terminal_sessions:
            self.terminal_sessions[tab_id]['text_widget'].focus_set()

    def draw_canvas_grid(self):
        self.map_canvas.delete("grid")
        
        # Dynamically retrieve boundaries from scroll region
        scrollregion = self.map_canvas.cget("scrollregion")
        max_x, max_y = 1600, 1200
        if scrollregion:
            try:
                if isinstance(scrollregion, str):
                    parts = [float(p) for p in scrollregion.split()]
                else:
                    parts = [float(p) for p in scrollregion]
                if len(parts) == 4:
                    max_x, max_y = int(parts[2]), int(parts[3])
            except Exception:
                pass
                
        grid_size = int(40 * self.zoom_factor)
        if grid_size < 10:
            grid_size = 10
        for x in range(0, max_x, grid_size):
            self.map_canvas.create_line(x, 0, x, max_y, fill="#313244", tags="grid")
        for y in range(0, max_y, grid_size):
            self.map_canvas.create_line(0, y, max_x, y, fill="#313244", tags="grid")
        self.map_canvas.tag_lower("grid")

    def update_map_scan_dropdown(self):
        self.update_all_scan_dropdowns()

    def zoom_in(self):
        if self.zoom_factor < 2.0:
            self.zoom_factor = round(self.zoom_factor + 0.1, 1)
            if hasattr(self, 'lbl_zoom_pct'):
                self.lbl_zoom_pct.config(text=f"Zoom: {int(self.zoom_factor * 100)}%")
            self.draw_map()

    def zoom_out(self):
        if self.zoom_factor > 0.4:
            self.zoom_factor = round(self.zoom_factor - 0.1, 1)
            if hasattr(self, 'lbl_zoom_pct'):
                self.lbl_zoom_pct.config(text=f"Zoom: {int(self.zoom_factor * 100)}%")
            self.draw_map()

    def on_canvas_zoom(self, event):
        if event.delta > 0:
            self.zoom_in()
        else:
            self.zoom_out()

    def on_db_scan_selected(self, event=None):
        scan = self.cb_db_scan.get()
        if not scan:
            return
        if hasattr(self, 'cb_mind_scan') and self.cb_mind_scan.get() != scan:
            self.cb_mind_scan.set(scan)
            self.load_mind_data()
        if hasattr(self, 'cb_map_scan') and self.cb_map_scan.get() != scan:
            self.cb_map_scan.set(scan)
            self.load_map_from_db()
        self.run_db_search()

    def on_mind_scan_selected(self, event=None):
        scan = self.cb_mind_scan.get()
        if not scan:
            return
        if hasattr(self, 'cb_map_scan') and self.cb_map_scan.get() != scan:
            self.cb_map_scan.set(scan)
            self.load_map_from_db()
        if hasattr(self, 'cb_db_scan') and self.cb_db_scan.get() != scan:
            self.cb_db_scan.set(scan)
            self.run_db_search()
        self.load_mind_data()

    def on_map_scan_selected(self, event=None):
        scan = self.cb_map_scan.get()
        if not scan:
            return
        if hasattr(self, 'cb_mind_scan') and self.cb_mind_scan.get() != scan:
            self.cb_mind_scan.set(scan)
            self.load_mind_data()
        if hasattr(self, 'cb_db_scan') and self.cb_db_scan.get() != scan:
            self.cb_db_scan.set(scan)
            self.run_db_search()
        self.load_map_from_db()

    def normalize_hostname(self, name):
        if not name:
            return ""
        name = name.split('.')[0] # Remove domain suffix
        name = name.lower()
        # Replace common spelling variations/typos to match trunk names
        for alias, canonical in CONFIG["hostname_aliases"].items():
            name = name.replace(alias, canonical)
        name = name.replace("swo", "sw0").replace("sw-o", "sw-0")
        # Clean up non-alphanumeric
        name = re.sub(r'[^a-z0-9]', '', name)
        # Strip po prefix if it exists
        name = re.sub(r'^po\d*to', '', name)
        name = re.sub(r'^po\d*', '', name)
        return name

    def is_vrrp_neighbor(self, host1, host2, scan_name):
        if not scan_name:
            return False
        if not hasattr(self, "_vrrp_neighbors_cache") or self._vrrp_neighbors_cache_scan != scan_name:
            self._vrrp_neighbors_cache = set()
            self._vrrp_neighbors_cache_scan = scan_name
            try:
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()
                
                # Fetch devices
                cursor.execute("SELECT host, ip FROM devices WHERE scan_name=?", (scan_name,))
                devices = cursor.fetchall()
                ip_to_host = {d[1]: d[0] for d in devices}
                
                # Fetch interfaces
                cursor.execute("SELECT ip, name, ip_addr FROM interfaces WHERE scan_name=?", (scan_name,))
                ints = cursor.fetchall()
                
                ip_addr_to_host = {}
                for ip, name, ip_addr in ints:
                    h = ip_to_host.get(ip)
                    if h and ip_addr and ip_addr != '0.0.0.0':
                        clean_ip = ip_addr.split('/')[0]
                        ip_addr_to_host[clean_ip] = h
                for h, ip in devices:
                    ip_addr_to_host[ip] = h
                
                # Fetch OSPF neighbors
                cursor.execute("SELECT ip, neigh_id, local_interface, address FROM ospf_neighbors WHERE scan_name=?", (scan_name,))
                for ip, neigh_id, local_interface, address in cursor.fetchall():
                    if 'vrrp' in local_interface.lower():
                        h1 = ip_to_host.get(ip)
                        h2 = ip_addr_to_host.get(neigh_id) or ip_addr_to_host.get(address)
                        if h1 and h2 and h1 != h2:
                            self._vrrp_neighbors_cache.add(tuple(sorted([h1, h2])))
                conn.close()
            except Exception:
                pass
        
        pair = tuple(sorted([host1, host2]))
        return pair in self._vrrp_neighbors_cache

    def load_map_from_db(self):
        scan_name = self.cb_map_scan.get().strip()
        if not scan_name:
            return
            
        self.map_nodes = {}
        self.map_links = []
        self.selected_node_host = None
        self.selected_link_idx = None
        self.selected_node_for_link = None
        self.map_mode = "select"
        self.lbl_map_mode.config(text="Mode: Select & Move")
        
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("SELECT host, ip, x, y FROM topology_nodes WHERE scan_name=?", (scan_name,))
            for r in cursor.fetchall():
                self.map_nodes[r[0]] = {"ip": r[1], "x": r[2], "y": r[3]}
                
            cursor.execute("SELECT link_id, node1, node2, description, node1_port, node2_port, node1_active_ports, node2_active_ports FROM topology_links WHERE scan_name=?", (scan_name,))
            for r in cursor.fetchall():
                node1, node2 = r[1], r[2]
                desc = r[3] or ""
                p1 = r[4] or ""
                p2 = r[5] or ""
                
                # VRRP neighbor filtering disabled to ensure all links are loaded, including OSPF links between VRRP peers
                # If needed, re‑enable the filter by uncommenting the lines below
                # if self.is_vrrp_neighbor(node1, node2, scan_name) or any(x and 'vrrp' in str(x).lower() for x in (desc, p1, p2)):
                #     self.log(f"[INFO] Skipping loaded VRRP neighbor/interface link between {node1} and {node2}.\n")
                #     continue
                    
                self.map_links.append({
                    "link_id": r[0],
                    "node1": node1,
                    "node2": node2,
                    "description": desc,
                    "node1_port": p1,
                    "node2_port": p2,
                    "node1_active_ports": r[6] if len(r) > 6 and r[6] else "",
                    "node2_active_ports": r[7] if len(r) > 7 and r[7] else ""
                })
                
            conn.close()
            self.draw_map()
            self.log(f"[INFO] Loaded network map topology for scan '{scan_name}' ({len(self.map_nodes)} switches, {len(self.map_links)} links).\n")
        except Exception as e:
            self.log(f"[WARNING] Failed to load network map: {e}\n")

    def save_map_to_db(self):
        scan_name = self.cb_map_scan.get().strip()
        if not scan_name:
            messagebox.showwarning("Warning", "Please select a database scan first.")
            return
            
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("DELETE FROM topology_nodes WHERE scan_name=?", (scan_name,))
            cursor.execute("DELETE FROM topology_links WHERE scan_name=?", (scan_name,))
            
            for host, node in self.map_nodes.items():
                cursor.execute(
                    "INSERT INTO topology_nodes (scan_name, host, ip, x, y) VALUES (?, ?, ?, ?, ?)",
                    (scan_name, host, node["ip"], node["x"], node["y"])
                )
                
            for link in self.map_links:
                cursor.execute(
                    "INSERT INTO topology_links (scan_name, link_id, node1, node2, description, node1_port, node2_port, node1_active_ports, node2_active_ports) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (scan_name, link["link_id"], link["node1"], link["node2"], link["description"], link.get("node1_port", ""), link.get("node2_port", ""), link.get("node1_active_ports", ""), link.get("node2_active_ports", ""))
                )
                
            conn.commit()
            conn.close()
            self.log(f"[SUCCESS] Saved network map topology for scan '{scan_name}' to database.\n")
            messagebox.showinfo("Map Saved", f"Network topology map saved successfully for scan '{scan_name}'.")
        except Exception as e:
            self.log(f"[ERROR] Failed to save network map: {e}\n")
            messagebox.showerror("Error", f"Failed to save map:\n{e}")

    def export_topology(self):
        if not self.map_nodes:
            messagebox.showinfo("No Data", "There is no topology data to export. Please load or generate a map first.")
            return
            
        from tkinter import filedialog
        file_path = filedialog.asksaveasfilename(
            defaultextension=".svg",
            filetypes=[
                ("SVG Vector Graphic", "*.svg"),
                ("JSON Data File", "*.json"),
                ("All files", "*.*")
            ],
            title="Export Network Map Topology"
        )
        if not file_path:
            return
            
        if file_path.lower().endswith(".json"):
            self.export_topology_json(file_path)
        else:
            if not file_path.lower().endswith(".svg"):
                file_path += ".svg"
            self.export_topology_svg(file_path)

    def export_topology_json(self, file_path):
        import json
        try:
            data = {
                "scan_name": self.cb_map_scan.get(),
                "nodes": [
                    {"host": host, "ip": node["ip"], "x": node["x"], "y": node["y"]}
                    for host, node in self.map_nodes.items()
                ],
                "links": self.map_links
            }
            with open(file_path, "w") as f:
                json.dump(data, f, indent=4)
            messagebox.showinfo("Success", f"Topology successfully exported to JSON:\n{file_path}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to export topology to JSON: {e}")

    def export_topology_svg(self, file_path):
        try:
            min_x, min_y, max_x, max_y = 0, 0, 1600, 1200
            if self.map_nodes:
                xs = [n["x"] for n in self.map_nodes.values()]
                ys = [n["y"] for n in self.map_nodes.values()]
                min_x = max(0, min(xs) - 90)
                min_y = max(0, min(ys) - 50)
                max_x = min(1600, max(xs) + 90)
                max_y = min(1200, max(ys) + 50)
            
            width = max_x - min_x
            height = max_y - min_y
            
            svg = []
            svg.append('<?xml version="1.0" encoding="UTF-8" standalone="no"?>')
            svg.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="{min_x} {min_y} {width} {height}">')
            svg.append('  <style>')
            svg.append('    .bg { fill: #1e1e2e; }')
            svg.append('    .grid-line { stroke: #313244; stroke-width: 1; stroke-dasharray: 2,4; }')
            svg.append('    .link-line { stroke-linecap: round; }')
            svg.append('    .link-text { fill: #a6adc8; font-family: "Segoe UI", sans-serif; font-size: 8px; text-anchor: middle; font-weight: bold; }')
            svg.append('    .node-rect { fill: #313244; rx: 6px; ry: 6px; }')
            svg.append('    .node-text { fill: #cdd6f4; font-family: "Segoe UI", sans-serif; font-size: 10px; font-weight: bold; text-anchor: middle; }')
            svg.append('    .node-ip { fill: #a6adc8; font-family: "Segoe UI", sans-serif; font-size: 8px; text-anchor: middle; }')
            svg.append('  </style>')
            
            svg.append(f'  <rect class="bg" x="{min_x}" y="{min_y}" width="{width}" height="{height}" />')
            
            grid_step = 40
            start_x = int(min_x - (min_x % grid_step))
            start_y = int(min_y - (min_y % grid_step))
            for x in range(start_x, int(max_x), grid_step):
                svg.append(f'  <line class="grid-line" x1="{x}" y1="{min_y}" x2="{x}" y2="{max_y}" />')
            for y in range(start_y, int(max_y), grid_step):
                svg.append(f'  <line class="grid-line" x1="{min_x}" y1="{y}" x2="{max_x}" y2="{y}" />')
                
            endpoint_groups = {}
            for link in self.map_links:
                pair = (min(link["node1"], link["node2"]), max(link["node1"], link["node2"]))
                endpoint_groups.setdefault(pair, []).append(link)
                
            for pair, group in endpoint_groups.items():
                n1 = self.map_nodes.get(pair[0])
                n2 = self.map_nodes.get(pair[1])
                if n1 and n2:
                    x1, y1 = n1["x"], n1["y"]
                    x2, y2 = n2["x"], n2["y"]
                    
                    dx = x2 - x1
                    dy = y2 - y1
                    dist = math.sqrt(dx*dx + dy*dy)
                    
                    if dist > 0:
                        nx = -dy / dist
                        ny = dx / dist
                        ux = dx / dist
                        uy = dy / dist
                    else:
                        nx, ny = 0, 0
                        ux, uy = 0, 0
                        
                    total_links = len(group)
                    spacing = 12
                    
                    for idx, link in enumerate(group):
                        link_idx_in_map = self.map_links.index(link)
                        is_selected = (link_idx_in_map == self.selected_link_idx)
                        is_wireless = "wireless" in str(link.get("description", "")).lower() or self.is_link_wireless(link["node1"], link["node2"])
                        is_farm = "farm" in str(link.get("description", "")).lower() or self.is_link_farm(link["node1"], link["node2"])
                        
                        if is_selected:
                            color = "#FAB387"
                        elif is_wireless:
                            color = "#F9E2AF"
                        elif is_farm:
                            color = "#F38BA8"
                        else:
                            color = "#89DCEB"
                            
                        stroke_width = 3 if is_selected else 2
                        dash_style = ' stroke-dasharray="6,4"' if is_wireless else ''
                        
                        offset = (idx - (total_links - 1) / 2) * spacing
                        ox1 = x1 + nx * offset
                        oy1 = y1 + ny * offset
                        ox2 = x2 + nx * offset
                        oy2 = y2 + ny * offset
                        
                        svg.append(f'  <line class="link-line" x1="{ox1:.1f}" y1="{oy1:.1f}" x2="{ox2:.1f}" y2="{oy2:.1f}" stroke="{color}" stroke-width="{stroke_width}"{dash_style} />')
                        
                        mx = (ox1 + ox2) / 2
                        my = (oy1 + oy2) / 2
                        tx = mx + nx * 8
                        ty = my + ny * 8
                        desc = link["description"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                        svg.append(f'  <text class="link-text" x="{tx:.1f}" y="{ty:.1f}">{desc}</text>')
                        
                        # Draw SVG port labels near the ends of the line
                        if link.get("node1_port") and link.get("node2_port"):
                            p1_label = link["node1_port"].split("_")[0]
                            p2_label = link["node2_port"].split("_")[0]
                            
                            lx1 = x1 + ux * 90 + nx * offset
                            ly1 = y1 + uy * 90 + ny * offset
                            lx2 = x2 - ux * 90 + nx * offset
                            ly2 = y2 - uy * 90 + ny * offset
                            
                            if link["node1"] == pair[0]:
                                svg.append(f'  <text class="link-text" x="{lx1:.1f}" y="{ly1:.1f}">{p1_label}</text>')
                                svg.append(f'  <text class="link-text" x="{lx2:.1f}" y="{ly2:.1f}">{p2_label}</text>')
                            else:
                                svg.append(f'  <text class="link-text" x="{lx1:.1f}" y="{ly1:.1f}">{p2_label}</text>')
                                svg.append(f'  <text class="link-text" x="{lx2:.1f}" y="{ly2:.1f}">{p1_label}</text>')
            
            for host, node in self.map_nodes.items():
                x, y = node["x"], node["y"]
                ip = node["ip"]
                
                # Fetch loopback dynamically from DB
                loopback_ip = "N/A"
                scan_name = self.cb_map_scan.get().strip()
                if scan_name:
                    try:
                        conn = sqlite3.connect(self.db_path)
                        cursor = conn.cursor()
                        cursor.execute("SELECT ip_addr FROM interfaces WHERE scan_name=? AND ip=? AND name LIKE '%loopback%'", (scan_name, ip))
                        row = cursor.fetchone()
                        if row and row[0]:
                            loopback_ip = row[0]
                        conn.close()
                    except Exception:
                        pass
                
                is_selected = (host == self.selected_node_host)
                outline_color = "#A6E3A1" if is_selected else "#89B4FA"
                
                host_escaped = host.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                ip_escaped = ip.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                loopback_escaped = loopback_ip.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                
                rx1, ry1 = x - 70, y - 32
                svg.append(f'  <rect class="node-rect" x="{rx1:.1f}" y="{ry1:.1f}" width="140" height="64" stroke="{outline_color}" stroke-width="2" />')
                svg.append(f'  <text class="node-text" x="{x:.1f}" y="{(y - 12):.1f}">{host_escaped}</text>')
                svg.append(f'  <text class="node-ip" x="{x:.1f}" y="{(y + 2):.1f}">Mgmt: {ip_escaped}</text>')
                svg.append(f'  <text class="node-ip" x="{x:.1f}" y="{(y + 16):.1f}">Lo: {loopback_escaped}</text>')
                
            svg.append('</svg>')
            
            with open(file_path, "w", encoding="utf-8") as f:
                f.write("\n".join(svg))
                
            messagebox.showinfo("Success", f"Topology map successfully exported to SVG Vector Graphic:\n{file_path}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to export topology to SVG: {e}")

    def draw_map(self):
        max_x = 1600
        max_y = 1200
        for node in self.map_nodes.values():
            scaled_x = int(node["x"] * self.zoom_factor)
            scaled_y = int(node["y"] * self.zoom_factor)
            if scaled_x > max_x:
                max_x = scaled_x
            if scaled_y > max_y:
                max_y = scaled_y
        self.map_canvas.configure(scrollregion=(0, 0, max_x + 200, max_y + 200))

        self.draw_canvas_grid()
        self.map_canvas.delete("node")
        self.map_canvas.delete("node_text")
        self.map_canvas.delete("node_ip")
        self.map_canvas.delete("node_lo")
        self.map_canvas.delete("link")
        self.map_canvas.delete("link_desc")
        
        endpoint_groups = {}
        for link in self.map_links:
            pair = (min(link["node1"], link["node2"]), max(link["node1"], link["node2"]))
            endpoint_groups.setdefault(pair, []).append(link)
            
        for pair, group in endpoint_groups.items():
            n1 = self.map_nodes.get(pair[0])
            n2 = self.map_nodes.get(pair[1])
            if n1 and n2:
                x1, y1 = n1["x"] * self.zoom_factor, n1["y"] * self.zoom_factor
                x2, y2 = n2["x"] * self.zoom_factor, n2["y"] * self.zoom_factor
                
                dx = x2 - x1
                dy = y2 - y1
                dist = math.sqrt(dx*dx + dy*dy)
                
                if dist > 0:
                    nx = -dy / dist
                    ny = dx / dist
                    ux = dx / dist
                    uy = dy / dist
                else:
                    nx, ny = 0, 0
                    ux, uy = 0, 0
                
                # Check if this link passes through any other node's bounding area
                is_curved = False
                max_bend_needed = 0
                bend_sign = 1
                for other_host, other_node in self.map_nodes.items():
                    if other_host == pair[0] or other_host == pair[1]:
                        continue
                    x3, y3 = other_node["x"] * self.zoom_factor, other_node["y"] * self.zoom_factor
                    
                    if dist > 0:
                        proj_t = ((x3 - x1) * dx + (y3 - y1) * dy) / (dist * dist)
                        if 0.05 < proj_t < 0.95:
                            px = x1 + proj_t * dx
                            py = y1 + proj_t * dy
                            d_to_node = math.sqrt((x3 - px)**2 + (y3 - py)**2)
                            if d_to_node < 100 * self.zoom_factor:
                                is_curved = True
                                cross_prod = (x3 - px) * nx + (y3 - py) * ny
                                side_sign = -1 if cross_prod >= 0 else 1
                                bend_sign = side_sign
                                max_bend_needed = max(max_bend_needed, 120 * self.zoom_factor)
                
                bend_amount = max_bend_needed * bend_sign
                
                total_links = len(group)
                spacing = 12 * self.zoom_factor
                
                for idx, link in enumerate(group):
                    link_idx_in_map = self.map_links.index(link)
                    is_selected = (link_idx_in_map == self.selected_link_idx)
                    is_wireless = "wireless" in str(link.get("description", "")).lower() or self.is_link_wireless(link["node1"], link["node2"])
                    is_farm = "farm" in str(link.get("description", "")).lower() or self.is_link_farm(link["node1"], link["node2"])
                    
                    if is_selected:
                        color = "#FAB387"
                    elif is_wireless:
                        color = "#F9E2AF"  # Gold/Yellow for wireless links
                    elif is_farm:
                        color = "#F38BA8"  # Red/Rose for farm links
                    else:
                        color = "#89DCEB"
                        
                    width = max(1, int((3 if is_selected else 2) * self.zoom_factor))
                    dash_pattern = (6, 4) if is_wireless else None
                    
                    offset = (idx - (total_links - 1) / 2) * spacing
                    ox1 = x1 + nx * offset
                    oy1 = y1 + ny * offset
                    ox2 = x2 + nx * offset
                    oy2 = y2 + ny * offset
                    
                    if is_curved:
                        # Draw curved line using Bezier control point
                        cx_ctrl = ((x1 + x2) / 2) + nx * (bend_amount + offset)
                        cy_ctrl = ((y1 + y2) / 2) + ny * (bend_amount + offset)
                        line_id = self.map_canvas.create_line(
                            ox1, oy1, cx_ctrl, cy_ctrl, ox2, oy2, 
                            smooth=True, fill=color, width=width, dash=dash_pattern, tags=("link", link["link_id"])
                        )
                    else:
                        line_id = self.map_canvas.create_line(ox1, oy1, ox2, oy2, fill=color, width=width, dash=dash_pattern, tags=("link", link["link_id"]))
                    
                    link["line_id"] = line_id
                    
                    # Draw port labels near the ends of the line
                    if link.get("node1_port") and link.get("node2_port"):
                        p1_label = link["node1_port"].split("_")[0]
                        if link.get("node1_active_ports") and str(link["node1_active_ports"]).strip() != p1_label:
                            p1_label += f"\n({link['node1_active_ports']})"
                            
                        p2_label = link["node2_port"].split("_")[0]
                        if link.get("node2_active_ports") and str(link["node2_active_ports"]).strip() != p2_label:
                            p2_label += f"\n({link['node2_active_ports']})"
                        
                        label_stagger = (idx - (total_links - 1) / 2) * 22 * self.zoom_factor
                        port_offset_dist_1 = 115 * self.zoom_factor + label_stagger
                        port_offset_dist_2 = 115 * self.zoom_factor - label_stagger
                        
                        # Shift the text perpendicularly so it doesn't lay on the line
                        if offset >= 0:
                            text_perp = 18 * self.zoom_factor
                        else:
                            text_perp = -18 * self.zoom_factor
                            
                        lx1 = x1 + ux * port_offset_dist_1 + nx * (offset + text_perp)
                        ly1 = y1 + uy * port_offset_dist_1 + ny * (offset + text_perp)
                        lx2 = x2 - ux * port_offset_dist_2 + nx * (offset + text_perp)
                        ly2 = y2 - uy * port_offset_dist_2 + ny * (offset + text_perp)
                        
                        f_port = max(5, int(8 * self.zoom_factor))
                        if link["node1"] == pair[0]:
                            self.map_canvas.create_text(lx1, ly1, text=p1_label, fill="#A6ADC8", font=(FONT_FAMILY, f_port, "bold"), tags=("link_desc", link["link_id"]))
                            self.map_canvas.create_text(lx2, ly2, text=p2_label, fill="#A6ADC8", font=(FONT_FAMILY, f_port, "bold"), tags=("link_desc", link["link_id"]))
                        else:
                            self.map_canvas.create_text(lx1, ly1, text=p2_label, fill="#A6ADC8", font=(FONT_FAMILY, f_port, "bold"), tags=("link_desc", link["link_id"]))
                            self.map_canvas.create_text(lx2, ly2, text=p1_label, fill="#A6ADC8", font=(FONT_FAMILY, f_port, "bold"), tags=("link_desc", link["link_id"]))

        for host, node in self.map_nodes.items():
            x, y = node["x"] * self.zoom_factor, node["y"] * self.zoom_factor
            ip = node["ip"]
            
            # Query loopback dynamically from DB
            loopback_ip = "N/A"
            scan_name = self.cb_map_scan.get().strip()
            if scan_name:
                try:
                    conn = sqlite3.connect(self.db_path)
                    cursor = conn.cursor()
                    cursor.execute("SELECT ip_addr FROM interfaces WHERE scan_name=? AND ip=? AND name LIKE '%loopback%'", (scan_name, ip))
                    row = cursor.fetchone()
                    if row and row[0]:
                        loopback_ip = row[0]
                    conn.close()
                except Exception:
                    pass
            
            is_selected = (host == self.selected_node_host)
            outline_color = "#A6E3A1" if is_selected else "#89B4FA"
            
            box_w = 95 * self.zoom_factor
            box_h = 32 * self.zoom_factor
            rect_id = self.map_canvas.create_rectangle(x - box_w, y - box_h, x + box_w, y + box_h, fill="#313244", outline=outline_color, width=max(1, int(2 * self.zoom_factor)), tags=("node", host))
            
            f_title = max(6, int(9 * self.zoom_factor))
            f_detail = max(5, int(8 * self.zoom_factor))
            text_id = self.map_canvas.create_text(x, y - 16 * self.zoom_factor, text=host, fill="#CDD6F4", font=(FONT_FAMILY, f_title, "bold"), tags=("node_text", host))
            ip_id = self.map_canvas.create_text(x, y, text=f"Mgmt: {ip}", fill="#A6ADC8", font=(FONT_FAMILY, f_detail), tags=("node_ip", host))
            lo_id = self.map_canvas.create_text(x, y + 14 * self.zoom_factor, text=f"Lo: {loopback_ip}", fill="#A6ADC8", font=(FONT_FAMILY, f_detail), tags=("node_lo", host))

    def get_group(self, name):
        n = name.upper()
        for g in CONFIG["site_groups"]:
            if g in n:
                return g
        return n

    def is_link_wireless(self, h1, h2):
        h1_lower = h1.lower()
        h2_lower = h2.lower()
        
        # Local connections to farms/SH switches are not wireless
        if "farm" in h1_lower or "sh" in h1_lower or "farm" in h2_lower or "sh" in h2_lower:
            return False
            
        # Local connection to cooling room is not wireless
        if "cooling" in h1_lower or "cooling" in h2_lower:
            return False
            
        is_h1_dis = "dis" in h1_lower
        is_h2_dis = "dis" in h2_lower
        
        g1 = self.get_group(h1)
        g2 = self.get_group(h2)
        
        if g1 == g2:
            return False
            
        if is_h1_dis and is_h2_dis:
            return True
            
        is_h1_core = "core" in h1_lower
        is_h2_core = "core" in h2_lower
        if (is_h1_dis and is_h2_core) or (is_h2_dis and is_h1_core):
            return True
            
        if (is_h1_dis and g1 != g2) or (is_h2_dis and g1 != g2):
            return True
            
        return False

    def is_link_farm(self, h1, h2):
        h1_lower = h1.lower()
        h2_lower = h2.lower()
        
        is_h1_core_or_dis = "core" in h1_lower or "dis" in h1_lower
        is_h2_core_or_dis = "core" in h2_lower or "dis" in h2_lower
        
        is_h1_farm = "farm" in h1_lower or h1_lower.endswith("-sh") or "baw2-farm" in h1_lower
        is_h2_farm = "farm" in h2_lower or h2_lower.endswith("-sh") or "baw2-farm" in h2_lower
        
        if (is_h1_core_or_dis and is_h2_farm) or (is_h2_core_or_dis and is_h1_farm):
            return True
        return False

    def auto_generate_map(self):
        scan_name = self.cb_map_scan.get().strip()
        if not scan_name:
            messagebox.showwarning("Warning", "Please select a target database scan first.")
            return
            
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT host, ip FROM devices WHERE scan_name=?", (scan_name,))
            devices = cursor.fetchall()
            
            cursor.execute("SELECT ip, name, allowed_vlans, active_ports, blocked_ports, stp_state FROM trunks WHERE scan_name=?", (scan_name,))
            trunks = cursor.fetchall()

            # Query LLDP neighbors if table exists
            try:
                cursor.execute("SELECT ip, local_port, neighbor_host, neighbor_port FROM lldp_neighbors WHERE scan_name=?", (scan_name,))
                lldp_links = cursor.fetchall()
            except sqlite3.OperationalError:
                lldp_links = []
                
            try:
                cursor.execute("SELECT ip, config FROM device_backups WHERE scan_name=?", (scan_name,))
                device_backups_list = cursor.fetchall()
            except sqlite3.OperationalError:
                device_backups_list = []
                
            conn.close()
        except Exception as e:
            messagebox.showerror("Error", f"Failed to read devices from database:\n{e}")
            return
            
        if not devices:
            messagebox.showwarning("No Devices", f"No switch devices found in scan '{scan_name}'. Please perform a DB sync first.")
            return
            
        self.map_nodes = {}
        self.map_links = []
        self.selected_node_host = None
        self.selected_link_idx = None
        self.selected_node_for_link = None
        
        import networkx as nx
        G = nx.Graph()
        
        ip_to_host = {d[1]: d[0] for d in devices}
        
        for host, ip in devices:
            G.add_node(host)
            
        added_links = set()

        # Use class method for hostname normalization
        normalized_to_host = {self.normalize_hostname(host): host for host, ip in devices}

        # 1. Build edges using LLDP neighbor data if available
        if lldp_links:
            for ip, local_port, neighbor_host, neighbor_port in lldp_links:
                host1 = ip_to_host.get(ip)
                if not host1:
                    continue
                
                # Normalize and match neighbor_host
                norm_neigh = self.normalize_hostname(neighbor_host)
                host2 = normalized_to_host.get(norm_neigh)
                
                # Check IP fallback
                if not host2:
                    for hip, hname in devices:
                        if neighbor_host == hip:
                            host2 = hname
                            break
                            
                if host2 and host1 != host2:
                    # Only skip links where the port/interface name itself contains 'vrrp'
                    # Do NOT skip all links between hosts that happen to have a VRRP OSPF relationship
                    if any(x and 'vrrp' in str(x).lower() for x in (local_port, neighbor_port)):
                        self.log(f"[INFO] Skipping LLDP VRRP interface link {local_port} <-> {neighbor_port} between {host1} and {host2}.\n")
                        continue
                        
                    conn_key = tuple(sorted([(host1, local_port), (host2, neighbor_port)]))
                    if conn_key not in added_links:
                        added_links.add(conn_key)
                        G.add_edge(host1, host2)
                        
                        link_id = f"link_{int(time.time() * 1000)}_{len(self.map_links)}"
                        is_w = self.is_link_wireless(host1, host2)
                        is_f = self.is_link_farm(host1, host2)
                        if is_w:
                            desc = f"[Wireless Link] {local_port} <-> {neighbor_port}"
                        elif is_f:
                            # Show the other device name and port for farm links
                            h1l, h2l = host1.lower(), host2.lower()
                            h1_is_farm = "farm" in h1l or h1l.endswith("-sh") or "baw2-farm" in h1l
                            h2_is_farm = "farm" in h2l or h2l.endswith("-sh") or "baw2-farm" in h2l
                            if h1_is_farm and not h2_is_farm:
                                desc = f"[Farm Link] To {host2}:{neighbor_port}"
                            elif h2_is_farm and not h1_is_farm:
                                desc = f"[Farm Link] To {host1}:{local_port}"
                            else:
                                desc = f"[Farm Link] {host1}:{local_port} <-> {host2}:{neighbor_port}"
                        else:
                            desc = f"{local_port} <-> {neighbor_port}"
                        self.map_links.append({
                            "link_id": link_id,
                            "node1": host1,
                            "node2": host2,
                            "description": desc,
                            "node1_port": local_port,
                            "node2_port": neighbor_port,
                            "node1_active_ports": local_port,
                            "node2_active_ports": neighbor_port
                        })

        # 2. Fallback to trunk heuristics for switches/connections not already linked
        for i, (ip1, name1, allowed1, active1, blocked1, stp1) in enumerate(trunks):
            host1 = ip_to_host.get(ip1)
            if not host1:
                continue
            if 'vrrp' in name1.lower():
                continue
            for j, (ip2, name2, allowed2, active2, blocked2, stp2) in enumerate(trunks):
                if i >= j or ip1 == ip2:
                    continue
                host2 = ip_to_host.get(ip2)
                if not host2:
                    continue
                if 'vrrp' in name2.lower():
                    continue
                
                # If they are already connected in the topology, skip trunk matching
                if G.has_edge(host1, host2):
                    continue
                
                # Note: VRRP trunk names are already filtered at lines 4137/4145
                # Do NOT use is_vrrp_neighbor here as it blocks ALL links between VRRP peers
                
                h1_clean = self.normalize_hostname(host1)
                h2_clean = self.normalize_hostname(host2)
                n1_clean = self.normalize_hostname(name1)
                n2_clean = self.normalize_hostname(name2)
                
                # Substring match on clean, prefix-stripped names
                if (h2_clean in n1_clean or n1_clean in h2_clean or (len(n1_clean) >= 3 and n1_clean in h2_clean)) and \
                   (h1_clean in n2_clean or n2_clean in h1_clean or (len(n2_clean) >= 3 and n2_clean in h1_clean)):
                    # Prevent false positive distribution switch matches across different sites/groups
                    g1 = self.get_group(host1)
                    g2 = self.get_group(host2)
                    if ("dis" in host1.lower() or "dis" in host2.lower()) and g1 != g2:
                        continue
                    pair_key = tuple(sorted([(host1, name1), (host2, name2)]))
                    if pair_key not in added_links:
                        added_links.add(pair_key)
                        G.add_edge(host1, host2)
                        
                        link_id = f"link_{int(time.time() * 1000)}_{len(self.map_links)}"
                        is_w = self.is_link_wireless(host1, host2)
                        is_f = self.is_link_farm(host1, host2)
                        if is_w:
                            desc = f"[Wireless Link] {name1} <-> {name2} (Trunk Heuristic)"
                        elif is_f:
                            # Show the other device name and port for farm links
                            h1l, h2l = host1.lower(), host2.lower()
                            h1_is_farm = "farm" in h1l or h1l.endswith("-sh") or "baw2-farm" in h1l
                            h2_is_farm = "farm" in h2l or h2l.endswith("-sh") or "baw2-farm" in h2l
                            if h1_is_farm and not h2_is_farm:
                                desc = f"[Farm Link] To {host2}:{name2}"
                            elif h2_is_farm and not h1_is_farm:
                                desc = f"[Farm Link] To {host1}:{name1}"
                            else:
                                desc = f"[Farm Link] {host1}:{name1} <-> {host2}:{name2}"
                        else:
                            desc = f"{name1} <-> {name2} (Trunk Heuristic)"
                        self.map_links.append({
                            "link_id": link_id,
                            "node1": host1,
                            "node2": host2,
                            "description": desc,
                            "node1_port": name1,
                            "node2_port": name2,
                            "node1_active_ports": active1,
                            "node2_active_ports": active2
                        })
                        
        # 3. Fallback to Physical Port Descriptions (for ports without LLDP or Trunks)
        devices_sorted = sorted(devices, key=lambda x: len(self.normalize_hostname(x[0])), reverse=True)
        for backup_ip, config in device_backups_list:
            host1 = ip_to_host.get(backup_ip)
            if not host1: continue
            
            m_block = re.search(r'config switch physical-port(.*?)^\s*end', config, re.DOTALL | re.MULTILINE)
            if not m_block: continue
            phys_block = m_block.group(1)
            
            for port_match in re.finditer(r'edit\s+"([^"]+)"(.*?)(?=^\s*edit|^\s*$)', phys_block, re.DOTALL | re.MULTILINE):
                local_port = port_match.group(1)
                port_body = port_match.group(2)
                
                desc_match = re.search(r'set description\s+"([^"]+)"', port_body)
                if not desc_match: continue
                desc = desc_match.group(1)
                
                if 'vrrp' in desc.lower(): continue
                desc_clean = self.normalize_hostname(desc)
                
                for host2, ip2 in devices_sorted:
                    if host1 == host2: continue
                    if G.has_edge(host1, host2): continue
                    
                    h2_clean = self.normalize_hostname(host2)
                    if h2_clean in desc_clean:
                        # Ensure we don't accidentally match cross-site switches (e.g. SITE-A vs SITE-B)
                        g1 = self.get_group(host1)
                        g2 = self.get_group(host2)
                        if ("dis" in host1.lower() or "dis" in host2.lower()) and g1 != g2:
                            continue
                            
                        neighbor_port = ""
                        p_match = re.search(r'-?p(?:ort)?(\d+)', desc, re.IGNORECASE)
                        if p_match:
                            neighbor_port = "port" + p_match.group(1)
                            
                        conn_key = tuple(sorted([(host1, local_port), (host2, neighbor_port)]))
                        if conn_key not in added_links:
                            added_links.add(conn_key)
                            G.add_edge(host1, host2)
                            
                            link_id = f"link_{int(time.time() * 1000)}_{len(self.map_links)}"
                            self.map_links.append({
                                "link_id": link_id,
                                "node1": host1,
                                "node2": host2,
                                "description": f"{local_port} <-> {neighbor_port} (Desc: {desc})",
                                "node1_port": local_port,
                                "node2_port": neighbor_port,
                                "node1_active_ports": local_port,
                                "node2_active_ports": neighbor_port
                            })
                        break

        # Compute clean non-overlapping hierarchical grid layout
        pos = {}
        occupied_coords = set()  # Set of (x, y) coordinates
        
        # Spacing parameters
        GRID_X_SPACING = 480
        GRID_Y_SPACING = 350
        
        # Helper: collision resolution
        def find_free_grid_slot(target_x, target_y, occupied):
            tx = round(target_x / 40) * 40
            ty = round(target_y / 40) * 40
            
            def is_conflict(x, y):
                for ox, oy in occupied:
                    if abs(x - ox) < 400 and abs(y - oy) < 280:
                        return True
                return False
                
            if not is_conflict(tx, ty):
                return tx, ty
                
            # Search nearby slots on the same Y row first, then adjust Y
            for dy_offset in [0, 1, -1, 2, -2]:
                y = ty + dy_offset * GRID_Y_SPACING
                for dx_offset in [1, -1, 2, -2, 3, -3, 4, -4, 5, -5]:
                    x = tx + dx_offset * GRID_X_SPACING
                    if 80 <= x <= 4000 and 40 <= y <= 3000:
                        if not is_conflict(x, y):
                            return x, y
            # Fallback: search whole grid
            for y in range(120, 3000, 40):
                for x in range(120, 4000, 40):
                    if not is_conflict(x, y):
                        return x, y
            return tx, ty

        # Check if we can use predefined layouts for standard switches
        predefined = {k.lower(): tuple(v) for k, v in CONFIG["topology_layout"].items()}
        
        use_predefined = False
        devices_lower = [d[0].lower().replace('_', '-') for d in devices]
        matching_count = sum(1 for d in devices_lower if d in predefined)
        if matching_count >= 5:
            use_predefined = True
            
        if use_predefined:
            for host, ip in devices:
                clean_h = host.lower().replace('_', '-')
                if clean_h in predefined:
                    pos[host] = predefined[clean_h]
                    occupied_coords.add(predefined[clean_h])
            
            # Place any remaining switches that are not predefined
            for host, ip in devices:
                if host not in pos:
                    cx, cy = find_free_grid_slot(800, 600, occupied_coords)
                    pos[host] = (cx, cy)
                    occupied_coords.add((cx, cy))
        else:
            # Find connected components
            components = list(nx.connected_components(G))
            components.sort(key=len, reverse=True)
            
            comp_x_offset = 160
            
            for comp in components:
                # 1. Identify core nodes in this component
                cores = [n for n in comp if "core" in n.lower()]
                if not cores:
                    max_deg = max(G.degree(n) for n in comp)
                    cores = [n for n in comp if G.degree(n) == max_deg]
                    
                # Order cores linearly
                core_subgraph = G.subgraph(cores)
                start_node = min(cores, key=lambda n: core_subgraph.degree(n)) if cores else None
                
                ordered_cores = []
                if start_node:
                    visited_cores = set()
                    queue = [start_node]
                    while queue:
                        curr = queue.pop(0)
                        if curr not in visited_cores:
                            visited_cores.add(curr)
                            ordered_cores.append(curr)
                            for nbr in sorted(list(core_subgraph.neighbors(curr))):
                                if nbr not in visited_cores:
                                    queue.append(nbr)
                    for c in sorted(cores):
                        if c not in visited_cores:
                            ordered_cores.append(c)
                            visited_cores.add(c)
                else:
                    ordered_cores = sorted(list(cores))
                    
                y_core = 480
                
                # Place cores
                for idx, core in enumerate(ordered_cores):
                    cx = comp_x_offset + idx * GRID_X_SPACING * 1.5
                    cy = y_core
                    cx = round(cx / 40) * 40
                    cy = round(cy / 40) * 40
                    pos[core] = (cx, cy)
                    occupied_coords.add((cx, cy))
                    
                # 2. Assign BFS layers and parents from backbone
                visited = set(cores)
                parent_map = {}
                queue = list(ordered_cores)
                bfs_level = {c: 0 for c in cores}
                
                while queue:
                    curr = queue.pop(0)
                    curr_x, curr_y = pos[curr]
                    
                    neighbors = sorted(list(G.neighbors(curr)))
                    children_above = []
                    children_below = []
                    
                    for nbr in neighbors:
                        if nbr not in visited:
                            visited.add(nbr)
                            parent_map[nbr] = curr
                            bfs_level[nbr] = bfs_level[curr] + 1
                            queue.append(nbr)
                            
                            # Decide row placement (above vs below core)
                            is_above = False
                            if bfs_level[curr] == 0:
                                if "dis" in nbr.lower() or "access" in nbr.lower():
                                    is_above = True
                            
                            if is_above:
                                children_above.append(nbr)
                            else:
                                children_below.append(nbr)
                                
                    # Place children above
                    if children_above:
                        num_above = len(children_above)
                        for i, child in enumerate(children_above):
                            offset_x = (i - (num_above - 1) / 2) * GRID_X_SPACING
                            cx = curr_x + offset_x
                            cy = curr_y - GRID_Y_SPACING
                            cx, cy = find_free_grid_slot(cx, cy, occupied_coords)
                            pos[child] = (cx, cy)
                            occupied_coords.add((cx, cy))
                            
                    # Place children below
                    if children_below:
                        num_below = len(children_below)
                        for i, child in enumerate(children_below):
                            offset_x = (i - (num_below - 1) / 2) * GRID_X_SPACING
                            cx = curr_x + offset_x
                            cy = curr_y + GRID_Y_SPACING
                            cx, cy = find_free_grid_slot(cx, cy, occupied_coords)
                            pos[child] = (cx, cy)
                            occupied_coords.add((cx, cy))
                            
                # Place any remaining nodes in component that might have been missed
                for node in comp:
                    if node not in pos:
                        cx = comp_x_offset
                        cy = y_core
                        cx, cy = find_free_grid_slot(cx, cy, occupied_coords)
                        pos[node] = (cx, cy)
                        occupied_coords.add((cx, cy))
                        
                # Update comp_x_offset for next component
                comp_xs = [pos[n][0] for n in comp if n in pos]
                if comp_xs:
                    comp_x_offset = max(comp_xs) + GRID_X_SPACING * 2
                
        # Populate map_nodes with generated coords
        max_x = 1600
        max_y = 1200
        for host, ip in devices:
            coords = pos.get(host, [800, 600])
            cx = max(80, coords[0])
            cy = max(40, coords[1])
            cx = round(cx / 40) * 40
            cy = round(cy / 40) * 40
            self.map_nodes[host] = {"ip": ip, "x": cx, "y": cy}
            if cx > max_x:
                max_x = cx
            if cy > max_y:
                max_y = cy
                
        # Adjust canvas scrollregion dynamically to fit the layout
        self.map_canvas.configure(scrollregion=(0, 0, max_x + 200, max_y + 200))
        
        self.draw_map()
        self.log(f"[INFO] Auto-generated visual network map for scan '{scan_name}' using clean hierarchical grid layout.\n")

    def auto_draw_from_db(self):
        scan_name = self.cb_map_scan.get().strip()
        if not scan_name:
            messagebox.showwarning("Warning", "Please select a target database scan first.")
            return
            
        self.auto_generate_map()
        
        # Save the automatically drawn map to database
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM topology_nodes WHERE scan_name=?", (scan_name,))
            cursor.execute("DELETE FROM topology_links WHERE scan_name=?", (scan_name,))
            
            for host, node in self.map_nodes.items():
                cursor.execute(
                    "INSERT INTO topology_nodes (scan_name, host, ip, x, y) VALUES (?, ?, ?, ?, ?)",
                    (scan_name, host, node["ip"], node["x"], node["y"])
                )
                
            for link in self.map_links:
                cursor.execute(
                    "INSERT INTO topology_links (scan_name, link_id, node1, node2, description, node1_port, node2_port, node1_active_ports, node2_active_ports) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (scan_name, link["link_id"], link["node1"], link["node2"], link["description"], link.get("node1_port", ""), link.get("node2_port", ""), link.get("node1_active_ports", ""), link.get("node2_active_ports", ""))
                )
            conn.commit()
            conn.close()
            self.log(f"[SUCCESS] Auto-drawn map topology from scan '{scan_name}' neighbors/trunks and saved to DB.\n")
            messagebox.showinfo("Auto-Draw Complete", f"Successfully built topology map from database and saved to scan '{scan_name}'!")
        except Exception as e:
            self.log(f"[WARNING] Auto-draw save failed: {e}\n")
            messagebox.showerror("Error", f"Failed to save auto-drawn topology:\n{e}")

    def show_add_map_node_dialog(self):
        scan_name = self.cb_map_scan.get().strip()
        if not scan_name:
            messagebox.showwarning("Warning", "Please select a target database scan first.")
            return
            
        dialog = tk.Toplevel(self.root)
        dialog.title("Add Switch Node")
        dialog.geometry("380x200")
        dialog.configure(bg=BG_CARD)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        
        dialog.update_idletasks()
        pw = self.root.winfo_width()
        ph = self.root.winfo_height()
        px = self.root.winfo_x()
        py = self.root.winfo_y()
        dialog.geometry(f"+{px + pw//2 - 190}+{py + ph//2 - 100}")
        
        lbl_title = tk.Label(dialog, text="Add Switch to Topology Map", font=(FONT_FAMILY, 11, "bold"), fg=ACCENT_BLUE, bg=BG_CARD)
        lbl_title.pack(pady=10)
        
        form_frame = tk.Frame(dialog, bg=BG_CARD)
        form_frame.pack(padx=20, pady=5, fill=tk.X)
        
        lbl_sel = tk.Label(form_frame, text="Select Switch:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD)
        lbl_sel.grid(row=0, column=0, sticky="w", pady=5)
        
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT host, ip FROM devices WHERE scan_name=?", (scan_name,))
            devices = cursor.fetchall()
            conn.close()
        except Exception:
            devices = []
            
        available = [f"{d[0]} ({d[1]})" for d in devices if d[0] not in self.map_nodes]
        available.append("Custom Switch...")
        
        cb_dev = ttk.Combobox(form_frame, values=available, font=(FONT_FAMILY, 10), state="readonly")
        cb_dev.grid(row=0, column=1, sticky="ew", padx=(10, 0), pady=5)
        if available:
            cb_dev.set(available[0])
            
        lbl_host = tk.Label(form_frame, text="Custom Name:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD)
        lbl_host.grid(row=1, column=0, sticky="w", pady=5)
        entry_host = tk.Entry(form_frame, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10))
        entry_host.grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=5)
        
        lbl_ip = tk.Label(form_frame, text="Custom IP:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD)
        lbl_ip.grid(row=2, column=0, sticky="w", pady=5)
        entry_ip = tk.Entry(form_frame, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10))
        entry_ip.grid(row=2, column=1, sticky="ew", padx=(10, 0), pady=5)
        
        form_frame.columnconfigure(1, weight=1)
        
        def on_combobox_select(e):
            val = cb_dev.get()
            if val == "Custom Switch...":
                entry_host.config(state="normal")
                entry_ip.config(state="normal")
            else:
                entry_host.config(state="disabled")
                entry_ip.config(state="disabled")
                
        cb_dev.bind("<<ComboboxSelected>>", on_combobox_select)
        on_combobox_select(None)
        
        def save_node():
            val = cb_dev.get()
            if val == "Custom Switch...":
                host = entry_host.get().strip()
                ip = entry_ip.get().strip()
                if not host or not ip:
                    messagebox.showwarning("Incomplete", "Please specify custom name and IP.", parent=dialog)
                    return
            else:
                host = val.split(" (")[0]
                ip = val.split(" (")[-1].rstrip(")")
                
            if host in self.map_nodes:
                messagebox.showwarning("Exists", "Switch node already exists on map.", parent=dialog)
                return
                
            self.map_nodes[host] = {"ip": ip, "x": 800, "y": 600}
            self.draw_map()
            dialog.destroy()
            
        btn_add_node = ttk.Button(dialog, text="Add to Map", command=save_node, style="Modern.TButton")
        btn_add_node.pack(pady=10)

    def enter_connect_mode(self):
        self.selected_node_for_link = None
        self.selected_node_host = None
        self.selected_link_idx = None
        self.map_mode = "connect"
        self.lbl_map_mode.config(text="Connecting: click first switch...")
        self.draw_map()

    def delete_selected_map_element(self):
        if self.selected_node_host:
            host = self.selected_node_host
            self.map_links = [l for l in self.map_links if l["node1"] != host and l["node2"] != host]
            self.map_nodes.pop(host, None)
            self.selected_node_host = None
            self.lbl_map_mode.config(text="Mode: Select & Move")
            self.draw_map()
        elif self.selected_link_idx is not None:
            idx = self.selected_link_idx
            self.map_links.pop(idx)
            self.selected_link_idx = None
            self.lbl_map_mode.config(text="Mode: Select & Move")
            self.draw_map()

    def on_canvas_click(self, event):
        cx = self.map_canvas.canvasx(event.x) / self.zoom_factor
        cy = self.map_canvas.canvasy(event.y) / self.zoom_factor
        
        clicked_node = None
        for host, node in self.map_nodes.items():
            x, y = node["x"], node["y"]
            if x - 95 <= cx <= x + 95 and y - 32 <= cy <= y + 32:
                clicked_node = host
                break
                
        if self.map_mode == "connect":
            if clicked_node:
                if not self.selected_node_for_link:
                    self.selected_node_for_link = clicked_node
                    self.lbl_map_mode.config(text=f"Connecting: click peer for {clicked_node}")
                    
                    scaled_x = self.map_nodes[clicked_node]["x"] * self.zoom_factor
                    scaled_y = self.map_nodes[clicked_node]["y"] * self.zoom_factor
                    self.map_canvas.create_rectangle(
                        scaled_x - 100 * self.zoom_factor,
                        scaled_y - 38 * self.zoom_factor,
                        scaled_x + 100 * self.zoom_factor,
                        scaled_y + 38 * self.zoom_factor,
                        outline="#FAB387", dash=(4, 4), width=max(1, int(2 * self.zoom_factor)), tags="temp_highlight"
                    )
                else:
                    peer = clicked_node
                    first = self.selected_node_for_link
                    self.map_canvas.delete("temp_highlight")
                    
                    if peer == first:
                        messagebox.showwarning("Connection Error", "Cannot connect a switch to itself.")
                        self.selected_node_for_link = None
                        self.map_mode = "select"
                        self.lbl_map_mode.config(text="Mode: Select & Move")
                        return
                        
                    import tkinter.simpledialog as simpledialog
                    desc = simpledialog.askstring(
                        "Connection Detail", 
                        f"Enter trunk/connection description between {first} and {peer}:", 
                        initialvalue="Trunk Link", parent=self.root
                    )
                    if desc is None:
                        self.selected_node_for_link = None
                        self.map_mode = "select"
                        self.lbl_map_mode.config(text="Mode: Select & Move")
                        return
                        
                    desc = desc.strip() or "Trunk Link"
                    link_id = f"link_{int(time.time() * 1000)}"
                    self.map_links.append({
                        "link_id": link_id,
                        "node1": first,
                        "node2": peer,
                        "description": desc
                    })
                    
                    self.selected_node_for_link = None
                    self.map_mode = "select"
                    self.lbl_map_mode.config(text="Mode: Select & Move")
                    self.draw_map()
            else:
                self.map_canvas.delete("temp_highlight")
                self.selected_node_for_link = None
                self.map_mode = "select"
                self.lbl_map_mode.config(text="Mode: Select & Move")
            return
            
        if self.map_mode == "select":
            if clicked_node:
                self.selected_node_host = clicked_node
                self.selected_link_idx = None
                self.drag_start_x = cx
                self.drag_start_y = cy
                self.lbl_map_mode.config(text=f"Selected Switch: {clicked_node}")
                self.draw_map()
            else:
                clicked_link_idx = None
                min_dist = 8.0
                
                endpoint_groups = {}
                for link in self.map_links:
                    pair = (min(link["node1"], link["node2"]), max(link["node1"], link["node2"]))
                    endpoint_groups.setdefault(pair, []).append(link)
                    
                for idx, link in enumerate(self.map_links):
                    n1 = self.map_nodes.get(link["node1"])
                    n2 = self.map_nodes.get(link["node2"])
                    if n1 and n2:
                        x1, y1 = n1["x"], n1["y"]
                        x2, y2 = n2["x"], n2["y"]
                        
                        pair = (min(link["node1"], link["node2"]), max(link["node1"], link["node2"]))
                        group = endpoint_groups[pair]
                        link_idx = group.index(link)
                        total_links = len(group)
                        
                        if total_links > 1:
                            dx = x2 - x1
                            dy = y2 - y1
                            dist = math.sqrt(dx*dx + dy*dy)
                            if dist > 0:
                                nx = -dy / dist
                                ny = dx / dist
                                spacing = 12
                                offset = (link_idx - (total_links - 1) / 2) * spacing
                                ox1 = x1 + nx * offset
                                oy1 = y1 + ny * offset
                                ox2 = x2 + nx * offset
                                oy2 = y2 + ny * offset
                            else:
                                ox1, oy1, ox2, oy2 = x1, y1, x2, y2
                        else:
                            ox1, oy1, ox2, oy2 = x1, y1, x2, y2
                            
                        dx = ox2 - ox1
                        dy = oy2 - oy1
                        if dx == 0 and dy == 0:
                            d = math.sqrt((cx - ox1)**2 + (cy - oy1)**2)
                        else:
                            t = ((cx - ox1) * dx + (cy - oy1) * dy) / (dx*dx + dy*dy)
                            t = max(0, min(1, t))
                            proj_x = ox1 + t * dx
                            proj_y = oy1 + t * dy
                            d = math.sqrt((cx - proj_x)**2 + (cy - proj_y)**2)
                            
                        if d < min_dist:
                            min_dist = d
                            clicked_link_idx = idx
                            
                if clicked_link_idx is not None:
                    self.selected_link_idx = clicked_link_idx
                    self.selected_node_host = None
                    self.lbl_map_mode.config(text=f"Selected Link: {self.map_links[clicked_link_idx]['description']}")
                else:
                    self.selected_node_host = None
                    self.selected_link_idx = None
                    self.lbl_map_mode.config(text="Mode: Select & Move")
                self.draw_map()

    def on_canvas_drag(self, event):
        if self.map_mode == "select" and self.selected_node_host:
            cx = self.map_canvas.canvasx(event.x) / self.zoom_factor
            cy = self.map_canvas.canvasy(event.y) / self.zoom_factor
            
            # Dynamically retrieve scroll region boundaries
            scrollregion = self.map_canvas.cget("scrollregion")
            max_x, max_y = 1600, 1200
            if scrollregion:
                try:
                    parts = [float(p) for p in scrollregion.split()]
                    if len(parts) == 4:
                        max_x, max_y = parts[2] / self.zoom_factor, parts[3] / self.zoom_factor
                except Exception:
                    pass
            
            cx = max(80, min(max_x - 80, cx))
            cy = max(40, min(max_y - 40, cy))
            
            cx = round(cx / 20) * 20
            cy = round(cy / 20) * 20
            
            self.map_nodes[self.selected_node_host]["x"] = cx
            self.map_nodes[self.selected_node_host]["y"] = cy
            
            self.draw_map()

    def on_canvas_release(self, event):
        pass

    def on_canvas_double_click(self, event):
        cx = self.map_canvas.canvasx(event.x) / self.zoom_factor
        cy = self.map_canvas.canvasy(event.y) / self.zoom_factor
        
        clicked_node = None
        for host, node in self.map_nodes.items():
            x, y = node["x"], node["y"]
            if x - 95 <= cx <= x + 95 and y - 32 <= cy <= y + 32:
                clicked_node = host
                break
                
        if clicked_node:
            self.show_node_ports_dialog(clicked_node)
            return
            
        clicked_link_idx = None
        min_dist = 8.0
        
        endpoint_groups = {}
        for link in self.map_links:
            pair = (min(link["node1"], link["node2"]), max(link["node1"], link["node2"]))
            endpoint_groups.setdefault(pair, []).append(link)
            
        for idx, link in enumerate(self.map_links):
            n1 = self.map_nodes.get(link["node1"])
            n2 = self.map_nodes.get(link["node2"])
            if n1 and n2:
                x1, y1 = n1["x"], n1["y"]
                x2, y2 = n2["x"], n2["y"]
                
                pair = (min(link["node1"], link["node2"]), max(link["node1"], link["node2"]))
                group = endpoint_groups[pair]
                link_idx = group.index(link)
                total_links = len(group)
                
                if total_links > 1:
                    dx = x2 - x1
                    dy = y2 - y1
                    dist = math.sqrt(dx*dx + dy*dy)
                    if dist > 0:
                        nx = -dy / dist
                        ny = dx / dist
                        spacing = 12
                        offset = (link_idx - (total_links - 1) / 2) * spacing
                        ox1 = x1 + nx * offset
                        oy1 = y1 + ny * offset
                        ox2 = x2 + nx * offset
                        oy2 = y2 + ny * offset
                    else:
                        ox1, oy1, ox2, oy2 = x1, y1, x2, y2
                else:
                    ox1, oy1, ox2, oy2 = x1, y1, x2, y2
                    
                dx = ox2 - ox1
                dy = oy2 - oy1
                if dx == 0 and dy == 0:
                    d = math.sqrt((cx - ox1)**2 + (cy - oy1)**2)
                else:
                    t = ((cx - ox1) * dx + (cy - oy1) * dy) / (dx*dx + dy*dy)
                    t = max(0, min(1, t))
                    proj_x = ox1 + t * dx
                    proj_y = oy1 + t * dy
                    d = math.sqrt((cx - proj_x)**2 + (cy - proj_y)**2)
                    
                if d < min_dist:
                    min_dist = d
                    clicked_link_idx = idx
                    
        if clicked_link_idx is not None:
            self.show_link_action_dialog(clicked_link_idx)

    def show_link_action_dialog(self, link_idx):
        link = self.map_links[link_idx]
        node1 = link["node1"]
        node2 = link["node2"]
        port1 = link.get("node1_port", "N/A")
        port2 = link.get("node2_port", "N/A")
        ports1 = link.get("node1_active_ports", "")
        ports2 = link.get("node2_active_ports", "")
        
        ip1 = self.map_nodes[node1]["ip"]
        ip2 = self.map_nodes[node2]["ip"]
        
        dialog = tk.Toplevel(self.root)
        dialog.title("Link Management Console")
        dialog.geometry("580x380")
        dialog.configure(bg=BG_CARD)
        dialog.transient(self.root)
        dialog.grab_set()
        
        lbl_title = tk.Label(dialog, text=f"Link Control: {node1} <-> {node2}", font=(FONT_FAMILY, 12, "bold"), fg=ACCENT_BLUE, bg=BG_CARD)
        lbl_title.pack(pady=15)
        
        info_frame = tk.Frame(dialog, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        info_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
        
        def run_shut_port(ip, host, port_name, active_ports_str, action):
            def worker():
                self.log(f"[INFO] Connecting to {host} ({ip}) to change interface {port_name} status to {action}...\n")
                try:
                    ssh, shell = self.get_ssh_shell(ip)
                    
                    ports_to_config = []
                    if active_ports_str:
                        ports_to_config = [p.strip() for p in active_ports_str.split(",") if p.strip()]
                    else:
                        ports_to_config = [port_name]
                        
                    cmds = []
                    cmds.append("config switch physical-port")
                    status_val = "down" if action == "shut" else "up"
                    for p in ports_to_config:
                        cmds.extend([f'edit "{p}"', f"set status {status_val}", "next"])
                    cmds.append("end")
                    
                    out = self.run_commands_on_shell(shell, cmds, wait_time=1.5)
                    ssh.close()
                    
                    self.log(f"[SUCCESS] Interface status set to {status_val} on {host} ({ip}). CLI Output:\n{out}\n")
                    self.root.after(0, lambda: messagebox.showinfo("Action Complete", f"Successfully set status {status_val} on switch {host} for ports: {', '.join(ports_to_config)}", parent=dialog))
                except Exception as e:
                    self.log(f"[ERROR] Failed to run interface action on {host}: {e}\n")
                    self.root.after(0, lambda: messagebox.showerror("Action Failed", f"Failed to modify ports on {host}:\n{e}", parent=dialog))
            
            threading.Thread(target=worker, daemon=True).start()
            
        # Node 1 Info & Actions
        f1 = tk.Frame(info_frame, bg="#2d2d3f")
        f1.pack(fill=tk.X, padx=15, pady=12)
        
        lbl_n1 = tk.Label(f1, text=f"{node1} ({ip1})\nInterface: {port1.split('_')[0]}\nMember Ports: {ports1 or 'N/A'}", font=(FONT_FAMILY, 9), fg=FG_MAIN, bg="#2d2d3f", justify="left")
        lbl_n1.pack(side=tk.LEFT, anchor="w")
        
        btn_shut1 = ttk.Button(f1, text="SHUT DOWN", style="Modern.TButton", command=lambda: run_shut_port(ip1, node1, port1, ports1, "shut"))
        btn_shut1.pack(side=tk.RIGHT, padx=5)
        
        btn_up1 = ttk.Button(f1, text="NO SHUTDOWN", style="Modern.TButton", command=lambda: run_shut_port(ip1, node1, port1, ports1, "no_shut"))
        btn_up1.pack(side=tk.RIGHT, padx=5)
        
        sep = tk.Frame(info_frame, height=1, bg="#45475a")
        sep.pack(fill=tk.X, padx=15, pady=8)
        
        # Node 2 Info & Actions
        f2 = tk.Frame(info_frame, bg="#2d2d3f")
        f2.pack(fill=tk.X, padx=15, pady=12)
        
        lbl_n2 = tk.Label(f2, text=f"{node2} ({ip2})\nInterface: {port2.split('_')[0]}\nMember Ports: {ports2 or 'N/A'}", font=(FONT_FAMILY, 9), fg=FG_MAIN, bg="#2d2d3f", justify="left")
        lbl_n2.pack(side=tk.LEFT, anchor="w")
        
        btn_shut2 = ttk.Button(f2, text="SHUT DOWN", style="Modern.TButton", command=lambda: run_shut_port(ip2, node2, port2, ports2, "shut"))
        btn_shut2.pack(side=tk.RIGHT, padx=5)
        
        btn_up2 = ttk.Button(f2, text="NO SHUTDOWN", style="Modern.TButton", command=lambda: run_shut_port(ip2, node2, port2, ports2, "no_shut"))
        btn_up2.pack(side=tk.RIGHT, padx=5)

    def show_node_ports_dialog(self, host):
        ip = self.map_nodes[host]["ip"]
        scan_name = self.cb_map_scan.get().strip()
        
        dialog = tk.Toplevel(self.root)
        dialog.title(f"Switch Port Manager - {host}")
        dialog.geometry("780x500")
        dialog.configure(bg=BG_CARD)
        dialog.transient(self.root)
        dialog.grab_set()
        
        lbl_title = tk.Label(dialog, text=f"Switch Port Manager: {host} ({ip})", font=(FONT_FAMILY, 12, "bold"), fg=ACCENT_BLUE, bg=BG_CARD)
        lbl_title.pack(pady=10)
        
        table_frame = tk.Frame(dialog, bg=BG_CARD)
        table_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
        
        columns = ("name", "type", "allowed_vlans", "active_ports", "stp_state")
        tree, _ = self.create_treeview_with_scrollbars(table_frame, columns)
        tree.heading("name", text="Interface / Trunk")
        tree.heading("type", text="Type")
        tree.heading("allowed_vlans", text="Allowed VLANs")
        tree.heading("active_ports", text="Physical Ports")
        tree.heading("stp_state", text="STP State")
        
        for col in columns:
            tree.column(col, anchor="center")
            
        def load_ports_from_db():
            for child in tree.get_children():
                tree.delete(child)
            try:
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()
                
                # Trunks
                cursor.execute("SELECT name, allowed_vlans, active_ports, blocked_ports, stp_state FROM trunks WHERE scan_name=? AND ip=?", (scan_name, ip))
                for r in cursor.fetchall():
                    tree.insert("", tk.END, values=(r[0], "Trunk (LAG)", r[1], r[2], r[4]))
                
                # Interfaces
                cursor.execute("SELECT name, ip_addr, netmask, vlanid FROM interfaces WHERE scan_name=? AND ip=?", (scan_name, ip))
                for r in cursor.fetchall():
                    tree.insert("", tk.END, values=(r[0], "System / VLAN", f"VLAN {r[3]}", r[1], "N/A"))
                conn.close()
            except Exception as e:
                self.log(f"[WARNING] Failed to load ports from DB: {e}\n")
                
        load_ports_from_db()
        
        btn_frame = tk.Frame(dialog, bg=BG_CARD)
        btn_frame.pack(fill=tk.X, padx=20, pady=15)
        
        def run_action_on_selected(action):
            selected = tree.selection()
            if not selected:
                messagebox.showwarning("No Selection", "Please select an interface from the table first.", parent=dialog)
                return
            item = tree.item(selected[0])
            name, itype, _, phys_ports, _ = item["values"]
            
            def worker():
                self.log(f"[INFO] Connecting to {host} ({ip}) to change interface {name} status to {action}...\n")
                try:
                    ssh, shell = self.get_ssh_shell(ip)
                    cmds = []
                    status_val = "down" if action == "shut" else "up"
                    
                    if "Trunk" in itype:
                        ports = [p.strip() for p in phys_ports.split(",") if p.strip()]
                        if not ports or phys_ports == "N/A" or not phys_ports:
                            raise Exception(f"Cannot modify Trunk '{name}' because its physical members are unknown.")
                        else:
                            cmds.append("config switch physical-port")
                            for p in ports:
                                cmds.extend([f'edit "{p}"', f"set status {status_val}", "next"])
                            cmds.append("end")
                    else:
                        if str(name).lower().startswith("port") or str(name).lower().startswith("sfp"):
                            cmds.append("config switch physical-port")
                            cmds.extend([f'edit "{name}"', f"set status {status_val}", "next", "end"])
                        else:
                            cmds.append("config system interface")
                            cmds.extend([f'edit "{name}"', f"set status {status_val}", "next", "end"])
                            
                    out = self.run_commands_on_shell(shell, cmds, wait_time=1.5)
                    ssh.close()
                    
                    if "command fail" in out.lower() or "error" in out.lower() or "invalid" in out.lower():
                        raise Exception(f"Switch rejected the command. Output:\n{out}")

                    self.log(f"[SUCCESS] Changed status to {status_val} on {host} ({ip}) for {name}.\n")
                    self.root.after(0, lambda: messagebox.showinfo("Action Complete", f"Successfully set status {status_val} on {host} for {name}.", parent=dialog))
                except Exception as e:
                    err_msg = str(e)
                    self.log(f"[ERROR] Failed to modify interface status on {host}: {err_msg}\n")
                    self.root.after(0, lambda em=err_msg: messagebox.showerror("Action Failed", f"Failed to modify interface:\n{em}", parent=dialog))
                    
            threading.Thread(target=worker, daemon=True).start()
            
        btn_shut = ttk.Button(btn_frame, text="SHUT DOWN Port", style="Modern.TButton", command=lambda: run_action_on_selected("shut"))
        btn_shut.pack(side=tk.LEFT, padx=5)
        
        btn_no_shut = ttk.Button(btn_frame, text="NO SHUTDOWN Port", style="Modern.TButton", command=lambda: run_action_on_selected("no_shut"))
        btn_no_shut.pack(side=tk.LEFT, padx=5)
        
        btn_refresh = ttk.Button(btn_frame, text="Refresh DB View", style="Action.TButton", command=load_ports_from_db)
        btn_refresh.pack(side=tk.RIGHT, padx=5)

    def load_mind_data(self):
        scan = self.cb_mind_scan.get()
        if not scan:
            messagebox.showwarning("Warning", "No database scan selected.")
            return
        self.mind_engine = NetworkMindEngine(db_path=self.db_path, scan_name=scan)
        self.mind_chat_text.config(state=tk.NORMAL)
        self.mind_chat_text.insert(tk.END, "[Mind] Network Mind Agent:\n", "agent")
        self.mind_chat_text.insert(tk.END, f"Successfully loaded configuration data from scan: '{scan}'\n")
        self.mind_chat_text.insert(tk.END, f"  * Devices loaded: {len(self.mind_engine.devices)}\n")
        self.mind_chat_text.insert(tk.END, f"  * L3 Interfaces loaded: {len(self.mind_engine.interfaces)}\n")
        self.mind_chat_text.insert(tk.END, f"  * Trunks/STP links loaded: {len(self.mind_engine.trunks)}\n")
        self.mind_chat_text.insert(tk.END, f"  * OSPF adjacencies loaded: {len(self.mind_engine.ospf_neighbors)}\n")
        self.mind_chat_text.insert(tk.END, f"  * Configuration backups loaded: {len(self.mind_engine.backups)}\n")
        self.mind_chat_text.insert(tk.END, f"Ready to check health or path traces!\n")
        self.mind_chat_text.insert(tk.END, "-"*50 + "\n\n")
        self.mind_chat_text.config(state=tk.DISABLED)
        self.mind_chat_text.yview(tk.END)
        self.run_mind_full_diagnostics()

    def run_mind_full_diagnostics(self):
        if not hasattr(self, 'mind_engine'):
            scan = self.cb_mind_scan.get()
            if not scan:
                return
            self.mind_engine = NetworkMindEngine(db_path=self.db_path, scan_name=scan)
            
        for child in self.mind_issues_table.get_children():
            self.mind_issues_table.delete(child)
            
        issues = self.mind_engine.run_full_audit()
        for i in issues:
            self.mind_issues_table.insert("", tk.END, values=(i["severity"], i["category"], i["description"]))

    def run_gemini_check(self):
        if not hasattr(self, 'mind_engine'):
            scan = self.cb_mind_scan.get()
            if scan:
                self.mind_engine = NetworkMindEngine(db_path=self.db_path, scan_name=scan)
            else:
                messagebox.showwarning("Warning", "Please select a target scan database and load data first.")
                return
                
        import os
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            try:
                if os.path.exists(get_base_path(".env")):
                    with open(get_base_path(".env"), "r") as env_f:
                        for line in env_f:
                            if line.strip().startswith("GEMINI_API_KEY="):
                                api_key = line.split("=", 1)[1].strip().strip('"').strip("'")
                                break
            except Exception:
                pass
                
        if not api_key:
            messagebox.showwarning("AI Key Missing", "Please configure your Gemini API Key first by clicking 'Configure AI Key'.")
            return

        def worker():
            self.log("[INFO] Invoking Gemini AI Agent Check...\n")
            self.root.after(0, lambda: self.append_chat_markdown("Run complete Gemini AI network check and audit.", sender="user"))
            
            try:
                import google.generativeai as genai
                genai.configure(api_key=api_key)
                model = genai.GenerativeModel('gemini-2.5-flash')
                
                context = (
                    "You are a professional Network Troubleshooting Agent called 'Network Mind Agent'.\n"
                    "Your goal is to help check the network configurations and troubleshoot any issues.\n\n"
                    "Here is the database context of the loaded scan of the switch network (20 switches):\n"
                    f"- Devices: {self.mind_engine.devices}\n"
                    f"- L3 Interfaces: {self.mind_engine.interfaces}\n"
                    f"- L2 Trunks/STP links: {self.mind_engine.trunks}\n"
                    f"- OSPF Adjacency States: {self.mind_engine.ospf_neighbors}\n"
                    f"- Routing Table Paths: {self.mind_engine.routes}\n\n"
                )
                
                anomalies = self.mind_engine.run_full_audit()
                context += "Here is the list of detected configuration anomalies:\n"
                for idx, anomaly in enumerate(anomalies):
                    context += f"{idx+1}. [{anomaly['severity']}] {anomaly['category']}: {anomaly['description']}\n"
                context += "\n"
                
                context += (
                    "Provide a complete health assessment of the network based on the loaded database and anomalies. "
                    "Analyze loops, OSPF neighbors, trunk allowed VLAN mismatches, and IP/subnet conflicts. "
                    "Recommend exact FortiSwitch CLI commands to resolve each discovered anomaly.\n"
                    "Always prefix headings or alerts using [CRITICAL], [WARNING], [OK], [INFO] tags in the text where relevant "
                    "so they can be colorized in the UI chat window.\n"
                    "Keep your answer structured and clear.\n"
                )
                
                response = model.generate_content(context)
                reply = response.text
                self.root.after(0, lambda: self.append_chat_markdown(reply, sender="agent"))
                self.log("[SUCCESS] Gemini AI Network Check complete.\n")
            except Exception as e:
                error_msg = f"[ERROR] Gemini AI Check failed: {e}\n\nPlease check your internet connection, verify that your Gemini API Key is valid and has sufficient quota, and try again."
                self.root.after(0, lambda: self.append_chat_markdown(error_msg, sender="agent"))
                self.log(f"[ERROR] Gemini AI Check failed: {e}\n")
                
        threading.Thread(target=worker, daemon=True).start()

    def show_live_device_check_dialog(self):
        selected_devs = self.get_selected_devices()
        
        dialog = tk.Toplevel(self.root)
        dialog.title("Live Switch Connection & Diagnostics")
        dialog.geometry("400x280")
        dialog.configure(bg=BG_CARD)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        
        dialog.update_idletasks()
        pw = self.root.winfo_width()
        ph = self.root.winfo_height()
        px = self.root.winfo_x()
        py = self.root.winfo_y()
        dialog.geometry(f"+{px + pw//2 - 200}+{py + ph//2 - 140}")
        
        lbl_title = tk.Label(dialog, text="Live Switch Connection & Diagnostics", font=(FONT_FAMILY, 12, "bold"), fg=ACCENT_BLUE, bg=BG_CARD)
        lbl_title.pack(pady=10)
        
        form_frame = tk.Frame(dialog, bg=BG_CARD)
        form_frame.pack(padx=20, pady=5, fill=tk.X)
        
        lbl_host_label = tk.Label(form_frame, text="Target Switches:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg=BG_CARD)
        lbl_host_label.grid(row=0, column=0, sticky="nw", pady=5)
        
        if selected_devs:
            targets_text = ", ".join([d[1] for d in selected_devs])
            if len(targets_text) > 30:
                targets_text = f"{len(selected_devs)} selected switches"
            lbl_targets = tk.Label(form_frame, text=targets_text, font=(FONT_FAMILY, 10, "bold"), fg=ACCENT_GREEN, bg=BG_CARD, wraplength=230, justify="left")
            lbl_targets.grid(row=0, column=1, sticky="w", padx=(10, 0), pady=5)
            targets_list = selected_devs
        else:
            device_names = [f"{d[1]} ({d[0]})" for d in self.devices]
            cb_host = ttk.Combobox(form_frame, values=device_names, font=(FONT_FAMILY, 10), state="readonly")
            cb_host.grid(row=0, column=1, sticky="ew", padx=(10, 0), pady=5)
            if device_names:
                cb_host.set(device_names[0])
            targets_list = None
            
        lbl_user = tk.Label(form_frame, text="Username:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD)
        lbl_user.grid(row=1, column=0, sticky="w", pady=5)
        entry_user = tk.Entry(form_frame, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10))
        entry_user.grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=5)
        entry_user.insert(0, "admin")
        
        lbl_pass = tk.Label(form_frame, text="Password:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD)
        lbl_pass.grid(row=2, column=0, sticky="w", pady=5)
        entry_pass = tk.Entry(form_frame, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10), show="*")
        entry_pass.grid(row=2, column=1, sticky="ew", padx=(10, 0), pady=5)
        pass  # no default password
        
        form_frame.columnconfigure(1, weight=1)
        
        def run_check():
            user = entry_user.get().strip()
            pwd = entry_pass.get().strip()
            
            nonlocal targets_list
            if not targets_list:
                target_raw = cb_host.get().strip()
                if not target_raw:
                    messagebox.showwarning("Incomplete Data", "Please select a target switch or select switches in the left panel.", parent=dialog)
                    return
                ip_match = re.search(r'\(([^)]+)\)', target_raw)
                target_ip = ip_match.group(1).strip() if ip_match else target_raw
                target_host = target_raw.split(" (")[0]
                targets_list = [(target_ip, target_host)]
                
            dialog.destroy()
            self.run_live_multi_device_check(targets_list, user, pwd)
            
        btn_run = ttk.Button(dialog, text="Start Connection Diagnostics", command=run_check, style="Modern.TButton")
        btn_run.pack(pady=15)

    def run_live_multi_device_check(self, devices, username, password):
        import subprocess
        import socket
        
        def check_single_device(ip, host):
            self.log(f"[INFO] Connection checking {host} ({ip})...\n")
            
            ping_ok = False
            try:
                import platform
                import re
                ping_cmd = ["ping", "-n", "2", "-w", "1000", ip] if platform.system().lower() == "windows" else ["ping", "-c", "2", "-W", "1", ip]
                res = subprocess.run(ping_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                ping_ok = (res.returncode == 0)
                if ping_ok and platform.system().lower() == "windows":
                    stdout_str = res.stdout.decode('utf-8', errors='ignore')
                    replies = 0
                    for line in stdout_str.splitlines():
                        if re.search(rf"reply from {re.escape(ip)}\b", line, re.IGNORECASE) and "unreachable" not in line.lower():
                            replies += 1
                    if replies == 0:
                        ping_ok = False
            except Exception:
                pass
                
            if not ping_ok:
                return {
                    "ip": ip,
                    "host": host,
                    "status": "FAIL",
                    "reason": "Ping Unreachable (device offline or routing path blocked)",
                    "details": None
                }
                
            try:
                ssh, sh = self.get_ssh_shell(ip, timeout_val=8)
                time.sleep(1)
                if sh.recv_ready():
                    sh.recv(65535)
                    
                sh.send("config system console\nset output standard\nend\n")
                time.sleep(0.5)
                if sh.recv_ready():
                    sh.recv(65535)
                    
                cmds = {
                    "status": "get system status",
                    "interfaces": "show system interface",
                    "stp": "diagnose stp summary list",
                    "ospf": "get router info ospf interface"
                }
                
                results = {}
                for key, cmd in cmds.items():
                    sh.send(cmd + "\n")
                    time.sleep(0.8)
                    out_cmd = ""
                    while sh.recv_ready():
                        out_cmd += sh.recv(65535).decode('utf-8', errors='ignore')
                    results[key] = out_cmd
                    
                ssh.close()
                return {
                    "ip": ip,
                    "host": host,
                    "status": "SUCCESS",
                    "reason": "Connection operational",
                    "details": results
                }
                
            except paramiko.AuthenticationException:
                return {
                    "ip": ip,
                    "host": host,
                    "status": "FAIL",
                    "reason": "SSH Authentication Failed (invalid username or password)",
                    "details": None
                }
            except (paramiko.SSHException, socket.timeout, socket.error) as e:
                return {
                    "ip": ip,
                    "host": host,
                    "status": "FAIL",
                    "reason": f"SSH Port 22 Connection Failed: {e}",
                    "details": None
                }
            except Exception as e:
                return {
                    "ip": ip,
                    "host": host,
                    "status": "FAIL",
                    "reason": f"Unexpected error: {e}",
                    "details": None
                }

        def worker():
            self.log(f"[INFO] Launching connection diagnostics check on {len(devices)} switches...\n")
            targets_desc = ", ".join([d[1] for d in devices])
            self.root.after(0, lambda: self.append_chat_markdown(f"Running connection diagnostics on: `{targets_desc}`...", sender="user"))
            
            results = []
            with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
                futures = {executor.submit(check_single_device, ip, host): (ip, host) for ip, host in devices}
                for future in concurrent.futures.as_completed(futures):
                    results.append(future.result())
                    
            operational = [r for r in results if r["status"] == "SUCCESS"]
            failures = [r for r in results if r["status"] == "FAIL"]
            
            import os
            api_key = os.environ.get("GEMINI_API_KEY")
            if not api_key:
                try:
                    if os.path.exists(get_base_path(".env")):
                        with open(get_base_path(".env"), "r") as env_f:
                            for line in env_f:
                                if line.strip().startswith("GEMINI_API_KEY="):
                                    api_key = line.split("=", 1)[1].strip().strip('"').strip("'")
                                    break
                except Exception:
                    pass
                    
            if api_key:
                self.log("[INFO] Invoking Gemini AI to analyze connection diagnostics results...\n")
                try:
                    import google.generativeai as genai
                    genai.configure(api_key=api_key)
                    model = genai.GenerativeModel('gemini-2.5-flash')
                    
                    prompt = (
                        "You are a professional Network Troubleshooting Agent called 'Network Mind Agent'.\n"
                        "Provide a comprehensive connection audit report detailing the connection states and failures "
                        "for the targeted switches.\n\n"
                        f"Targeted switches with operational connections ({len(operational)}):\n"
                    )
                    for r in operational:
                        prompt += f"- Switch `{r['host']}` ({r['ip']}): Connected. Details: status={r['details']['status'][:200]}...\n"
                        
                    prompt += f"\nTargeted switches with connection failures ({len(failures)}):\n"
                    for r in failures:
                        prompt += f"- Switch `{r['host']}` ({r['ip']}): Failed. Reason: {r['reason']}\n"
                        
                    prompt += (
                        "\nAnalyze these failures. Detail exactly why connection is failing for each switch "
                        "(e.g., if ping fails it is a layer 1/3 physical cabling or subnet routing issue; if ping succeeds but SSH fails "
                        "due to port 22 or auth, explain the firewall or credential mismatch). "
                        "Provide concrete CLI configuration recommendations for recovery.\n"
                        "Always prefix headings or alerts using [CRITICAL], [WARNING], [OK], [INFO] tags where relevant.\n"
                        "Keep your response highly structured, clear, and actionable."
                    )
                    
                    response = model.generate_content(prompt)
                    reply = response.text
                    self.root.after(0, lambda: self.append_chat_markdown(reply, sender="agent"))
                    self.log("[SUCCESS] Gemini connection diagnostics audit complete.\n")
                except Exception as e:
                    self.log(f"[WARNING] Gemini connection check query failed: {e}\n")
                    api_key = None
                    
            if not api_key:
                reply = "[OK] **Multi-Switch Connection Diagnostics Report**\n\n"
                if failures:
                    reply += f"### [CRITICAL] Connection Failures Detected ({len(failures)})\n"
                    for r in failures:
                        reply += f"- **Switch `{r['host']}` ({r['ip']})**: {r['reason']}\n"
                        if "ping" in r["reason"].lower():
                            reply += "  - *Troubleshooting Hint*: Verify physical interface cabling link state, check gateway routes, and ensure IP assignment matches subnet.\n"
                        elif "authentication" in r["reason"].lower():
                            reply += "  - *Troubleshooting Hint*: The device is online but username/password credentials were rejected.\n"
                        else:
                            reply += "  - *Troubleshooting Hint*: Firewall port 22 might be blocked, or SSH service is disabled on the switch system profile.\n"
                    reply += "\n"
                
                if operational:
                    reply += f"### [OK] Operational Switches ({len(operational)})\n"
                    for r in operational:
                        reply += f"- **Switch `{r['host']}` ({r['ip']})**: Operational & verified.\n"
                        
                self.root.after(0, lambda: self.append_chat_markdown(reply, sender="agent"))
                self.log("[SUCCESS] Offline connection diagnostics completed.\n")
                
            if operational:
                scan_name = self.cb_mind_scan.get().strip()
                if not scan_name:
                    scan_name = "Current List"
                unsynced = []
                try:
                    conn = sqlite3.connect(self.db_path)
                    cursor = conn.cursor()
                    for r in operational:
                        ip = r["ip"]
                        host = r["host"]
                        cursor.execute("SELECT 1 FROM devices WHERE scan_name = ? AND ip = ?", (scan_name, ip))
                        if not cursor.fetchone():
                            unsynced.append((ip, host))
                    conn.close()
                except Exception as db_err:
                    self.log(f"[WARNING] Database check failed: {db_err}\n")
                
                if unsynced:
                    self.root.after(0, lambda: self.prompt_and_sync_if_needed(unsynced, scan_name, username, password))
                
        threading.Thread(target=worker, daemon=True).start()

    def prompt_and_sync_if_needed(self, unsynced_list, scan_name, username, password):
        if not unsynced_list:
            return
            
        if not scan_name:
            scan_name = "Current List"
            
        devices_str = "\n".join([f"- {host} ({ip})" for ip, host in unsynced_list])
        msg = (
            f"The following successfully connected switch(es) are not synced to the selected active scan '{scan_name}':\n\n"
            f"{devices_str}\n\n"
            f"Do you want to sync/update them to the database now?"
        )
        
        ans = messagebox.askyesno("Update Database?", msg, parent=self.root)
        if ans:
            if scan_name == "Current List" or not scan_name:
                import tkinter.simpledialog as simpledialog
                new_scan_name = simpledialog.askstring(
                    "New Scan Name", 
                    "Enter a scan name for the database sync:", 
                    initialvalue=f"Scan_{time.strftime('%Y%m%d_%H%M%S')}",
                    parent=self.root
                )
                if not new_scan_name:
                    self.log("[WARNING] Sync aborted: Scan name was not provided.\n")
                    return
                scan_name = new_scan_name.strip()
                
            self.log(f"[INFO] Running database sync for unsynced switch(es):\n{devices_str}\n")
            self.perform_database_sync(unsynced_list, scan_name, username=username, password=password)

    def show_live_compare_dialog(self):
        selected_devs = None
        selected_devs = self.get_selected_devices()
        if selected_devs:
            pass
            
        dialog = tk.Toplevel(self.root)
        dialog.title("Compare Live vs DB Scan")
        dialog.geometry("400x280")
        dialog.configure(bg=BG_CARD)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        
        dialog.update_idletasks()
        pw = self.root.winfo_width()
        ph = self.root.winfo_height()
        px = self.root.winfo_x()
        py = self.root.winfo_y()
        dialog.geometry(f"+{px + pw//2 - 200}+{py + ph//2 - 140}")
        
        lbl_title = tk.Label(dialog, text="Compare Switch Live vs DB Scan", font=(FONT_FAMILY, 12, "bold"), fg=ACCENT_BLUE, bg=BG_CARD)
        lbl_title.pack(pady=10)
        
        form_frame = tk.Frame(dialog, bg=BG_CARD)
        form_frame.pack(padx=20, pady=5, fill=tk.X)
        
        lbl_host_label = tk.Label(form_frame, text="Target Switch:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg=BG_CARD)
        lbl_host_label.grid(row=0, column=0, sticky="nw", pady=5)
        
        if selected_devs:
            targets_text = selected_devs[0][1]
            lbl_targets = tk.Label(form_frame, text=targets_text, font=(FONT_FAMILY, 10, "bold"), fg=ACCENT_GREEN, bg=BG_CARD, wraplength=230, justify="left")
            lbl_targets.grid(row=0, column=1, sticky="w", padx=(10, 0), pady=5)
            target_device = selected_devs[0]
        else:
            device_names = [f"{d[1]} ({d[0]})" for d in self.devices]
            cb_host = ttk.Combobox(form_frame, values=device_names, font=(FONT_FAMILY, 10), state="readonly")
            cb_host.grid(row=0, column=1, sticky="ew", padx=(10, 0), pady=5)
            if device_names:
                cb_host.set(device_names[0])
            target_device = None
            
        lbl_user = tk.Label(form_frame, text="Username:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD)
        lbl_user.grid(row=1, column=0, sticky="w", pady=5)
        entry_user = tk.Entry(form_frame, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10))
        entry_user.grid(row=1, column=1, sticky="ew", padx=(10, 0), pady=5)
        entry_user.insert(0, "admin")
        
        lbl_pass = tk.Label(form_frame, text="Password:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD)
        lbl_pass.grid(row=2, column=0, sticky="w", pady=5)
        entry_pass = tk.Entry(form_frame, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10), show="*")
        entry_pass.grid(row=2, column=1, sticky="ew", padx=(10, 0), pady=5)
        pass  # no default password
        
        form_frame.columnconfigure(1, weight=1)
        
        def run_compare():
            user = entry_user.get().strip()
            pwd = entry_pass.get().strip()
            
            nonlocal target_device
            if not target_device:
                target_raw = cb_host.get().strip()
                if not target_raw:
                    messagebox.showwarning("Incomplete Data", "Please select a target switch or select one in the left panel.", parent=dialog)
                    return
                ip_match = re.search(r'\(([^)]+)\)', target_raw)
                target_ip = ip_match.group(1).strip() if ip_match else target_raw
                target_host = target_raw.split(" (")[0]
                target_device = (target_ip, target_host)
                
            dialog.destroy()
            self.run_live_vs_db_compare(target_device[0], target_device[1], user, pwd)
            
        btn_run = ttk.Button(dialog, text="Start Config Comparison", command=run_compare, style="Modern.TButton")
        btn_run.pack(pady=15)

    def run_live_vs_db_compare(self, ip, host, username, password):
        import subprocess
        import socket
        
        scan_name = self.cb_mind_scan.get().strip()
        if not scan_name:
            scan_name = "Current List"
            
        db_data = {}
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            # Interfaces
            cursor.execute("SELECT name, ip_addr, netmask, vlanid FROM interfaces WHERE scan_name=? AND ip=?", (scan_name, ip))
            db_data["interfaces"] = {r[0]: {"ip": r[1], "netmask": r[2], "vlanid": r[3]} for r in cursor.fetchall()}
            
            # VLANs
            cursor.execute("SELECT vlanid, description FROM vlans WHERE scan_name=? AND ip=?", (scan_name, ip))
            db_data["vlans"] = {r[0]: r[1] for r in cursor.fetchall()}
            
            # Trunks
            cursor.execute("SELECT name, allowed_vlans, active_ports, blocked_ports, stp_state FROM trunks WHERE scan_name=? AND ip=?", (scan_name, ip))
            db_data["trunks"] = {r[0]: {"allowed_vlans": r[1], "active_ports": r[2], "blocked_ports": r[3], "stp_state": r[4]} for r in cursor.fetchall()}
            
            # OSPF Interfaces
            cursor.execute("SELECT name, ip_addr, cost, state, type, neighbors FROM ospf_interfaces WHERE scan_name=? AND ip=?", (scan_name, ip))
            db_data["ospf_interfaces"] = {r[0]: {"ip_addr": r[1], "cost": r[2], "state": r[3], "type": r[4], "neighbors": r[5]} for r in cursor.fetchall()}
            
            # OSPF Neighbors
            cursor.execute("SELECT neigh_id, priority, state, up_time, dead_time, address, local_interface FROM ospf_neighbors WHERE scan_name=? AND ip=?", (scan_name, ip))
            db_data["ospf_neighbors"] = {(r[0], r[6]): {"priority": r[1], "state": r[2], "up_time": r[3], "dead_time": r[4], "address": r[5]} for r in cursor.fetchall()}
            
            # ARP
            cursor.execute("SELECT arp_ip, mac, interface FROM arp WHERE scan_name=? AND ip=?", (scan_name, ip))
            db_data["arp"] = {r[0]: {"mac": r[1], "interface": r[2]} for r in cursor.fetchall()}
            
            # Routes
            cursor.execute("SELECT code, destination, gateway, interface FROM routes WHERE scan_name=? AND ip=?", (scan_name, ip))
            db_data["routes"] = {(r[1], r[2]): {"code": r[0], "interface": r[3]} for r in cursor.fetchall()}
            
            conn.close()
        except Exception as e:
            self.log(f"[ERROR] Failed to query database: {e}\n")
            db_data = {}
            
        def worker():
            self.log(f"[INFO] Fetching live configuration data from switch {host} ({ip}) for comparison...\n")
            
            try:
                ssh, shell = self.get_ssh_shell(ip, timeout_val=10)
                time.sleep(1)
                if shell.recv_ready():
                    shell.recv(65535)
                    
                shell.send("config system console\nset output standard\nend\n")
                time.sleep(0.5)
                if shell.recv_ready():
                    shell.recv(65535)
            except Exception as conn_err:
                self.log(f"[ERROR] Failed to connect to {host} ({ip}): {conn_err}\n")
                self.root.after(0, lambda: messagebox.showerror("Connection Failed", f"Could not connect to {host} ({ip}): {conn_err}"))
                return
                
            live_data = {
                "interfaces": {},
                "vlans": {},
                "trunks": {},
                "ospf_interfaces": {},
                "ospf_neighbors": {},
                "arp": {},
                "routes": {}
            }
            
            try:
                # 1. System interface
                self.log(f"  [{host}] Retrieving interfaces...\n")
                shell.send("show system interface\n")
                time.sleep(1.5)
                out = ""
                while shell.recv_ready():
                    out += shell.recv(65535).decode('utf-8', errors='ignore')
                live_data["interfaces"] = self.parse_interfaces(out)
                
                # 2. Switch VLAN
                self.log(f"  [{host}] Retrieving VLANs...\n")
                shell.send("show switch vlan\n")
                time.sleep(1.5)
                out = ""
                while shell.recv_ready():
                    out += shell.recv(65535).decode('utf-8', errors='ignore')
                vlan_blocks = re.findall(r'edit\s+(\d+)(.*?)(?=next|edit|$)', out, re.DOTALL)
                for v_id_str, v_body in vlan_blocks:
                    v_id = int(v_id_str)
                    desc_match = re.search(r'set\s+description\s+("([^"]+)"|([^\s\n\r]+))', v_body)
                    desc = desc_match.group(2) if desc_match and desc_match.group(2) else (desc_match.group(3) if desc_match else f"VLAN {v_id}")
                    live_data["vlans"][v_id] = desc
                    
                # 3. Switch Interface Trunks
                self.log(f"  [{host}] Retrieving trunks and STP...\n")
                shell.send("show switch interface\n")
                time.sleep(1.2)
                out_sw_intf = ""
                while shell.recv_ready():
                    out_sw_intf += shell.recv(65535).decode('utf-8', errors='ignore')
                    
                shell.send("diagnose switch trunk list\n")
                time.sleep(1.2)
                out_trunks = ""
                while shell.recv_ready():
                    out_trunks += shell.recv(65535).decode('utf-8', errors='ignore')
                    
                shell.send("diagnose stp summary list\n")
                time.sleep(1.2)
                out_stp = ""
                while shell.recv_ready():
                    out_stp += shell.recv(65535).decode('utf-8', errors='ignore')
                    
                trunks_allowed = self.parse_trunks(out_sw_intf)
                for trunk_name, allowed_list in trunks_allowed.items():
                    lacp = self.parse_lacp_trunk(out_trunks, trunk_name)
                    active_ports = ",".join(lacp['active_ports']) if lacp else "N/A"
                    blocked_ports = ",".join([f"{p}({status})" for p, status in lacp['non_active_ports'].items()]) if lacp else "N/A"
                    role, stp_state = self.check_stp_blocked(out_stp, trunk_name)
                    stp_val = f"{role or 'N/A'}/{stp_state or 'N/A'}"
                    allowed_vlans_str = ",".join(map(str, allowed_list))
                    live_data["trunks"][trunk_name] = {
                        "allowed_vlans": allowed_vlans_str,
                        "active_ports": active_ports,
                        "blocked_ports": blocked_ports,
                        "stp_state": stp_val
                    }
                    
                # 4. ARP
                self.log(f"  [{host}] Retrieving ARP...\n")
                shell.send("get system arp\n")
                time.sleep(1.2)
                out = ""
                while shell.recv_ready():
                    out += shell.recv(65535).decode('utf-8', errors='ignore')
                for line in out.strip().split('\n'):
                    line = line.strip()
                    if not line or line.startswith("Address") or "arp" in line.lower():
                        continue
                    parts = re.split(r'\s+', line)
                    if len(parts) >= 4:
                        arp_ip = parts[0]
                        mac = parts[2]
                        interface = parts[3]
                        if re.match(r'^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$', arp_ip):
                            live_data["arp"][arp_ip] = {"mac": mac, "interface": interface}
                            
                # 5. Routing table
                self.log(f"  [{host}] Retrieving routes...\n")
                shell.send("get router info routing-table all\n")
                time.sleep(1.2)
                out = ""
                while shell.recv_ready():
                    out += shell.recv(65535).decode('utf-8', errors='ignore')
                for line in out.strip().split('\n'):
                    line = line.strip()
                    if not line or line.startswith("Codes:") or line.startswith("Gateway") or ("via" not in line and "connected" not in line):
                        continue
                    code_match = re.match(r'^([A-Z\*\s]+)\s+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}/\d+)', line)
                    if code_match:
                        code = code_match.group(1).strip()
                        dest = code_match.group(2).strip()
                        if "directly connected" in line:
                            gw = "0.0.0.0"
                            intf_part = line.split("connected,")[-1].strip()
                            intf = intf_part.split(',')[0].strip()
                        else:
                            via_part = line.split("via")[-1].strip()
                            via_subparts = [p.strip() for p in via_part.split(',')]
                            gw = via_subparts[0] if len(via_subparts) > 0 else "0.0.0.0"
                            intf = via_subparts[1] if len(via_subparts) > 1 else "N/A"
                        live_data["routes"][(dest, gw)] = {"code": code, "interface": intf}
                        
                # 6. OSPF Interfaces
                self.log(f"  [{host}] Retrieving OSPF interfaces...\n")
                shell.send("get router info ospf interface\n")
                time.sleep(1.2)
                out = ""
                while shell.recv_ready():
                    out += shell.recv(65535).decode('utf-8', errors='ignore')
                blocks = re.split(r'(\S+) is up', out)
                if len(blocks) >= 2:
                    for i in range(1, len(blocks), 2):
                        name = blocks[i]
                        body = blocks[i+1]
                        ip_match = re.search(r'Internet Address ([\d\.\/]+)', body)
                        cost_match = re.search(r'Cost:\s*(\d+)', body)
                        state_match = re.search(r'State\s+([\w\-]+)', body)
                        type_match = re.search(r'Network Type\s+([\w\-]+)', body)
                        neigh_match = re.search(r'Neighbor Count is\s*(\d+)', body)
                        adj_match = re.search(r'Adjacent neighbor count is\s*(\d+)', body)
                        
                        ip_addr = ip_match.group(1) if ip_match else "N/A"
                        cost = int(cost_match.group(1)) if cost_match else 0
                        state = state_match.group(1) if state_match else "N/A"
                        net_type = type_match.group(1) if type_match else "N/A"
                        neigh_count = neigh_match.group(1) if neigh_match else "0"
                        adj_count = adj_match.group(1) if adj_match else "0"
                        neighbors_str = f"{neigh_count} (Adj: {adj_count})"
                        
                        live_data["ospf_interfaces"][name] = {
                            "ip_addr": ip_addr,
                            "cost": cost,
                            "state": state,
                            "type": net_type,
                            "neighbors": neighbors_str
                        }
                        
                # 7. OSPF Neighbors
                self.log(f"  [{host}] Retrieving OSPF neighbors...\n")
                shell.send("get router info ospf neighbor\n")
                time.sleep(1.2)
                out = ""
                while shell.recv_ready():
                    out += shell.recv(65535).decode('utf-8', errors='ignore')
                lines = out.strip().split('\n')
                for line in lines:
                    line = line.strip()
                    if not line or line.startswith("Neighbor ID") or line.startswith("get router") or "neighbor" in line.lower():
                        continue
                    parts = re.split(r'\s+', line)
                    if len(parts) >= 7:
                        neigh_id = parts[0]
                        priority = int(parts[1]) if parts[1].isdigit() else 0
                        state = parts[2]
                        up_time = parts[3]
                        dead_time = parts[4]
                        address = parts[5]
                        interface = parts[6]
                        live_data["ospf_neighbors"][(neigh_id, interface)] = {
                            "priority": priority,
                            "state": state,
                            "up_time": up_time,
                            "dead_time": dead_time,
                            "address": address
                        }
                        
                ssh.close()
                self.log(f"[SUCCESS] Config retrieval complete for switch {host}.\n")
                
            except Exception as query_err:
                self.log(f"[ERROR] Failed to query live configurations: {query_err}\n")
                self.root.after(0, lambda: messagebox.showerror("Query Failure", f"Failed to retrieve data: {query_err}"))
                try:
                    ssh.close()
                except Exception:
                    pass
                return
                
            self.root.after(0, lambda: self.show_comparison_results_window(host, ip, scan_name, db_data, live_data))
            
        threading.Thread(target=worker, daemon=True).start()

    def show_comparison_results_window(self, host, ip, scan_name, db_data, live_data):
        results_win = tk.Toplevel(self.root)
        results_win.title(f"Config Drift Analysis: {host} ({ip})")
        results_win.geometry("850x650")
        results_win.configure(bg=BG_CARD)
        results_win.transient(self.root)
        results_win.grab_set()
        
        results_win.update_idletasks()
        pw = self.root.winfo_width()
        ph = self.root.winfo_height()
        px = self.root.winfo_x()
        py = self.root.winfo_y()
        results_win.geometry(f"+{px + pw//2 - 425}+{py + ph//2 - 325}")
        
        header_frame = tk.Frame(results_win, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        header_frame.pack(fill=tk.X, padx=15, pady=10, ipady=5)
        
        lbl_info = tk.Label(
            header_frame, 
            text=f"Live Configuration Drift Analysis\nSwitch: {host} ({ip})  |  DB Scan: '{scan_name}'",
            font=(FONT_FAMILY, 11, "bold"), fg=FG_MAIN, bg="#2d2d3f", justify="left"
        )
        lbl_info.pack(side=tk.LEFT, padx=15, pady=10)
        
        text_frame = tk.Frame(results_win, bg=BG_CARD)
        text_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=(0, 15))
        
        text_area = tk.Text(text_frame, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=("Consolas", 10))
        vsb = ttk.Scrollbar(text_frame, orient=tk.VERTICAL, command=text_area.yview)
        hsb = ttk.Scrollbar(text_frame, orient=tk.HORIZONTAL, command=text_area.xview)
        text_area.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set, wrap="none")
        
        text_area.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        
        text_frame.columnconfigure(0, weight=1)
        text_frame.rowconfigure(0, weight=1)
        
        # Style Tags matching Catppuccin palette
        text_area.tag_config("header", foreground="#89B4FA", font=("Consolas", 10, "bold"))
        text_area.tag_config("added", foreground="#A6E3A1")
        text_area.tag_config("removed", foreground="#F38BA8")
        text_area.tag_config("modified", foreground="#FAB387")
        text_area.tag_config("normal", foreground=FG_MAIN)
        
        diffs = []
        
        def add_normal(txt):
            diffs.append(("normal", txt))
        def add_header(txt):
            diffs.append(("header", txt))
        def add_added(txt):
            diffs.append(("added", txt))
        def add_removed(txt):
            diffs.append(("removed", txt))
        def add_modified(txt):
            diffs.append(("modified", txt))

        # --- COMPARE INTERFACES ---
        add_header("=== INTERFACE CONFIGURATION ===\n")
        db_intfs = db_data.get("interfaces", {})
        live_intfs = live_data.get("interfaces", {})
        
        for name in sorted(live_intfs.keys()):
            if name not in db_intfs:
                li = live_intfs[name]
                add_added(f"[+] Added Interface '{name}': IP={li['ip']}, Netmask={li['netmask']}, VLAN={li['vlanid']}\n")
                
        for name in sorted(db_intfs.keys()):
            if name not in live_intfs:
                di = db_intfs[name]
                add_removed(f"[-] Removed Interface '{name}': IP={di['ip']}, Netmask={di['netmask']}, VLAN={di['vlanid']}\n")
                
        for name in sorted(live_intfs.keys()):
            if name in db_intfs:
                li = live_intfs[name]
                di = db_intfs[name]
                if li['ip'] != di['ip'] or li['netmask'] != di['netmask'] or li['vlanid'] != di['vlanid']:
                    add_modified(f"[*] Modified Interface '{name}':\n")
                    if li['ip'] != di['ip']:
                        add_modified(f"    • IP address: DB={di['ip']} -> Live={li['ip']}\n")
                    if li['netmask'] != di['netmask']:
                        add_modified(f"    • Netmask: DB={di['netmask']} -> Live={li['netmask']}\n")
                    if li['vlanid'] != di['vlanid']:
                        add_modified(f"    • VLAN ID: DB={di['vlanid']} -> Live={li['vlanid']}\n")

        # --- COMPARE VLANS ---
        add_header("\n=== VLAN CONFIGURATION ===\n")
        db_vlans = db_data.get("vlans", {})
        live_vlans = live_data.get("vlans", {})
        
        for vlanid in sorted(live_vlans.keys()):
            if vlanid not in db_vlans:
                add_added(f"[+] Added VLAN {vlanid}: Description='{live_vlans[vlanid]}'\n")
                
        for vlanid in sorted(db_vlans.keys()):
            if vlanid not in live_vlans:
                add_removed(f"[-] Removed VLAN {vlanid}: Description='{db_vlans[vlanid]}'\n")
                
        for vlanid in sorted(live_vlans.keys()):
            if vlanid in db_vlans:
                if live_vlans[vlanid] != db_vlans[vlanid]:
                    add_modified(f"[*] Modified VLAN {vlanid} Description: DB='{db_vlans[vlanid]}' -> Live='{live_vlans[vlanid]}'\n")

        # --- COMPARE TRUNKS ---
        add_header("\n=== LACP TRUNKS & STP ===\n")
        db_trunks = db_data.get("trunks", {})
        live_trunks = live_data.get("trunks", {})
        
        for name in sorted(live_trunks.keys()):
            if name not in db_trunks:
                lt = live_trunks[name]
                add_added(f"[+] Added Trunk '{name}': Allowed VLANs=[{lt['allowed_vlans']}], Active Ports=[{lt['active_ports']}], Blocked Ports=[{lt['blocked_ports']}], STP={lt['stp_state']}\n")
                
        for name in sorted(db_trunks.keys()):
            if name not in live_trunks:
                dt = db_trunks[name]
                add_removed(f"[-] Removed Trunk '{name}': Allowed VLANs=[{dt['allowed_vlans']}], Active Ports=[{dt['active_ports']}], Blocked Ports=[{dt['blocked_ports']}], STP={dt['stp_state']}\n")
                
        for name in sorted(live_trunks.keys()):
            if name in db_trunks:
                lt = live_trunks[name]
                dt = db_trunks[name]
                if lt['allowed_vlans'] != dt['allowed_vlans'] or lt['active_ports'] != dt['active_ports'] or lt['blocked_ports'] != dt['blocked_ports'] or lt['stp_state'] != dt['stp_state']:
                    add_modified(f"[*] Modified Trunk '{name}':\n")
                    if lt['allowed_vlans'] != dt['allowed_vlans']:
                        add_modified(f"    • Allowed VLANs: DB=[{dt['allowed_vlans']}] -> Live=[{lt['allowed_vlans']}]\n")
                    if lt['active_ports'] != dt['active_ports']:
                        add_modified(f"    • Active Ports: DB=[{dt['active_ports']}] -> Live=[{lt['active_ports']}]\n")
                    if lt['blocked_ports'] != dt['blocked_ports']:
                        add_modified(f"    • Blocked Ports: DB=[{dt['blocked_ports']}] -> Live=[{lt['blocked_ports']}]\n")
                    if lt['stp_state'] != dt['stp_state']:
                        add_modified(f"    • STP state: DB={dt['stp_state']} -> Live={lt['stp_state']}\n")

        # --- COMPARE OSPF INTERFACES ---
        add_header("\n=== OSPF INTERFACES ===\n")
        db_ospf_ints = db_data.get("ospf_interfaces", {})
        live_ospf_ints = live_data.get("ospf_interfaces", {})
        
        for name in sorted(live_ospf_ints.keys()):
            if name not in db_ospf_ints:
                lo = live_ospf_ints[name]
                add_added(f"[+] Added OSPF Interface '{name}': IP={lo['ip_addr']}, Cost={lo['cost']}, State={lo['state']}, Type={lo['type']}\n")
                
        for name in sorted(db_ospf_ints.keys()):
            if name not in live_ospf_ints:
                do = db_ospf_ints[name]
                add_removed(f"[-] Removed OSPF Interface '{name}': IP={do['ip_addr']}, Cost={do['cost']}, State={do['state']}, Type={do['type']}\n")
                
        for name in sorted(live_ospf_ints.keys()):
            if name in db_ospf_ints:
                lo = live_ospf_ints[name]
                do = db_ospf_ints[name]
                if lo['ip_addr'] != do['ip_addr'] or lo['cost'] != do['cost'] or lo['state'] != do['state'] or lo['type'] != do['type']:
                    add_modified(f"[*] Modified OSPF Interface '{name}':\n")
                    if lo['ip_addr'] != do['ip_addr']:
                        add_modified(f"    • IP address: DB={do['ip_addr']} -> Live={lo['ip_addr']}\n")
                    if lo['cost'] != do['cost']:
                        add_modified(f"    • Cost: DB={do['cost']} -> Live={lo['cost']}\n")
                    if lo['state'] != do['state']:
                        add_modified(f"    • State: DB={do['state']} -> Live={lo['state']}\n")
                    if lo['type'] != do['type']:
                        add_modified(f"    • Network Type: DB={do['type']} -> Live={lo['type']}\n")

        # --- COMPARE OSPF NEIGHBORS ---
        add_header("\n=== OSPF NEIGHBORS ===\n")
        db_ospf_neighs = db_data.get("ospf_neighbors", {})
        live_ospf_neighs = live_data.get("ospf_neighbors", {})
        
        for key in sorted(live_ospf_neighs.keys()):
            if key not in db_ospf_neighs:
                ln = live_ospf_neighs[key]
                add_added(f"[+] Added OSPF Neighbor '{key[0]}' on local interface '{key[1]}': Address={ln['address']}, State={ln['state']}, Priority={ln['priority']}\n")
                
        for key in sorted(db_ospf_neighs.keys()):
            if key not in live_ospf_neighs:
                dn = db_ospf_neighs[key]
                add_removed(f"[-] Removed OSPF Neighbor '{key[0]}' on local interface '{key[1]}': Address={dn['address']}, State={dn['state']}, Priority={dn['priority']}\n")
                
        for key in sorted(live_ospf_neighs.keys()):
            if key in db_ospf_neighs:
                ln = live_ospf_neighs[key]
                dn = db_ospf_neighs[key]
                if ln['state'] != dn['state'] or ln['priority'] != dn['priority'] or ln['address'] != dn['address']:
                    add_modified(f"[*] Modified OSPF Neighbor '{key[0]}' on interface '{key[1]}':\n")
                    if ln['state'] != dn['state']:
                        add_modified(f"    • Adjacency State: DB={dn['state']} -> Live={ln['state']}\n")
                    if ln['priority'] != dn['priority']:
                        add_modified(f"    • Priority: DB={dn['priority']} -> Live={ln['priority']}\n")
                    if ln['address'] != dn['address']:
                        add_modified(f"    • Address: DB={dn['address']} -> Live={ln['address']}\n")

        # --- COMPARE ARP TABLE ---
        add_header("\n=== ARP TABLE ===\n")
        db_arp = db_data.get("arp", {})
        live_arp = live_data.get("arp", {})
        
        for arp_ip in sorted(live_arp.keys()):
            if arp_ip not in db_arp:
                la = live_arp[arp_ip]
                add_added(f"[+] Added ARP IP {arp_ip}: MAC={la['mac']}, Interface={la['interface']}\n")
                
        for arp_ip in sorted(db_arp.keys()):
            if arp_ip not in live_arp:
                da = db_arp[arp_ip]
                add_removed(f"[-] Removed ARP IP {arp_ip}: MAC={da['mac']}, Interface={da['interface']}\n")
                
        for arp_ip in sorted(live_arp.keys()):
            if arp_ip in db_arp:
                la = live_arp[arp_ip]
                da = db_arp[arp_ip]
                if la['mac'] != da['mac'] or la['interface'] != da['interface']:
                    add_modified(f"[*] Modified ARP IP {arp_ip}:\n")
                    if la['mac'] != da['mac']:
                        add_modified(f"    • MAC Address: DB={da['mac']} -> Live={la['mac']}\n")
                    if la['interface'] != da['interface']:
                        add_modified(f"    • Interface: DB={da['interface']} -> Live={la['interface']}\n")

        # --- COMPARE ROUTING TABLE ---
        add_header("\n=== ROUTING TABLE ===\n")
        db_routes = db_data.get("routes", {})
        live_routes = live_data.get("routes", {})
        
        for key in sorted(live_routes.keys()):
            if key not in db_routes:
                lr = live_routes[key]
                add_added(f"[+] Added Route: Dest={key[0]}, Gateway={key[1]}, Code={lr['code']}, Interface={lr['interface']}\n")
                
        for key in sorted(db_routes.keys()):
            if key not in live_routes:
                dr = db_routes[key]
                add_removed(f"[-] Removed Route: Dest={key[0]}, Gateway={key[1]}, Code={dr['code']}, Interface={dr['interface']}\n")
                
        for key in sorted(live_routes.keys()):
            if key in db_routes:
                lr = live_routes[key]
                dr = db_routes[key]
                if lr['code'] != dr['code'] or lr['interface'] != dr['interface']:
                    add_modified(f"[*] Modified Route to {key[0]} via {key[1]}:\n")
                    if lr['code'] != dr['code']:
                        add_modified(f"    • Code: DB={dr['code']} -> Live={lr['code']}\n")
                    if lr['interface'] != dr['interface']:
                        add_modified(f"    • Interface: DB={dr['interface']} -> Live={lr['interface']}\n")
                        
        has_diffs = any(t in ("added", "removed", "modified") for t, _ in diffs)
        if not has_diffs:
            add_normal("\n[OK] Configuration is fully synchronized. No differences detected between DB and Live Switch configuration.")
            
        text_area.config(state=tk.NORMAL)
        for tag, txt in diffs:
            text_area.insert(tk.END, txt, tag)
        text_area.config(state=tk.DISABLED)

    def export_mind_anomalies_csv(self):
        children = self.mind_issues_table.get_children()
        if not children:
            messagebox.showinfo("No Data", "There is no anomalies report data to export. Please run a diagnostics check first.")
            return
            
        from tkinter import filedialog
        file_path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            title="Export Detected Network Anomalies"
        )
        if not file_path:
            return
            
        try:
            import csv
            with open(file_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(["Severity", "Category", "Audit Finding Detail"])
                for child in children:
                    row_data = self.mind_issues_table.item(child)["values"]
                    writer.writerow(row_data)
            messagebox.showinfo("Export Successful", f"Network anomalies report successfully exported to:\n{file_path}")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to export anomalies report:\n{e}")

    def send_mind_query(self):
        query = self.entry_mind_query.get().strip()
        if not query:
            return
        self.entry_mind_query.delete(0, tk.END)
        
        if not hasattr(self, 'mind_engine'):
            scan = self.cb_mind_scan.get()
            if scan:
                self.mind_engine = NetworkMindEngine(db_path=self.db_path, scan_name=scan)
            else:
                self.append_chat_markdown("[FAIL] Please perform a configuration database scan and select it first.", sender="agent")
                return
                
        self.append_chat_markdown(query, sender="user")
        
        # Disable entry to prevent query spamming while API is fetching
        self.entry_mind_query.config(state=tk.DISABLED)
        
        def worker():
            reply = self.mind_engine.process_natural_query(query)
            
            try:
                import sqlite3
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()
                cursor.execute('''CREATE TABLE IF NOT EXISTS mind_queries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    query TEXT,
                    reply TEXT
                )''')
                cursor.execute("INSERT INTO mind_queries (query, reply) VALUES (?, ?)", (query, reply))
                conn.commit()
                conn.close()
            except Exception as e:
                print(f"Failed to store query: {e}")
            
            def finalize():
                self.append_chat_markdown(reply, sender="agent")
                self.entry_mind_query.config(state=tk.NORMAL)
                self.entry_mind_query.focus()
                
            self.root.after(0, finalize)
            
        threading.Thread(target=worker, daemon=True).start()

    def append_chat_markdown(self, text, sender="agent"):
        self.mind_chat_text.config(state=tk.NORMAL)
        if sender == "user":
            self.mind_chat_text.insert(tk.END, "[You]: ", "user")
            self.mind_chat_text.insert(tk.END, f"{text}\n\n")
        else:
            self.mind_chat_text.insert(tk.END, "[Mind] Network Mind Agent:\n", "agent")
            
            lines = text.split("\n")
            for line in lines:
                if line.startswith("[OK]") or line.startswith("🟢"):
                    self.mind_chat_text.insert(tk.END, line + "\n", "success")
                elif line.startswith("[ERROR]") or line.startswith("❌"):
                    self.mind_chat_text.insert(tk.END, line + "\n", "critical")
                elif line.startswith("[CRITICAL]") or line.startswith("🔴"):
                    self.mind_chat_text.insert(tk.END, line + "\n", "critical")
                elif line.startswith("[WARNING]") or line.startswith("🟡"):
                    self.mind_chat_text.insert(tk.END, line + "\n", "warning")
                elif line.startswith("[INFO]") or line.startswith("🔵"):
                    self.mind_chat_text.insert(tk.END, line + "\n", "info")
                elif line.startswith("### "):
                    self.mind_chat_text.insert(tk.END, f"\n{line[4:]}\n", "agent")
                elif line.startswith("## "):
                    self.mind_chat_text.insert(tk.END, f"\n{line[3:]}\n", "agent")
                elif line.startswith("# "):
                    self.mind_chat_text.insert(tk.END, f"\n{line[2:]}\n", "agent")
                elif line.strip().startswith("- **"):
                    parts = line.split("**")
                    if len(parts) >= 3:
                        self.mind_chat_text.insert(tk.END, "  • ", "info")
                        self.mind_chat_text.insert(tk.END, parts[1] + ": ", "warning" if "VLAN" in parts[1] or "OSPF" in parts[1] else "agent")
                        self.mind_chat_text.insert(tk.END, "".join(parts[2:]) + "\n")
                    else:
                        self.mind_chat_text.insert(tk.END, line + "\n")
                elif "**" in line:
                    parts = line.split("**")
                    for idx, part in enumerate(parts):
                        if idx % 2 == 1:
                            self.mind_chat_text.insert(tk.END, part, "agent")
                        else:
                            self.mind_chat_text.insert(tk.END, part)
                    self.mind_chat_text.insert(tk.END, "\n")
                else:
                    self.mind_chat_text.insert(tk.END, line + "\n")
                    
            self.mind_chat_text.insert(tk.END, "\n" + "-"*50 + "\n\n")
            
        self.mind_chat_text.config(state=tk.DISABLED)
        self.mind_chat_text.yview(tk.END)

    def update_ai_connection_status(self):
        import os
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            try:
                if os.path.exists(get_base_path(".env")):
                    with open(get_base_path(".env"), "r") as env_f:
                        for line in env_f:
                            if line.strip().startswith("GEMINI_API_KEY="):
                                api_key = line.split("=", 1)[1].strip().strip('"').strip("'")
                                break
            except Exception:
                pass
        
        if api_key:
            self.lbl_ai_status.config(text="AI: Checking...", fg=FG_MUTED)
            def verify_key():
                try:
                    import google.generativeai as genai
                except ImportError:
                    try:
                        self.root.after(0, lambda: self.lbl_ai_status.config(text="AI: Missing Lib", fg=ACCENT_RED))
                    except Exception:
                        try:
                            self.lbl_ai_status.config(text="AI: Missing Lib", fg=ACCENT_RED)
                        except Exception:
                            pass
                    return
                try:
                    genai.configure(api_key=api_key)
                    for m in genai.list_models():
                        break
                    try:
                        self.root.after(0, lambda: self.lbl_ai_status.config(text="AI: Connected", fg=ACCENT_GREEN))
                    except Exception:
                        try:
                            self.lbl_ai_status.config(text="AI: Connected", fg=ACCENT_GREEN)
                        except Exception:
                            pass
                except Exception:
                    try:
                        self.root.after(0, lambda: self.lbl_ai_status.config(text="AI: Key Error", fg=ACCENT_RED))
                    except Exception:
                        try:
                            self.lbl_ai_status.config(text="AI: Key Error", fg=ACCENT_RED)
                        except Exception:
                            pass
            
            threading.Thread(target=verify_key, daemon=True).start()
        else:
            self.lbl_ai_status.config(text="AI: Disconnected", fg=ACCENT_RED)

    def show_ai_config_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Configure Gemini AI Key")
        dialog.geometry("450x180")
        dialog.configure(bg=BG_CARD)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        
        dialog.update_idletasks()
        pw = self.root.winfo_width()
        ph = self.root.winfo_height()
        px = self.root.winfo_x()
        py = self.root.winfo_y()
        dialog.geometry(f"+{px + pw//2 - 225}+{py + ph//2 - 90}")
        
        lbl_title = tk.Label(dialog, text="Gemini API Configuration", font=(FONT_FAMILY, 12, "bold"), fg=ACCENT_BLUE, bg=BG_CARD)
        lbl_title.pack(pady=10)
        
        form_frame = tk.Frame(dialog, bg=BG_CARD)
        form_frame.pack(padx=20, pady=5, fill=tk.X)
        
        lbl_key = tk.Label(form_frame, text="Gemini API Key:", font=(FONT_FAMILY, 10), fg=FG_MAIN, bg=BG_CARD)
        lbl_key.grid(row=0, column=0, sticky="w", pady=5)
        
        entry_key = tk.Entry(form_frame, bg=BG_TEXT, fg=FG_MAIN, bd=1, relief="flat", font=(FONT_FAMILY, 10), show="*")
        entry_key.grid(row=0, column=1, sticky="ew", padx=(10, 0), pady=5)
        form_frame.columnconfigure(1, weight=1)
        
        import os
        current_key = os.environ.get("GEMINI_API_KEY") or ""
        if not current_key and os.path.exists(get_base_path(".env")):
            try:
                with open(get_base_path(".env"), "r") as env_f:
                    for line in env_f:
                        if line.strip().startswith("GEMINI_API_KEY="):
                            current_key = line.split("=", 1)[1].strip().strip('"').strip("'")
                            break
            except Exception:
                pass
        if current_key:
            entry_key.insert(0, current_key)
            
        def save_key():
            new_key = entry_key.get().strip()
            if not new_key:
                messagebox.showwarning("Empty Key", "Please enter an API key or cancel.", parent=dialog)
                return
                
            env_lines = []
            key_replaced = False
            try:
                if os.path.exists(get_base_path(".env")):
                    with open(get_base_path(".env"), "r") as env_f:
                        for line in env_f:
                            if line.strip().startswith("GEMINI_API_KEY="):
                                env_lines.append(f"GEMINI_API_KEY={new_key}\n")
                                key_replaced = True
                            else:
                                env_lines.append(line)
                if not key_replaced:
                    env_lines.append(f"GEMINI_API_KEY={new_key}\n")
                    
                with open(get_base_path(".env"), "w") as env_f:
                    env_f.writelines(env_lines)
                
                os.environ["GEMINI_API_KEY"] = new_key
                self.update_ai_connection_status()
                messagebox.showinfo("Success", "API key saved and connection status updated.", parent=dialog)
                dialog.destroy()
            except Exception as e:
                messagebox.showerror("Save Error", f"Failed to save key to .env:\n{e}", parent=dialog)
                
        btn_save = ttk.Button(dialog, text="Save Key", command=save_key, style="Modern.TButton")
        btn_save.pack(pady=15)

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

    def run_lldp_auto_description(self):
        selected = self.get_selected_devices()
        if not selected:
            messagebox.showwarning("Warning", "Please select one or more switches from the left panel first.")
            return

        progress_win = tk.Toplevel(self.root)
        progress_win.title("Scanning LLDP...")
        progress_win.geometry("400x120")
        progress_win.configure(bg=BG_MAIN)
        progress_win.resizable(False, False)
        progress_win.transient(self.root)
        progress_win.grab_set()
        
        pw = self.root.winfo_width()
        ph = self.root.winfo_height()
        px = self.root.winfo_x()
        py = self.root.winfo_y()
        progress_win.geometry(f"+{px + pw//2 - 200}+{py + ph//2 - 60}")

        lbl = tk.Label(progress_win, text="Querying LLDP neighbor details...\nThis might take a moment.", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg=BG_MAIN)
        lbl.pack(pady=30)
        
        discovered_links = []
        errors = []

        def worker():
            for ip, host in selected:
                try:
                    self.log(f"[INFO] Connecting to {host} ({ip}) for LLDP scan...\n")
                    ssh, shell = self.get_ssh_shell(ip)
                    
                    shell.send("get switch lldp neighbors-detail\n")
                    time.sleep(2.5)
                    
                    out = ""
                    while shell.recv_ready():
                        out += shell.recv(65535).decode('utf-8', errors='ignore')
                        
                    ssh.close()
                    
                    parsed = self.parse_lldp_neighbors_detail(out)
                    self.log(f"[SUCCESS] Discovered {len(parsed)} LLDP neighbors on {host} ({ip})\n")
                    for p in parsed:
                        discovered_links.append({
                            "sw_ip": ip,
                            "sw_host": host,
                            "local_port": p["local_port"],
                            "neigh_host": p["neighbor_host"],
                            "neigh_port": p["neighbor_port"]
                        })
                except Exception as e:
                    errors.append(f"{host}: {e}")
                    self.log(f"[ERROR] Failed to query LLDP on {host}: {e}\n")

            self.root.after(0, lambda: finalize())

        def finalize():
            progress_win.destroy()
            if errors:
                messagebox.showerror("Scan Errors", "Some devices failed during the scan:\n" + "\n".join(errors))
            
            if not discovered_links:
                messagebox.showinfo("Complete", "LLDP Port Scan completed: No neighbor links discovered.")
                return

            self.show_lldp_review_window(discovered_links)

        threading.Thread(target=worker, daemon=True).start()

    def show_lldp_review_window(self, links):
        review_win = tk.Toplevel(self.root)
        review_win.title("LLDP Port Descriptions Review")
        review_win.geometry("900x600")
        review_win.configure(bg=BG_MAIN)
        review_win.transient(self.root)
        review_win.grab_set()

        pw = self.root.winfo_width()
        ph = self.root.winfo_height()
        px = self.root.winfo_x()
        py = self.root.winfo_y()
        review_win.geometry(f"+{px + pw//2 - 450}+{py + ph//2 - 300}")

        title_lbl = tk.Label(review_win, text="LLDP Discovered Port Neighbors & Descriptions", font=(FONT_FAMILY, 12, "bold"), fg=ACCENT_BLUE, bg=BG_MAIN)
        title_lbl.pack(anchor="w", padx=20, pady=(15, 5))

        hint_lbl = tk.Label(review_win, text="Double-click a row to toggle between APPLY and SKIP configuration status.", font=(FONT_FAMILY, 9, "italic"), fg=FG_MUTED, bg=BG_MAIN)
        hint_lbl.pack(anchor="w", padx=20, pady=(0, 10))

        table_frame = tk.Frame(review_win, bg=BG_CARD)
        table_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 10))

        cols = ("status", "switch", "local_port", "neigh_host", "neigh_port", "description")
        tree, _ = self.create_treeview_with_scrollbars(table_frame, cols)
        
        tree.heading("status", text="Action Status")
        tree.heading("switch", text="Target Switch")
        tree.heading("local_port", text="Local Port")
        tree.heading("neigh_host", text="Neighbor Name")
        tree.heading("neigh_port", text="Neighbor Port")
        tree.heading("description", text="Generated Description String")

        tree.column("status", width=100, anchor="center")
        tree.column("switch", width=140, anchor="center")
        tree.column("local_port", width=100, anchor="center")
        tree.column("neigh_host", width=160, anchor="center")
        tree.column("neigh_port", width=100, anchor="center")
        tree.column("description", width=250, anchor="w")

        row_id_map = {}

        for idx, item in enumerate(links):
            sanitized_host = re.sub(r'[^a-zA-Z0-9_\-]', '_', item["neigh_host"])
            sanitized_port = re.sub(r'[^a-zA-Z0-9_\-]', '_', item["neigh_port"])
            desc_str = f"to-{sanitized_host}-{sanitized_port}"[:60]
            
            row_id = tree.insert("", tk.END, values=(
                "APPLY",
                item["sw_host"],
                item["local_port"],
                item["neigh_host"],
                item["neigh_port"],
                desc_str
            ))
            row_id_map[row_id] = {
                "ip": item["sw_ip"],
                "host": item["sw_host"],
                "local_port": item["local_port"],
                "desc": desc_str
            }

        def toggle_status(event):
            selected_item = tree.selection()
            if not selected_item:
                return
            for row_id in selected_item:
                vals = list(tree.item(row_id, "values"))
                vals[0] = "SKIP" if vals[0] == "APPLY" else "APPLY"
                tree.item(row_id, values=vals)

        tree.bind("<Double-1>", toggle_status)

        btn_bar = tk.Frame(review_win, bg=BG_MAIN)
        btn_bar.pack(fill=tk.X, padx=20, pady=(5, 15))

        def set_all(action):
            for row_id in tree.get_children():
                vals = list(tree.item(row_id, "values"))
                vals[0] = action
                tree.item(row_id, values=vals)

        btn_all = ttk.Button(btn_bar, text="Select All (APPLY)", style="Modern.TButton", command=lambda: set_all("APPLY"))
        btn_all.pack(side=tk.LEFT, padx=5)

        btn_none = ttk.Button(btn_bar, text="Clear All (SKIP)", style="Modern.TButton", command=lambda: set_all("SKIP"))
        btn_none.pack(side=tk.LEFT, padx=5)

        btn_toggle = ttk.Button(btn_bar, text="Toggle Selected", style="Modern.TButton", command=lambda: toggle_status(None))
        btn_toggle.pack(side=tk.LEFT, padx=5)

        def apply_changes():
            items_to_apply = []
            for row_id in tree.get_children():
                vals = tree.item(row_id, "values")
                if vals[0] == "APPLY":
                    items_to_apply.append(row_id_map[row_id])

            if not items_to_apply:
                messagebox.showwarning("Warning", "No ports set to APPLY configuration status.")
                return

            review_win.destroy()
            self.write_lldp_port_descriptions(items_to_apply)

        btn_apply = ttk.Button(btn_bar, text="Write Configurations to Switch(es)", style="Action.TButton", command=apply_changes)
        btn_apply.pack(side=tk.RIGHT, padx=5)

    def write_lldp_port_descriptions(self, items):
        def worker():
            self.log("\n" + "="*60 + "\n")
            self.log("LLDP PORT DESCRIPTION CONFIGURATION START\n")
            self.log("="*60 + "\n\n")

            grouped = {}
            for item in items:
                grouped.setdefault(item["ip"], []).append(item)

            for ip, list_items in grouped.items():
                host = list_items[0]["host"]
                try:
                    self.log(f"[INFO] Connecting to configure {host} ({ip})...\n")
                    ssh, shell = self.get_ssh_shell(ip)
                    
                    shell.send("config system console\n")
                    shell.send("set output standard\n")
                    shell.send("end\n")
                    time.sleep(1)
                    if shell.recv_ready():
                        shell.recv(65535)

                    for item in list_items:
                        port = item["local_port"]
                        desc = item["desc"]
                        self.log(f"  * Configuring port {port} -> description: \"{desc}\"\n")
                        
                        cmds = [
                            "config switch physical-port",
                            f"edit {port}",
                            f'set description "{desc}"',
                            "next",
                            "end"
                        ]
                        for cmd in cmds:
                            shell.send(cmd + "\n")
                            time.sleep(0.4)
                            
                        time.sleep(0.5)
                        out = ""
                        while shell.recv_ready():
                            out += shell.recv(65535).decode('utf-8', errors='ignore')
                        
                        if "error" in out.lower() or "fail" in out.lower():
                            self.log(f"    [WARNING] Possible error config on port {port}: {out.strip()}\n")
                        else:
                            self.log(f"    [OK] Description written successfully.\n")

                    ssh.close()
                except Exception as e:
                    self.log(f"[ERROR] Failed to configure switch {host} ({ip}): {e}\n")

            self.log("\n" + "="*60 + "\n")
            self.log("LLDP PORT DESCRIPTION CONFIGURATION COMPLETE\n")
            self.log("="*60 + "\n\n")

        threading.Thread(target=worker, daemon=True).start()


    def perform_database_sync(self, selected, scan_name, username=None, password=None):
        def worker():
            self.log("="*60 + "\n")
            self.log(f"STARTING BACKGROUND SWITCH DATABASE SYNC: '{scan_name}'\n")
            self.log("="*60 + "\n")
            
            try:
                conn = sqlite3.connect(self.db_path, timeout=30.0)
                cursor = conn.cursor()
            except Exception as e:
                self.log(f"[ERROR] Failed to connect to SQLite database: {e}\n")
                return
                
            for ip, host in selected:
                self.log(f"\n--- Syncing Switch: {host} ({ip}) ---\n")
                try:
                    ssh, shell = self.get_ssh_shell(ip, username=username, password=password)
                    
                    shell.send("config system console\nset output standard\nend\n")
                    time.sleep(1)
                    if shell.recv_ready():
                        shell.recv(65535)
                        
                    out_status = self.read_until_prompt(shell, "get system status")
                        
                    hn_match = re.search(r'Hostname:\s+(\S+)', out_status)
                    if hn_match:
                        host = hn_match.group(1)
                        
                        device_type = ""
                        ver_match = re.search(r'Version:\s+([^\s]+)', out_status)
                        if ver_match:
                            device_type = ver_match.group(1).strip()
                            
                        cursor.execute("INSERT OR REPLACE INTO devices (scan_name, ip, host, device_type) VALUES (?, ?, ?, ?)", (scan_name, ip, host, device_type))
                        conn.commit()
                        
                    is_fortigate = "FortiGate" in out_status or "FortiWiFi" in out_status
                    if is_fortigate:
                        self.log(f"  [INFO] Detected FortiGate/FortiWiFi firewall. Switch-only commands will be bypassed.\n")
                    
                    # Fetch entire configuration backup
                    config_out = self.read_until_prompt(shell, "show", timeout=300)
                            
                    # Clean up prompt and echo command
                    lines = config_out.splitlines()
                    clean_lines = []
                    for line in lines:
                        if line.strip() == "show" or (host and host in line and "#" in line):
                            continue
                        clean_lines.append(line)
                    config_clean = "\n".join(clean_lines)
                    
                    if "config firewall policy" not in config_clean:
                        self.log(f"  [INFO] Fetching hidden firewall/routing blocks explicitly...\n")
                        for eb in ["show firewall policy", "show router static", "show router ospf", "show router bgp"]:
                            eb_out = self.read_until_prompt(shell, eb, timeout=30)
                            eb_clean = []
                            for line in eb_out.splitlines():
                                if line.strip() == eb or (host and host in line and ("#" in line or "$" in line)):
                                    continue
                                eb_clean.append(line)
                            config_clean += "\n\n" + "\n".join(eb_clean)
                    
                    cursor.execute("DELETE FROM device_backups WHERE scan_name = ? AND ip = ?", (scan_name, ip))
                    cursor.execute("INSERT OR REPLACE INTO device_backups (scan_name, ip, config) VALUES (?, ?, ?)", (scan_name, ip, config_clean))
                    conn.commit()
                    self.log(f"  [OK] Saved configuration backup to database ({len(config_clean)} characters).\n")
                    
                    cursor.execute("DELETE FROM interfaces WHERE scan_name = ? AND ip = ?", (scan_name, ip))
                    cursor.execute("DELETE FROM vlans WHERE scan_name = ? AND ip = ?", (scan_name, ip))
                    cursor.execute("DELETE FROM trunks WHERE scan_name = ? AND ip = ?", (scan_name, ip))
                    cursor.execute("DELETE FROM arp WHERE scan_name = ? AND ip = ?", (scan_name, ip))
                    cursor.execute("DELETE FROM routes WHERE scan_name = ? AND ip = ?", (scan_name, ip))
                    cursor.execute("DELETE FROM ospf_interfaces WHERE scan_name = ? AND ip = ?", (scan_name, ip))
                    cursor.execute("DELETE FROM ospf_neighbors WHERE scan_name = ? AND ip = ?", (scan_name, ip))
                    cursor.execute("DELETE FROM vrrp WHERE scan_name = ? AND ip = ?", (scan_name, ip))
                    cursor.execute("DELETE FROM lldp_neighbors WHERE scan_name = ? AND ip = ?", (scan_name, ip))
                    conn.commit()
                    
                    out_phys = self.read_until_prompt(shell, "get switch physical-port") if not is_fortigate else "" if not is_fortigate else ""
                        
                    desc_map = {}
                    m_block = re.search(r'config switch physical-port(.*?)^\s*end', config_clean, re.DOTALL | re.MULTILINE)
                    if m_block:
                        phys_block = m_block.group(1)
                        for port_match in re.finditer(r'edit\s+"([^"]+)"(.*?)(?=^\s*edit|^\s*$)', phys_block, re.DOTALL | re.MULTILINE):
                            local_port = port_match.group(1)
                            desc_match = re.search(r'set description\s+"([^"]+)"', port_match.group(2))
                            if desc_match:
                                desc_map[local_port] = desc_match.group(1)
                                
                    cursor.execute("DELETE FROM physical_ports WHERE scan_name = ? AND ip = ?", (scan_name, ip))
                    blocks = out_phys.split('== [')
                    for b in blocks:
                        m_name = re.search(r'name:\s*(port\d+)', b)
                        if m_name:
                            pname = m_name.group(1)
                            lstat = "UP" if "link-status: up" in b else "DOWN"
                            spd_m = re.search(r'speed:\s*([^\s]+)', b)
                            spd = spd_m.group(1) if spd_m else ""
                            desc = desc_map.get(pname, "")
                            cursor.execute("INSERT OR REPLACE INTO physical_ports (scan_name, ip, port_name, status, description, speed) VALUES (?, ?, ?, ?, ?, ?)", (scan_name, ip, pname, lstat, desc, spd))
                    conn.commit()
                    
                    out_interfaces = self.read_until_prompt(shell, "show system interface")
                        
                    ifaces = self.parse_interfaces(out_interfaces)
                    for name, data in ifaces.items():
                        cursor.execute(
                            "INSERT OR REPLACE INTO interfaces (scan_name, ip, name, ip_addr, netmask, vlanid) VALUES (?, ?, ?, ?, ?, ?)",
                            (scan_name, ip, name, data['ip'], data['netmask'], data['vlanid'])
                        )
                    conn.commit()
                    
                    out_vlans = self.read_until_prompt(shell, "show switch vlan") if not is_fortigate else "" if not is_fortigate else ""
                        
                    vlan_blocks = re.findall(r'edit\s+(\d+)(.*?)(?=next|edit|$)', out_vlans, re.DOTALL)
                    for v_id_str, v_body in vlan_blocks:
                        v_id = int(v_id_str)
                        desc_match = re.search(r'set\s+description\s+("([^"]+)"|([^\s\n\r]+))', v_body)
                        if desc_match:
                            desc = desc_match.group(2) if desc_match.group(2) else desc_match.group(3)
                        else:
                            desc = f"VLAN {v_id}"
                        cursor.execute(
                            "INSERT OR REPLACE INTO vlans (scan_name, ip, vlanid, description) VALUES (?, ?, ?, ?)",
                            (scan_name, ip, v_id, desc)
                        )
                    conn.commit()
                    
                    out_sw_intf = self.read_until_prompt(shell, "show switch interface") if not is_fortigate else "" if not is_fortigate else ""
                        
                    out_trunks = self.read_until_prompt(shell, "diagnose switch trunk list") if not is_fortigate else "" if not is_fortigate else ""
                        
                    out_stp = self.read_until_prompt(shell, "diagnose stp summary list") if not is_fortigate else "" if not is_fortigate else ""
                        
                    trunks_allowed = self.parse_trunks(out_sw_intf)
                    for trunk_name, allowed_list in trunks_allowed.items():
                        lacp = self.parse_lacp_trunk(out_trunks, trunk_name)
                        if lacp:
                            active_ports = ",".join(lacp['active_ports'])
                            blocked_ports = ",".join([f"{p}({status})" for p, status in lacp['non_active_ports'].items()])
                        else:
                            active_ports = "N/A"
                            blocked_ports = "N/A"
                            
                        role, stp_state = self.check_stp_blocked(out_stp, trunk_name)
                        stp_val = f"{role or 'N/A'}/{stp_state or 'N/A'}"
                        allowed_vlans_str = ",".join(map(str, allowed_list))
                        
                        cursor.execute(
                            "INSERT OR REPLACE INTO trunks (scan_name, ip, name, allowed_vlans, active_ports, blocked_ports, stp_state) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            (scan_name, ip, trunk_name, allowed_vlans_str, active_ports, blocked_ports, stp_val)
                        )
                    conn.commit()
                    
                    out_arp = self.read_until_prompt(shell, "get system arp")
                        
                    for line in out_arp.strip().split('\n'):
                        line = line.strip()
                        if not line or line.startswith("Address") or "arp" in line.lower():
                            continue
                        parts = re.split(r'\s+', line)
                        if len(parts) >= 4:
                            arp_ip = parts[0]
                            mac = parts[2]
                            interface = parts[3]
                            if re.match(r'^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$', arp_ip):
                                cursor.execute(
                                    "INSERT OR REPLACE INTO arp (scan_name, ip, arp_ip, mac, interface) VALUES (?, ?, ?, ?, ?)",
                                    (scan_name, ip, arp_ip, mac, interface)
                                )
                    conn.commit()
                    
                    out_mac = self.read_until_prompt(shell, "get switch mac-address-table") if not is_fortigate else "" if not is_fortigate else ""
                        
                    for line in out_mac.strip().split('\n'):
                        line = line.strip()
                        if not line or "mac-address" in line.lower() or "address" in line.lower() or "total" in line.lower():
                            continue
                        parts = re.split(r'\s+', line)
                        if len(parts) >= 4:
                            mac_addr = parts[0].strip().lower()
                            if re.match(r'^([0-9a-f]{2}[:-]){5}([0-9a-f]{2})$', mac_addr):
                                vlan_id = parts[1].strip()
                                mac_type = parts[2].strip()
                                port_val = parts[3].strip()
                                try:
                                    vlan_id_int = int(vlan_id)
                                except ValueError:
                                    vlan_id_int = 0
                                cursor.execute(
                                    "INSERT OR REPLACE INTO mac_table (scan_name, ip, mac, vlanid, type, port) VALUES (?, ?, ?, ?, ?, ?)",
                                    (scan_name, ip, mac_addr, vlan_id_int, mac_type, port_val)
                                )
                    conn.commit()
                    
                    out_routing = self.read_until_prompt(shell, "get router info routing-table all")
                        
                    for line in out_routing.strip().split('\n'):
                        line = line.strip()
                        if not line or line.startswith("Codes:") or line.startswith("Gateway") or ("via" not in line and "connected" not in line):
                            continue
                        code_match = re.match(r'^([A-Z\*\s]+)\s+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}/\d+)', line)
                        if code_match:
                            code = code_match.group(1).strip()
                            dest = code_match.group(2).strip()
                            if "directly connected" in line:
                                gw = "0.0.0.0"
                                intf_part = line.split("connected,")[-1].strip()
                                intf = intf_part.split(',')[0].strip()
                            else:
                                via_part = line.split("via")[-1].strip()
                                via_subparts = [p.strip() for p in via_part.split(',')]
                                gw = via_subparts[0] if len(via_subparts) > 0 else "0.0.0.0"
                                intf = via_subparts[1] if len(via_subparts) > 1 else "N/A"
                                
                            cursor.execute(
                                "INSERT OR REPLACE INTO routes (scan_name, ip, code, destination, gateway, interface) VALUES (?, ?, ?, ?, ?, ?)",
                                (scan_name, ip, code, dest, gw, intf)
                            )
                    conn.commit()
                    
                    out_ospf_intf = self.read_until_prompt(shell, "get router info ospf interface")
                        
                    blocks = re.split(r'(\S+) is up', out_ospf_intf)
                    if len(blocks) >= 2:
                        for i in range(1, len(blocks), 2):
                            name = blocks[i]
                            body = blocks[i+1]
                            
                            ip_match = re.search(r'Internet Address ([\d\.\/]+)', body)
                            cost_match = re.search(r'Cost:\s*(\d+)', body)
                            state_match = re.search(r'State\s+([\w\-]+)', body)
                            type_match = re.search(r'Network Type\s+([\w\-]+)', body)
                            neigh_match = re.search(r'Neighbor Count is\s*(\d+)', body)
                            adj_match = re.search(r'Adjacent neighbor count is\s*(\d+)', body)
                            
                            ip_addr = ip_match.group(1) if ip_match else "N/A"
                            cost = cost_match.group(1) if cost_match else "N/A"
                            state = state_match.group(1) if state_match else "N/A"
                            net_type = type_match.group(1) if type_match else "N/A"
                            neigh_count = neigh_match.group(1) if neigh_match else "0"
                            adj_count = adj_match.group(1) if adj_match else "0"
                            
                            neighbors_str = f"{neigh_count} (Adj: {adj_count})"
                            cursor.execute(
                                "INSERT OR REPLACE INTO ospf_interfaces (scan_name, ip, name, ip_addr, cost, state, type, neighbors) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                (scan_name, ip, name, ip_addr, cost, state, net_type, neighbors_str)
                            )
                    conn.commit()
                    
                    out_ospf_neigh = self.read_until_prompt(shell, "get router info ospf neighbor")
                        
                    lines = out_ospf_neigh.strip().split('\n')
                    for line in lines:
                        line = line.strip()
                        if not line or line.startswith("Neighbor ID") or line.startswith("get router") or "neighbor" in line.lower():
                            continue
                        parts = re.split(r'\s+', line)
                        if len(parts) >= 7:
                            neigh_id = parts[0]
                            priority = parts[1]
                            state = parts[2]
                            up_time = parts[3]
                            dead_time = parts[4]
                            address = parts[5]
                            interface = parts[6]
                            cursor.execute(
                                "INSERT OR REPLACE INTO ospf_neighbors (scan_name, ip, neigh_id, priority, state, up_time, dead_time, address, local_interface) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                (scan_name, ip, neigh_id, priority, state, up_time, dead_time, address, interface)
                            )
                    conn.commit()

                    # VRRP Diagnostics
                    out_vrrp = self.read_until_prompt(shell, "get router info vrrp")
                    
                    vrrp_parsed = self.parse_vrrp_output(out_vrrp)
                    for item in vrrp_parsed:
                        cursor.execute(
                            "INSERT OR REPLACE INTO vrrp (scan_name, ip, interface, vrid, vrip, priority, state, vrmac) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (scan_name, ip, item["interface"], item["vrid"], item["vrip"], item["priority"], item["state"], item["vrmac"])
                        )
                    conn.commit()

                    # LLDP Neighbors
                    out_lldp = self.read_until_prompt(shell, "get switch lldp neighbors-detail") if not is_fortigate else "" if not is_fortigate else ""
                    
                    lldp_parsed = self.parse_lldp_neighbors_detail(out_lldp)
                    for item in lldp_parsed:
                        cursor.execute(
                            "INSERT OR REPLACE INTO lldp_neighbors (scan_name, ip, local_port, neighbor_host, neighbor_port) VALUES (?, ?, ?, ?, ?)",
                            (scan_name, ip, item["local_port"], item["neighbor_host"], item["neighbor_port"])
                        )
                    conn.commit()
                    
                    ssh.close()
                    self.log(f"[SUCCESS] Switch data sync completed for {host} ({ip})\n")
                    
                except Exception as e:
                    self.log(f"[ERROR] Failed to sync switch {host} ({ip}): {e}\n")
                    
            conn.close()
            self.root.after(0, self.load_devices)
            self.log("\n" + "="*60 + "\n")
            self.log(f"SWITCH DATABASE SYNC COMPLETED: '{scan_name}'\n")
            self.log("="*60 + "\n\n")
            self.root.after(0, self.update_db_scan_dropdown)
            self.root.after(0, self.update_mind_scan_dropdown)
            self.root.after(0, lambda: self.cb_db_scan.set(scan_name))
            self.root.after(0, lambda: self.cb_mind_scan.set(scan_name))
            self.root.after(0, self.run_db_search)
            
        threading.Thread(target=worker, daemon=True).start()

    def run_db_sync(self):
        selected = self.get_selected_devices()
        if not selected:
            return
            
        import tkinter.simpledialog as simpledialog
        scan_name = simpledialog.askstring(
            "New Scan Name", 
            "Enter a unique name for this scan:", 
            initialvalue=f"Scan_{time.strftime('%Y%m%d_%H%M%S')}"
        )
        if not scan_name:
            self.log("[WARNING] Sync aborted: Scan name was not provided.\n")
            return
            
        scan_name = scan_name.strip()
        self.perform_database_sync(selected, scan_name)

    def extract_db_backup(self):
        # 1. Get selection in the treeview
        selected_items = self.db_table.selection()
        
        # 2. Get active scan
        selected_scan = self.cb_db_scan.get().strip()
        if not selected_scan:
            messagebox.showwarning("Warning", "Please select a target scan database first.")
            return

        switch_ips = []
        if selected_items:
            # Get values of selected rows
            for item in selected_items:
                values = self.db_table.item(item, 'values')
                if values:
                    switch_ips.append(values[0])
        else:
            # If no selection in treeview, check if there is a selection in the left listbox
            selected_left = self.get_selected_devices()
            if selected_left:
                switch_ips = [dev[0] for dev in selected_left]
                
        if not switch_ips:
            messagebox.showwarning(
                "No Switch Selected", 
                "Please select one or more rows in the database browser or switches in the left pane to extract configuration backups."
            )
            return

        # Query config backups from database
        backups_to_save = []
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            for switch_ip in switch_ips:
                cursor.execute("SELECT config FROM device_backups WHERE scan_name = ? AND ip = ?", (selected_scan, switch_ip))
                row = cursor.fetchone()
                
                # Also get hostname if available
                cursor.execute("SELECT host FROM devices WHERE scan_name = ? AND ip = ?", (selected_scan, switch_ip))
                host_row = cursor.fetchone()
                hostname = host_row[0] if host_row else switch_ip
                
                if row and row[0]:
                    backups_to_save.append((hostname, switch_ip, row[0]))
                else:
                    self.log(f"[WARNING] No backup found for {hostname} ({switch_ip}) in scan '{selected_scan}'.\n")
                    
            conn.close()
        except Exception as e:
            messagebox.showerror("Database Error", f"Failed to query backup from database: {e}")
            return

        if not backups_to_save:
            messagebox.showwarning(
                "No Backups Found", 
                f"No configuration backups exist for the selected switch(es) in scan '{selected_scan}'.\n\nPlease run a database sync first."
            )
            return

        from tkinter import filedialog
        import os
        
        if len(backups_to_save) == 1:
            hostname, switch_ip, config_content = backups_to_save[0]
            default_filename = f"{hostname}_{selected_scan}_backup.conf"
            file_path = filedialog.asksaveasfilename(
                defaultextension=".conf",
                filetypes=[("Configuration Files", "*.conf;*.cfg;*.txt"), ("All files", "*.*")],
                initialfile=default_filename,
                title=f"Save Configuration Backup for {hostname}"
            )
            
            if not file_path:
                return

            try:
                with open(file_path, "w", encoding="utf-8") as f:
                    f.write(config_content)
                self.log(f"[SUCCESS] Configuration backup for {hostname} ({switch_ip}) saved to: {file_path}\n")
                messagebox.showinfo("Backup Exported", f"Successfully exported backup configuration to:\n{file_path}")
            except Exception as e:
                messagebox.showerror("Save Error", f"Failed to write configuration file:\n{e}")
        else:
            dir_path = filedialog.askdirectory(title=f"Select Directory to Save {len(backups_to_save)} Backups")
            if not dir_path:
                return
                
            saved_count = 0
            errors = 0
            for hostname, switch_ip, config_content in backups_to_save:
                filename = f"{hostname}_{selected_scan}_backup.conf"
                for c in ['/', '\\', ':', '*', '?', '"', '<', '>', '|']:
                    filename = filename.replace(c, "_")
                file_path = os.path.join(dir_path, filename)
                
                try:
                    with open(file_path, "w", encoding="utf-8") as f:
                        f.write(config_content)
                    self.log(f"[SUCCESS] Saved backup: {filename}\n")
                    saved_count += 1
                except Exception as e:
                    self.log(f"[ERROR] Failed to write {filename}: {e}\n")
                    errors += 1
                    
            messagebox.showinfo("Backups Exported", f"Successfully exported {saved_count} backups.\nErrors: {errors}\nDirectory:\n{dir_path}")

    def export_ai_agent_context(self, scan_name=None):
        if not scan_name:
            try:
                selected_tab = self.notebook.tab(self.notebook.select(), "text").strip()
                if "Network Map" in selected_tab:
                    scan_name = self.cb_map_scan.get().strip()
                elif "Network Mind" in selected_tab:
                    scan_name = self.cb_mind_scan.get().strip()
                else:
                    scan_name = self.cb_db_scan.get().strip()
            except Exception:
                scan_name = self.cb_db_scan.get().strip()
                
        if not scan_name:
            messagebox.showwarning("Warning", "Please select a target scan database first.")
            return
            
        from tkinter import filedialog
        default_filename = f"{scan_name}_ai_context.json"
        file_path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON Data File", "*.json"), ("All files", "*.*")],
            initialfile=default_filename,
            title="Export AI Agent Context Data"
        )
        if not file_path:
            return
            
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            tables = {
                "devices": ["ip", "host", "device_type"],
                "interfaces": ["ip", "name", "ip_addr", "netmask", "vlanid"],
                "vlans": ["ip", "vlanid", "description"],
                "trunks": ["ip", "name", "allowed_vlans", "active_ports", "blocked_ports", "stp_state"],
                "ospf_interfaces": ["ip", "name", "ip_addr", "cost", "state", "type", "neighbors"],
                "ospf_neighbors": ["ip", "neigh_id", "priority", "state", "up_time", "dead_time", "address", "local_interface"],
                "arp": ["ip", "arp_ip", "mac", "interface"],
                "routes": ["ip", "code", "destination", "gateway", "interface"],
                "vrrp": ["ip", "interface", "vrid", "vrip", "priority", "state", "vrmac"],
                "lldp_neighbors": ["ip", "local_port", "neighbor_host", "neighbor_port"],
                "topology_nodes": ["host", "ip", "x", "y"],
                "topology_links": ["link_id", "node1", "node2", "description", "node1_port", "node2_port", "node1_active_ports", "node2_active_ports"],
                "device_backups": ["ip", "config"]
            }
            
            context_data = {
                "scan_name": scan_name,
                "exported_at": time.strftime("%Y-%m-%d %H:%M:%S")
            }
            
            for t_name, cols in tables.items():
                try:
                    query = f"SELECT {', '.join(cols)} FROM {t_name} WHERE scan_name = ?"
                    cursor.execute(query, (scan_name,))
                    rows = cursor.fetchall()
                    records = []
                    for row in rows:
                        record = {}
                        for col, val in zip(cols, row):
                            record[col] = val
                        records.append(record)
                    context_data[t_name] = records
                except sqlite3.OperationalError:
                    context_data[t_name] = []
                    
            conn.close()
            
            import json
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(context_data, f, indent=4)
                
            self.log(f"[SUCCESS] Exported complete AI context data for scan '{scan_name}' to: {file_path}\n")
            messagebox.showinfo("Export Successful", f"AI Agent Context successfully exported to:\n{file_path}")
            
        except Exception as e:
            messagebox.showerror("Export Failed", f"Failed to export AI context: {e}")

    def open_excel_mapping_dialog(self):
        try:
            import pandas as pd
            from tkinter import filedialog
        except ImportError:
            messagebox.showerror("Missing Dependencies", "Pandas and OpenPyXL are required for this feature.\nPlease run: pip install pandas openpyxl")
            return
            
        file_path = filedialog.askopenfilename(
            title="Select Port Mapping Excel",
            filetypes=[("Excel files", "*.xlsx"), ("All files", "*.*")],
            initialdir=os.path.dirname(self.db_path)
        )
        
        if not file_path:
            return
            
        try:
            df = pd.read_excel(file_path)
            if not all(col in df.columns for col in ['Source Device', 'Source Port', 'Destination Device', 'Destination Port']):
                messagebox.showerror("Invalid Format", "Excel file must contain columns: Source Device, Source Port, Destination Device, Destination Port")
                return
        except Exception as e:
            messagebox.showerror("Error Reading File", str(e))
            return
            
        source_devices = df['Source Device'].dropna().unique().tolist()
        
        # Build fuzzy match dict
        import difflib
        db_devices = [host for ip, host in self.devices]
        
        dialog = tk.Toplevel(self.root)
        dialog.title("Map Excel Devices to Network")
        dialog.geometry("800x600")
        dialog.configure(bg=BG_MAIN)
        dialog.transient(self.root)
        dialog.grab_set()
        
        lbl = tk.Label(dialog, text="Verify Source Device Mapping", font=(FONT_FAMILY, 12, "bold"), fg=FG_MAIN, bg=BG_MAIN)
        lbl.pack(pady=10)
        
        frame = tk.Frame(dialog, bg=BG_MAIN)
        frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)
        
        canvas = tk.Canvas(frame, bg=BG_MAIN, highlightthickness=0)
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg=BG_MAIN)
        
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        mapping_vars = {}
        
        for idx, src_dev in enumerate(source_devices):
            row_frame = tk.Frame(scrollable_frame, bg=BG_CARD)
            row_frame.pack(fill=tk.X, pady=2)
            
            tk.Label(row_frame, text=src_dev, width=30, anchor="w", bg=BG_CARD, fg=FG_MAIN).pack(side=tk.LEFT, padx=10, pady=5)
            tk.Label(row_frame, text="  ➔  ", bg=BG_CARD, fg=FG_MUTED).pack(side=tk.LEFT)
            
            cb = ttk.Combobox(row_frame, values=["--- SKIP ---"] + db_devices, state="readonly", width=40)
            
            # Fuzzy match
            matches = difflib.get_close_matches(src_dev, db_devices, n=1, cutoff=0.3)
            if matches:
                cb.set(matches[0])
            else:
                cb.set("--- SKIP ---")
                
            cb.pack(side=tk.LEFT, padx=10, pady=5)
            mapping_vars[src_dev] = cb
            
        def start_push():
            final_mapping = {}
            for src, cb in mapping_vars.items():
                val = cb.get()
                if val != "--- SKIP ---":
                    final_mapping[src] = val
                    
            if not final_mapping:
                messagebox.showwarning("No Selection", "No devices mapped!")
                return
                
            dialog.destroy()
            self.execute_excel_push(df, final_mapping)
            
        btn_start = ttk.Button(dialog, text="Confirm & Push via SSH", style="Action.TButton", command=start_push)
        btn_start.pack(pady=20)

    def execute_excel_push(self, df, mapping):
        progress_dialog = tk.Toplevel(self.root)
        progress_dialog.title("SSH Push Progress")
        progress_dialog.geometry("700x500")
        progress_dialog.configure(bg=BG_MAIN)
        
        txt_log = tk.Text(progress_dialog, bg="#1e1e2e", fg="#cdd6f4", font=("Consolas", 10))
        txt_log.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        def log(msg):
            txt_log.insert(tk.END, msg + "\n")
            txt_log.see(tk.END)
            
        def push_worker():
            import paramiko
            import time
            import pandas as pd
            for src_dev, target_host in mapping.items():
                # Find IP
                ip = None
                for dev_ip, dev_host in self.devices:
                    if dev_host == target_host:
                        ip = dev_ip
                        break
                
                if not ip:
                    self.root.after(0, log, f"[!] Could not find IP for {target_host}. Skipping {src_dev}.")
                    continue
                    
                self.root.after(0, log, f"[*] Connecting to {target_host} ({ip}) for {src_dev}...")
                
                # Get ports to configure
                sub_df = df[df['Source Device'] == src_dev]
                
                try:
                    ssh, shell = self.get_ssh_shell(ip)
                    self.root.after(0, log, f"    [+] Connected successfully.")
                    
                    shell.send("config switch physical-port\r")
                    time.sleep(0.5)
                    
                    for _, row in sub_df.iterrows():
                        port = str(row['Source Port']).strip()
                        dest_dev = str(row['Destination Device']).strip()
                        dest_port = str(row['Destination Port']).strip()
                        
                        if pd.isna(dest_dev) or pd.isna(dest_port):
                            continue
                            
                        # Format port string (e.g., P43 -> port43)
                        if port.lower().startswith('p') and port[1:].isdigit():
                            port = "port" + port[1:]
                            
                        desc = f"{dest_dev}-{dest_port}"
                        
                        shell.send(f"edit {port}\r")
                        time.sleep(0.1)
                        shell.send(f"set description \"{desc}\"\r")
                        time.sleep(0.1)
                        shell.send("next\r")
                        time.sleep(0.1)
                        self.root.after(0, log, f"    [+] Port {port} -> {desc}")
                        
                    shell.send("end\r")
                    time.sleep(0.5)
                    ssh.close()
                    self.root.after(0, log, f"[*] Finished configuring {target_host}.\n")
                    
                except Exception as e:
                    self.root.after(0, log, f"    [-] Failed to configure {target_host}: {e}\n")
                    
            self.root.after(0, log, "\n[+] ALL TASKS COMPLETED!")
            
        import threading
        threading.Thread(target=push_worker, daemon=True).start()




    def setup_live_map_tab(self):
        tab = tk.Frame(self.notebook, bg=BG_CARD)
        self.notebook.add(tab, text=" Live Map Dashboard ")
        
        top_bar = tk.Frame(tab, bg="#2d2d3f", highlightthickness=1, highlightbackground="#45475a")
        top_bar.pack(fill=tk.X, padx=20, pady=10, ipady=5)

        lbl_scan = tk.Label(top_bar, text="Target Scan:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_scan.pack(side=tk.LEFT, padx=10, pady=10)

        self.cb_live_map_scan = ttk.Combobox(top_bar, width=20, state="readonly")
        self.cb_live_map_scan.bind("<<ComboboxSelected>>", self.load_live_map)
        self.cb_live_map_scan.pack(side=tk.LEFT, padx=5, pady=10)

        lbl_comm = tk.Label(top_bar, text="SNMPv2 Community:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_comm.pack(side=tk.LEFT, padx=10, pady=10)

        self.ent_snmp_comm = ttk.Entry(top_bar, width=15)
        self.ent_snmp_comm.insert(0, "public")
        self.ent_snmp_comm.pack(side=tk.LEFT, padx=5, pady=10)

        lbl_interval = tk.Label(top_bar, text="Interval:", font=(FONT_FAMILY, 10, "bold"), fg=FG_MAIN, bg="#2d2d3f")
        lbl_interval.pack(side=tk.LEFT, padx=10, pady=10)

        self.cb_live_map_interval = ttk.Combobox(top_bar, values=["5s", "10s", "30s", "60s"], width=5, state="readonly")
        self.cb_live_map_interval.set("10s")
        self.cb_live_map_interval.pack(side=tk.LEFT, padx=5, pady=10)
        
        self.live_map_enabled = tk.BooleanVar(value=False)
        chk_live = tk.Checkbutton(top_bar, text="Enable SNMP Polling", variable=self.live_map_enabled, bg="#2d2d3f", fg=FG_MAIN, selectcolor="#1e1e2e", font=(FONT_FAMILY, 9), command=self.toggle_live_map)
        chk_live.pack(side=tk.LEFT, padx=10, pady=10)
        
        canvas_frame = tk.Frame(tab, bg=BG_CARD)
        canvas_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=(0, 20))
        
        self.live_map_canvas = tk.Canvas(canvas_frame, bg=BG_MAIN, highlightthickness=1, highlightbackground="#45475a")
        self.live_map_canvas.pack(fill=tk.BOTH, expand=True)

        self.live_map_after_id = None
        self.live_map_nodes = {}
        self.live_map_links = []
        self.live_zoom_factor = 1.0
        
        self.snmp_ifindex_cache = {}
        self.snmp_link_state_cache = {}

    def load_live_map(self, event=None):
        scan_name = self.cb_live_map_scan.get().strip()
        if not scan_name: return
        self.live_map_nodes.clear()
        self.live_map_links.clear()
        self.live_map_node_ips = {}
        
        if hasattr(self, 'scan_name') and scan_name == getattr(self, 'scan_name', '') and getattr(self, 'map_nodes', None):
            # Load directly from active memory if it matches the current scan
            for host, node in self.map_nodes.items():
                self.live_map_nodes[host] = {"ip": node["ip"], "x": node["x"], "y": node["y"]}
                self.live_map_node_ips[host] = node["ip"]
            for link in self.map_links:
                self.live_map_links.append(link.copy())
                if link["link_id"] not in self.snmp_link_state_cache:
                    self.snmp_link_state_cache[link["link_id"]] = "UNKNOWN"
        else:
            try:
                import sqlite3
                conn = sqlite3.connect(self.db_path)
                cursor = conn.cursor()
                cursor.execute("SELECT host, ip, x, y FROM topology_nodes WHERE scan_name=?", (scan_name,))
                for r in cursor.fetchall():
                    self.live_map_nodes[r[0]] = {"ip": r[1], "x": r[2], "y": r[3]}
                    self.live_map_node_ips[r[0]] = r[1]
                
                cursor.execute("SELECT link_id, node1, node2, description, node1_port, node2_port, node1_active_ports, node2_active_ports FROM topology_links WHERE scan_name=?", (scan_name,))
                for r in cursor.fetchall():
                    link = {
                        "link_id": r[0], "node1": r[1], "node2": r[2], "desc": r[3],
                        "node1_port": r[4], "node2_port": r[5],
                        "node1_active_ports": r[6], "node2_active_ports": r[7]
                    }
                    self.live_map_links.append(link)
                    if link["link_id"] not in self.snmp_link_state_cache:
                        self.snmp_link_state_cache[link["link_id"]] = "UNKNOWN"
                conn.close()
            except Exception:
                pass
        self.draw_live_map()

    def toggle_live_map(self):
        if self.live_map_enabled.get():
            self.load_live_map()
            self.snmp_polling = True
            scan_name = self.cb_live_map_scan.get().strip()
            community = self.ent_snmp_comm.get().strip()
            if scan_name and community:
                import threading
                threading.Thread(target=self._snmp_worker, args=(scan_name, community), daemon=True).start()
        else:
            self.snmp_polling = False

    def _snmp_worker(self, scan_name, community):
        import asyncio
        asyncio.run(self._async_snmp_worker(scan_name, community))

    async def _async_snmp_worker(self, scan_name, community):
        from pysnmp.hlapi.v3arch.asyncio import walk_cmd, get_cmd, SnmpEngine, CommunityData, UdpTransportTarget, ContextData, ObjectType, ObjectIdentity
        import asyncio
        engine = SnmpEngine()
        
        async def get_snmp_ifindex(ip, port_name):
            if ip not in self.snmp_ifindex_cache:
                self.snmp_ifindex_cache[ip] = {}
            if port_name in self.snmp_ifindex_cache[ip]:
                return self.snmp_ifindex_cache[ip][port_name]
            
            try:
                target = await UdpTransportTarget.create((ip, 161), timeout=1.0, retries=1)
                async for (errInd, errStat, errIdx, varBinds) in walk_cmd(
                    engine, CommunityData(community, mpModel=1), target, ContextData(),
                    ObjectType(ObjectIdentity('1.3.6.1.2.1.2.2.1.2')), lexicographicMode=False
                ):
                    if errInd or errStat: break
                    for varBind in varBinds:
                        oid = str(varBind[0])
                        val = str(varBind[1])
                        idx = oid.split('.')[-1]
                        self.snmp_ifindex_cache[ip][val] = idx
                        if val.lower() == port_name.lower():
                            return idx
            except Exception: pass
            return None

        import logging
        import time
        logging.getLogger("paramiko").setLevel(logging.CRITICAL)
        ip_semaphores = {}
        ssh_cache = {}
        
        async def get_snmp_oper_status(ip, ifindex, port_name=None):
            if ifindex is None and port_name is not None:
                def _do_ssh():
                    try:
                        now = time.time()
                        cached_time, cached_out = ssh_cache.get(ip, (0, ""))
                        if now - cached_time > 10 or not cached_out:
                            import paramiko
                            ssh, _ = self.get_ssh_shell(ip, timeout_val=3)
                            _, stdout, _ = ssh.exec_command("get switch physical-port\nget switch trunk\n")
                            out = stdout.read().decode('utf-8', errors='ignore').lower()
                            ssh.close()
                            ssh_cache[ip] = (now, out)
                        else:
                            out = cached_out
                            
                        def _check_port(pname):
                            idx = out.find(pname.lower())
                            if idx != -1:
                                sub = out[idx:idx+500]
                                import re
                                m = re.search(r'members\s*:\s*([a-z0-9 ]+)', sub)
                                if m and 'egress-drop-mode' not in sub[:100]:
                                    members = m.group(1).strip().split()
                                    up_count = 0
                                    for mem in members:
                                        if _check_port(mem) == 'UP':
                                            up_count += 1
                                    return 'UP' if up_count > 0 else 'DOWN'
                                up_idx = sub.find('status: up')
                                down_idx = sub.find('status: down')
                                if up_idx != -1 and (down_idx == -1 or up_idx < down_idx):
                                    return "UP"
                                if down_idx != -1 and (up_idx == -1 or down_idx < up_idx):
                                    return "DOWN"
                            return "UNKNOWN"
                        return _check_port(port_name)
                    except Exception:
                        pass
                    return "UNKNOWN"
                async def _ssh_with_sem():
                    if ip not in ip_semaphores:
                        ip_semaphores[ip] = asyncio.Semaphore(1)
                    async with ip_semaphores[ip]:
                        return await asyncio.to_thread(_do_ssh)
                return await _ssh_with_sem()
            try:
                target = await UdpTransportTarget.create((ip, 161), timeout=1.0, retries=0)
                errInd, errStat, errIdx, varBinds = await get_cmd(
                    engine, CommunityData(community, mpModel=1), target, ContextData(),
                    ObjectType(ObjectIdentity(f'1.3.6.1.2.1.2.2.1.8.{ifindex}'))
                )
                if not errInd and not errStat:
                    val = int(varBinds[0][1])
                    return "UP" if val == 1 else "DOWN"
            except Exception: pass
            return "UNKNOWN"

        async def process_link(link):
            ip1 = self.live_map_node_ips.get(link["node1"])
            ip2 = self.live_map_node_ips.get(link["node2"])
            p1 = link["node1_port"]
            p2 = link["node2_port"]
            
            stat1 = "UNKNOWN"
            stat2 = "UNKNOWN"
            
            if ip1 and p1:
                idx1 = await get_snmp_ifindex(ip1, p1)
                stat1 = await get_snmp_oper_status(ip1, idx1, p1)
                
            if ip2 and p2:
                idx2 = await get_snmp_ifindex(ip2, p2)
                stat2 = await get_snmp_oper_status(ip2, idx2, p2)
                
            link_state = "UNKNOWN"
            if stat1 == "DOWN" or stat2 == "DOWN":
                link_state = "DOWN"
            elif stat1 == "UP" and stat2 == "UP":
                link_state = "UP"
            elif stat1 == "UP" and not ip2:
                link_state = "UP"
            elif stat2 == "UP" and not ip1:
                link_state = "UP"
            elif stat1 == "UP" and stat2 == "UNKNOWN":
                link_state = "UP"
            elif stat2 == "UP" and stat1 == "UNKNOWN":
                link_state = "UP"
                
            self.snmp_link_state_cache[link["link_id"]] = link_state

        while self.snmp_polling:
            tasks = [process_link(link) for link in self.live_map_links]
            if tasks:
                await asyncio.gather(*tasks)
            
            self.root.after(0, self.draw_live_map)
            
            val = self.cb_live_map_interval.get().replace("s", "")
            try:
                sec = int(val)
            except ValueError:
                sec = 10
            await asyncio.sleep(sec)

    def draw_live_map(self):
        self.live_map_canvas.delete("all")
        width = self.live_map_canvas.winfo_width()
        height = self.live_map_canvas.winfo_height()
        for i in range(0, max(2000, width), 40):
            self.live_map_canvas.create_line(i, 0, i, max(2000, height), fill="#313244", tags="grid")
            self.live_map_canvas.create_line(0, i, max(2000, width), i, fill="#313244", tags="grid")

        import math
        endpoint_groups = {}
        for link in self.live_map_links:
            pair = (min(link["node1"], link["node2"]), max(link["node1"], link["node2"]))
            endpoint_groups.setdefault(pair, []).append(link)

        for pair, group in endpoint_groups.items():
            n1 = self.live_map_nodes.get(pair[0])
            n2 = self.live_map_nodes.get(pair[1])
            if n1 and n2:
                x1, y1 = n1["x"] * self.live_zoom_factor, n1["y"] * self.live_zoom_factor
                x2, y2 = n2["x"] * self.live_zoom_factor, n2["y"] * self.live_zoom_factor
                
                dx, dy = x2 - x1, y2 - y1
                dist = math.hypot(dx, dy)
                if dist == 0: dist = 1
                nx, ny = -dy / dist, dx / dist
                
                total_links = len(group)
                spacing = 25
                
                for idx, link in enumerate(group):
                    state = self.snmp_link_state_cache.get(link["link_id"], "UNKNOWN")
                    
                    if state == "DOWN":
                        color = "#F38BA8" # Red
                        width_px = 3
                    elif state == "UP":
                        color = "#A6E3A1" # Green
                        width_px = 3
                    else:
                        color = "#89DCEB" # Cyan/Gray for unknown
                        width_px = 2

                    offset = (idx - (total_links - 1) / 2) * spacing
                    ox1 = x1 + nx * offset
                    oy1 = y1 + ny * offset
                    ox2 = x2 + nx * offset
                    oy2 = y2 + ny * offset
                    
                    self.live_map_canvas.create_line(ox1, oy1, ox2, oy2, fill=color, width=width_px)
                    
                    if link.get("node1_port") and link.get("node2_port"):
                        p1_label = link["node1_port"].split("_")[0]
                        p2_label = link["node2_port"].split("_")[0]
                        label_stagger = (idx % 2) * 15
                        self.live_map_canvas.create_text(ox1 + (x2 - x1)*0.15 + nx*label_stagger, oy1 + (y2 - y1)*0.15 + ny*label_stagger, text=p1_label, fill="#cdd6f4", font=("Consolas", 7))
                        self.live_map_canvas.create_text(ox2 - (x2 - x1)*0.15 + nx*label_stagger, oy2 - (y2 - y1)*0.15 + ny*label_stagger, text=p2_label, fill="#cdd6f4", font=("Consolas", 7))

        for host, node in self.live_map_nodes.items():
            x, y = node["x"] * self.live_zoom_factor, node["y"] * self.live_zoom_factor
            r = int(25 * self.live_zoom_factor)
            self.live_map_canvas.create_oval(x-r, y-r, x+r, y+r, fill="#1e1e2e", outline="#89B4FA", width=2)
            self.live_map_canvas.create_text(x, y - r - 10, text=host, fill="#89B4FA", font=("Consolas", 9, "bold"))
            self.live_map_canvas.create_text(x, y + r + 10, text=node["ip"], fill="#A6E3A1", font=("Consolas", 8))




    def on_treeview_right_click(self, event):
        item_id = self.device_listbox.identify_row(event.y)
        
        menu = tk.Menu(self.root, tearoff=0, bg=BG_CARD, fg=FG_MAIN, activebackground=ACCENT_BLUE, activeforeground=BG_MAIN, font=(FONT_FAMILY, 10))
        
        if not item_id:
            menu.add_command(label="Create New Group", command=self.create_group)
            menu.tk_popup(event.x_root, event.y_root)
            return
            
        # Select the item that was right-clicked
        self.device_listbox.selection_set(item_id)
        self.device_listbox.focus(item_id)
        
        # Create menu
        menu = tk.Menu(self.root, tearoff=0, bg=BG_CARD, fg=FG_MAIN, activebackground=ACCENT_BLUE, activeforeground=BG_MAIN, font=(FONT_FAMILY, 10))
        
        if not item_id.startswith("dev_"):
            # It's a folder (group)
            menu.add_command(label="Create Sub-group", command=lambda: self.create_group(item_id))
            menu.add_command(label="Edit Group Name", command=lambda: self.rename_group(item_id))
            menu.add_command(label="Remove Group", command=lambda: self.remove_group(item_id))
        else:
            # It's a device — get its IP from the values tuple
            vals = self.device_listbox.item(item_id, 'values')
            dev_ip = vals[0] if vals else None
            
            if dev_ip:
                menu.add_command(label=f"🌐  Open Web Page (https://{dev_ip})",
                                 command=lambda ip=dev_ip: __import__('webbrowser').open(f"https://{ip}"))
                menu.add_separator()
            menu.add_command(label="Move to Group", command=self.show_assign_group_dialog)
            menu.add_command(label="Remove Device", command=self.remove_selected_devices)
            
        menu.tk_popup(event.x_root, event.y_root)

    def rename_group(self, old_group_path):
        import tkinter.simpledialog as sd
        new_name = sd.askstring("Rename Group", f"Enter new path/name for group '{old_group_path}':", initialvalue=old_group_path, parent=self.root)
        if not new_name or new_name == old_group_path: return
        
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("UPDATE devices SET prtg_group = ? WHERE prtg_group = ?", (new_name, old_group_path))
            cursor.execute("UPDATE custom_groups SET group_path = ? WHERE group_path = ?", (new_name, old_group_path))

            
            old_prefix = old_group_path + "/"
            new_prefix = new_name + "/"
            
            cursor.execute("SELECT ip, prtg_group FROM devices WHERE prtg_group LIKE ?", (old_prefix + '%',))
            for ip, grp in cursor.fetchall():
                new_grp = new_prefix + grp[len(old_prefix):]
                cursor.execute("UPDATE devices SET prtg_group = ? WHERE ip = ?", (new_grp, ip))
                
            conn.commit()
            conn.close()
            self.load_devices()
            self.log(f"[SUCCESS] Renamed group '{old_group_path}' to '{new_name}'\n")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to rename group: {e}")

    def remove_group(self, group_path):
        confirm = messagebox.askyesno("Confirm", f"Are you sure you want to unassign all devices in the group '{group_path}' and its subgroups?\nThis will NOT delete the devices.", parent=self.root)
        if not confirm: return
        
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("UPDATE devices SET prtg_group = '' WHERE prtg_group = ? OR prtg_group LIKE ?", (group_path, group_path + "/%"))
            cursor.execute("DELETE FROM custom_groups WHERE group_path = ? OR group_path LIKE ?", (group_path, group_path + "/%"))

            
            conn.commit()
            conn.close()
            self.load_devices()
            self.log(f"[SUCCESS] Removed group '{group_path}' and unassigned its devices\n")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to remove group: {e}")




    def select_all_devices(self, event):
        items_to_select = []
        for item in self.device_listbox.get_children():
            self._gather_devices(item, items_to_select)
        if items_to_select:
            self.device_listbox.selection_set(items_to_select)
        return "break"
        
    def _gather_devices(self, item, target_list):
        if item.startswith("dev_"):
            target_list.append(item)
        for child in self.device_listbox.get_children(item):
            self._gather_devices(child, target_list)
            
    def create_group(self, parent_group=""):
        import tkinter.simpledialog as sd
        prompt = f"Enter new group name (Sub-group of '{parent_group}'):" if parent_group else "Enter new group path/name:"
        new_name = sd.askstring("Create Group", prompt, parent=self.root)
        if not new_name: return
        
        full_path = f"{parent_group}/{new_name}" if parent_group else new_name
        
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("INSERT OR IGNORE INTO custom_groups (group_path) VALUES (?)", (full_path,))
            conn.commit()
            conn.close()
            self.load_devices()
            self.log(f"[SUCCESS] Created empty group '{full_path}'\n")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to create group: {e}")

    def on_treeview_drag_start(self, event):
        self._drag_start_x = event.x
        self._drag_start_y = event.y
        self._is_dragging = False
        item = self.device_listbox.identify_row(event.y)
        if item:
            self._dragged_items = self.device_listbox.selection()
            if item not in self._dragged_items:
                self._dragged_items = (item,)
        else:
            self._dragged_items = None

    def on_treeview_drag_motion(self, event):
        # Mark as a real drag only after moving 5+ pixels
        if hasattr(self, '_drag_start_x'):
            dx = abs(event.x - self._drag_start_x)
            dy = abs(event.y - self._drag_start_y)
            if dx > 5 or dy > 5:
                self._is_dragging = True

    def on_treeview_drag_release(self, event):
        # Only run drop logic if user actually dragged (not just clicked)
        if not getattr(self, '_is_dragging', False):
            self._dragged_items = None
            self._is_dragging = False
            return
        self._is_dragging = False
        if not hasattr(self, '_dragged_items') or not self._dragged_items:
            return
            
        target_item = self.device_listbox.identify_row(event.y)
        
        # Determine target group path
        target_group = ""
        if target_item:
            if target_item.startswith("dev_"):
                # Dropped on a device, get its parent group
                target_group = self.device_listbox.parent(target_item)
            else:
                # Dropped on a folder
                target_group = target_item
                
        # We only support moving devices for now
        devices_to_move = [i for i in self._dragged_items if i.startswith("dev_")]
        if not devices_to_move:
            self._dragged_items = None
            return
            
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            for dev_id in devices_to_move:
                vals = self.device_listbox.item(dev_id, 'values')
                ip = vals[0]
                cursor.execute("UPDATE devices SET prtg_group = ? WHERE scan_name = ? AND ip = ?", (target_group, "Current List", ip))
            conn.commit()
            conn.close()
            self.load_devices()
            self.log(f"[SUCCESS] Moved {len(devices_to_move)} device(s) to group '{target_group if target_group else 'Unassigned'}'\n")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to move devices: {e}")
            
        self._dragged_items = None



class NetworkMindEngine:
    def __init__(self, db_path=None, scan_name="Current List"):
        if db_path is None:
            db_path = get_base_path("switch_data.db")
        self.db_path = db_path
        self.scan_name = scan_name
        self.devices = []
        self.interfaces = []
        self.vlans = []
        self.trunks = []
        self.ospf_interfaces = []
        self.ospf_neighbors = []
        self.arp = []
        self.routes = []
        self.backups = {}
        self.load_data()

    def load_data(self):
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT ip, host FROM devices WHERE scan_name=?", (self.scan_name,))
            self.devices = cursor.fetchall()
            cursor.execute("SELECT ip, name, ip_addr, netmask, vlanid FROM interfaces WHERE scan_name=?", (self.scan_name,))
            self.interfaces = cursor.fetchall()
            cursor.execute("SELECT ip, vlanid, description FROM vlans WHERE scan_name=?", (self.scan_name,))
            self.vlans = cursor.fetchall()
            cursor.execute("SELECT ip, name, allowed_vlans, active_ports, blocked_ports, stp_state FROM trunks WHERE scan_name=?", (self.scan_name,))
            self.trunks = cursor.fetchall()
            cursor.execute("SELECT ip, name, ip_addr, cost, state, type, neighbors FROM ospf_interfaces WHERE scan_name=?", (self.scan_name,))
            self.ospf_interfaces = cursor.fetchall()
            cursor.execute("SELECT ip, neigh_id, priority, state, up_time, dead_time, address, local_interface FROM ospf_neighbors WHERE scan_name=?", (self.scan_name,))
            self.ospf_neighbors = cursor.fetchall()
            cursor.execute("SELECT ip, arp_ip, mac, interface FROM arp WHERE scan_name=?", (self.scan_name,))
            self.arp = cursor.fetchall()
            cursor.execute("SELECT ip, code, destination, gateway, interface FROM routes WHERE scan_name=?", (self.scan_name,))
            self.routes = cursor.fetchall()
            
            try:
                cursor.execute("SELECT host, ip, x, y FROM topology_nodes WHERE scan_name=?", (self.scan_name,))
                self.topology_nodes = cursor.fetchall()
            except sqlite3.OperationalError:
                self.topology_nodes = []
                
            try:
                cursor.execute("SELECT link_id, node1, node2, description FROM topology_links WHERE scan_name=?", (self.scan_name,))
                self.topology_links = cursor.fetchall()
            except sqlite3.OperationalError:
                self.topology_links = []
                
            try:
                cursor.execute("SELECT ip, config FROM device_backups WHERE scan_name=?", (self.scan_name,))
                self.backups = {r[0]: r[1] for r in cursor.fetchall()}
            except sqlite3.OperationalError:
                self.backups = {}
                
            conn.close()
        except Exception as e:
            print(f"Error loading database in NetworkMindEngine: {e}")

    def ip_to_host(self, ip):
        for dip, dhost in self.devices:
            if dip == ip:
                return dhost
        return ip

    def host_to_ip(self, host):
        host_clean = host.strip().lower()
        for dip, dhost in self.devices:
            if dhost.strip().lower() == host_clean or dip == host:
                return dip
        return None

    def get_loopback_ip_of_switch(self, switch_ip):
        for ip, name, ip_addr, netmask, vlanid in self.interfaces:
            if ip == switch_ip and "loopback" in name.lower():
                if ip_addr and ip_addr != "0.0.0.0":
                    return ip_addr
        return None

    def troubleshoot_path_stop(self, curr_sw, dst_mgmt):
        report = ""
        sw_name = self.ip_to_host(curr_sw)
        
        # 1. Check OSPF status on this switch
        ospf_ints = [oi for oi in self.ospf_interfaces if oi[0] == curr_sw]
        if not ospf_ints:
            report += f"- **[OSPF Down]**: OSPF is not enabled or has no active interfaces configured on `{sw_name}`.\n"
        
        suboptimal_neighbors = []
        for ip, neigh_id, priority, state, up_time, dead_time, address, local_interface in self.ospf_neighbors:
            if ip == curr_sw:
                if state.upper() not in ("FULL", "2-WAY", "FULL/DR", "FULL/BDR", "FULL/OTHER"):
                    suboptimal_neighbors.append((neigh_id, address, state, local_interface))
        
        if suboptimal_neighbors:
            report += f"- **[OSPF Adjacency Issues]**: `{sw_name}` has suboptimal OSPF neighbor state(s):\n"
            for neigh_id, addr, state, local_intf in suboptimal_neighbors:
                neigh_host = self.ip_to_host(self.host_to_ip(neigh_id)) or neigh_id
                state_desc = ""
                if "exstart" in state.lower():
                    state_desc = " (potential MTU size mismatch or packet drop on exchange)"
                elif "exchange" in state.lower() or "loading" in state.lower():
                    state_desc = " (database descriptor synchronization is stuck)"
                elif "down" in state.lower() or "init" in state.lower():
                    state_desc = " (no OSPF hellos received or uni-directional link issue)"
                
                report += f"  • Neighbor `{neigh_host}` ({addr}) on `{local_intf}` is in state **{state}**{state_desc}.\n"

        # 2. Check STP operational states on this switch
        blocked_trunks = []
        for ip, name, allowed_vlans, active_ports, blocked_ports, stp_state in self.trunks:
            if ip == curr_sw:
                if "discarding" in stp_state.lower() or "blocking" in stp_state.lower():
                    blocked_trunks.append((name, stp_state))
                    
        if blocked_trunks:
            report += f"- **[STP Blocking Link]**: `{sw_name}` has blocked/non-forwarding trunk(s):\n"
            for name, stp_state in blocked_trunks:
                report += f"  • Trunk `{name}` is in state **{stp_state}** (blocking transit traffic).\n"

        # 3. Check allowed VLAN mismatches on trunks from this switch
        mismatched_trunks = []
        for i, (ip1, name1, allowed1, active1, blocked1, stp1) in enumerate(self.trunks):
            if ip1 != curr_sw:
                continue
            host1 = self.ip_to_host(ip1).lower()
            for j, (ip2, name2, allowed2, active2, blocked2, stp2) in enumerate(self.trunks):
                if ip1 == ip2:
                    continue
                host2 = self.ip_to_host(ip2).lower()
                if (host2 in name1.lower() or name1.lower() in host2) and (host1 in name2.lower() or name2.lower() in host1):
                    set1 = set([v.strip() for v in allowed1.split(",") if v.strip()])
                    set2 = set([v.strip() for v in allowed2.split(",") if v.strip()])
                    if set1 != set2:
                        diff1 = set1 - set2
                        diff2 = set2 - set1
                        mismatched_trunks.append((name1, self.ip_to_host(ip2), name2, diff1, diff2))
                        
        if mismatched_trunks:
            report += f"- **[VLAN Trunk Mismatch]**: Allowed VLAN tags mismatch on connection links:\n"
            for name1, peer_host, name2, diff1, diff2 in mismatched_trunks:
                mismatch_desc = []
                if diff1:
                    mismatch_desc.append(f"`{sw_name}` allows {list(diff1)} but `{peer_host}` does not")
                if diff2:
                    mismatch_desc.append(f"`{peer_host}` allows {list(diff2)} but `{sw_name}` does not")
                report += f"  • Trunk `{name1}` linked to peer `{peer_host}` ({name2}): " + " | ".join(mismatch_desc) + "\n"

        # 4. Check general route connectivity
        sw_routes = [r for r in self.routes if r[0] == curr_sw]
        if not sw_routes:
            report += f"- **[Routing Table Empty]**: No active IP routes are installed on `{sw_name}`.\n"
            
        if not report:
            report = f"- No obvious L2 (STP/VLAN) or L3 (OSPF Adjacency) issues found on `{sw_name}`. The failure to route to gateway or destination might be due to a missing default route or static route path configuration."
            
        return report

    def get_interface_owner(self, target_ip):
        for ip, name, ip_addr, netmask, vlanid in self.interfaces:
            if ip_addr == target_ip:
                return ip, name
        return None, None

    def run_full_audit(self):
        issues = []
        subnet_groups = {}
        for ip, name, ip_addr, netmask, vlanid in self.interfaces:
            if not ip_addr or not netmask or ip_addr == "0.0.0.0":
                continue
            try:
                iface = ipaddress.IPv4Interface(f"{ip_addr}/{netmask}")
                net = iface.network
                subnet_groups.setdefault(net, []).append((ip, name, ip_addr, netmask))
            except Exception:
                continue

        ip_locations = {}
        for ip, name, ip_addr, netmask, vlanid in self.interfaces:
            if ip_addr and ip_addr != "0.0.0.0":
                ip_locations.setdefault(ip_addr, []).append((ip, name))
        
        for ip_addr, locs in ip_locations.items():
            if len(locs) > 1:
                sw_list = ", ".join([f"{self.ip_to_host(ip)} ({name})" for ip, name in locs])
                issues.append({
                    "severity": "CRITICAL",
                    "category": "IP Conflict",
                    "description": f"Duplicate IP address {ip_addr} configured on: {sw_list}"
                })

        for net, nodes in subnet_groups.items():
            masks = set([node[3] for node in nodes])
            if len(masks) > 1:
                details = ", ".join([f"{self.ip_to_host(ip)} ({name}): {mask}" for ip, name, _, mask in nodes])
                issues.append({
                    "severity": "WARNING",
                    "category": "Subnet Mismatch",
                    "description": f"Mismatched subnet masks in subnet {net}: {details}"
                })

        for ip, neigh_id, priority, state, up_time, dead_time, address, local_interface in self.ospf_neighbors:
            if state.upper() not in ("FULL", "2-WAY", "FULL/DR", "FULL/BDR", "FULL/OTHER"):
                issues.append({
                    "severity": "WARNING",
                    "category": "OSPF Adjacency",
                    "description": f"OSPF neighbor {neigh_id} ({address}) on switch {self.ip_to_host(ip)} is in suboptimal state '{state}' on interface {local_interface}"
                })

        for ip, name, ip_addr, cost, state, type_, neighbors in self.ospf_interfaces:
            try:
                if int(cost) > 1000:
                    issues.append({
                        "severity": "INFO",
                        "category": "OSPF Cost",
                        "description": f"OSPF interface {name} on switch {self.ip_to_host(ip)} has high path cost: {cost}"
                    })
            except (ValueError, TypeError):
                pass

        for ip, name, allowed_vlans, active_ports, blocked_ports, stp_state in self.trunks:
            if blocked_ports and blocked_ports.strip() != "" and blocked_ports.strip().lower() != "none":
                issues.append({
                    "severity": "WARNING",
                    "category": "STP Blocking",
                    "description": f"Switch {self.ip_to_host(ip)} has STP blocked ports on trunk {name}: {blocked_ports}"
                })
            if "discarding" in stp_state.lower() or "blocking" in stp_state.lower():
                issues.append({
                    "severity": "WARNING",
                    "category": "STP State",
                    "description": f"Trunk {name} on switch {self.ip_to_host(ip)} is in non-forwarding STP state: {stp_state}"
                })

        for i, (ip1, name1, allowed1, active1, blocked1, stp1) in enumerate(self.trunks):
            host1 = self.ip_to_host(ip1).lower()
            for j, (ip2, name2, allowed2, active2, blocked2, stp2) in enumerate(self.trunks):
                if i >= j or ip1 == ip2:
                    continue
                host2 = self.ip_to_host(ip2).lower()
                if (host2 in name1.lower() or name1.lower() in host2) and (host1 in name2.lower() or name2.lower() in host1):
                    set1 = set([v.strip() for v in allowed1.split(",") if v.strip()])
                    set2 = set([v.strip() for v in allowed2.split(",") if v.strip()])
                    if set1 != set2:
                        diff1 = set1 - set2
                        diff2 = set2 - set1
                        mismatch_desc = []
                        if diff1:
                            mismatch_desc.append(f"{self.ip_to_host(ip1)} allows {list(diff1)} but {self.ip_to_host(ip2)} does not")
                        if diff2:
                            mismatch_desc.append(f"{self.ip_to_host(ip2)} allows {list(diff2)} but {self.ip_to_host(ip1)} does not")
                        issues.append({
                            "severity": "CRITICAL",
                            "category": "VLAN Mismatch",
                            "description": f"Allowed VLAN mismatch on trunk link between {self.ip_to_host(ip1)} ({name1}) and {self.ip_to_host(ip2)} ({name2}): " + " | ".join(mismatch_desc)
                        })

        # Configuration Backup Audits
        for ip, host in self.devices:
            config_text = self.backups.get(ip)
            if not config_text:
                issues.append({
                    "severity": "INFO",
                    "category": "Backup Missing",
                    "description": f"No configuration backup exists for switch {host} ({ip}) in scan '{self.scan_name}'."
                })
                continue
                
            # 1. Global STP status check
            if "set stp-status disable" in config_text:
                issues.append({
                    "severity": "CRITICAL",
                    "category": "STP Disabled",
                    "description": f"Spanning Tree Protocol (STP) is disabled globally under 'config switch global' on switch {host} ({ip}). This presents a critical loop vulnerability."
                })
                
            # 2. NTP Check
            ntp_block = re.search(r'config system ntp(.*?)end', config_text, re.DOTALL)
            if ntp_block:
                ntp_content = ntp_block.group(1)
                if "set status enable" not in ntp_content:
                    issues.append({
                        "severity": "WARNING",
                        "category": "NTP Disabled",
                        "description": f"NTP time synchronization is disabled on switch {host} ({ip}) ('set status enable' is missing in NTP config)."
                    })
                elif "set ntpserver" not in ntp_content and "edit " not in ntp_content:
                    issues.append({
                        "severity": "WARNING",
                        "category": "NTP Config",
                        "description": f"NTP is enabled but no NTP servers are configured on switch {host} ({ip})."
                    })
            else:
                issues.append({
                    "severity": "WARNING",
                    "category": "NTP Disabled",
                    "description": f"NTP configuration is completely missing on switch {host} ({ip})."
                })

            # 3. DNS Check
            dns_block = re.search(r'config system dns(.*?)end', config_text, re.DOTALL)
            if dns_block:
                dns_content = dns_block.group(1)
                if "set primary" not in dns_content:
                    issues.append({
                        "severity": "INFO",
                        "category": "DNS Config",
                        "description": f"No primary DNS server is configured on switch {host} ({ip})."
                    })
            else:
                issues.append({
                    "severity": "INFO",
                    "category": "DNS Config",
                    "description": f"DNS configuration is missing on switch {host} ({ip})."
                })

        # Check for L2 and L3 loops
        try:
            issues.extend(self.check_layer2_loops())
            issues.extend(self.check_layer3_loops())
        except Exception as e:
            print(f"Failed to check loops: {e}")

        return issues

    def check_layer2_loops(self):
        import networkx as nx
        G = nx.Graph()
        
        # Add all switches as nodes
        for ip, host in self.devices:
            G.add_node(host)
            
        # Parse trunks to find peer links and add them as edges
        for i, (ip1, name1, allowed1, active1, blocked1, stp1) in enumerate(self.trunks):
            host1 = self.ip_to_host(ip1)
            for j, (ip2, name2, allowed2, active2, blocked2, stp2) in enumerate(self.trunks):
                if i >= j or ip1 == ip2:
                    continue
                host2 = self.ip_to_host(ip2)
                # Match trunk links by hostname cross-references in their names
                if (host2.lower() in name1.lower() or name1.lower() in host2.lower()) and \
                   (host1.lower() in name2.lower() or name2.lower() in host1.lower()):
                    G.add_edge(host1, host2, trunks={
                        host1: (name1, stp1, blocked1),
                        host2: (name2, stp2, blocked2)
                    })

        # Find cycles (loops) in the graph
        try:
            cycles = nx.cycle_basis(G)
        except Exception:
            return []
            
        loop_reports = []
        for cycle in cycles:
            is_active_loop = True
            blocked_ports_detail = []
            
            # Check edges in the cycle to see if Spanning Tree blocked any path
            for k in range(len(cycle)):
                u = cycle[k]
                v = cycle[(k + 1) % len(cycle)]
                edge_data = G.get_edge_data(u, v)
                if edge_data and "trunks" in edge_data:
                    for node, (trunk_name, stp_state, blocked) in edge_data["trunks"].items():
                        if "discarding" in stp_state.lower() or "blocking" in stp_state.lower() or \
                           (blocked and blocked.strip() != "" and blocked.strip().lower() != "none"):
                            is_active_loop = False
                            blocked_ports_detail.append(f"{node} ({trunk_name}: {stp_state or 'blocked'})")
            
            cycle_path = " -> ".join(cycle) + " -> " + cycle[0]
            if is_active_loop:
                loop_reports.append({
                    "severity": "CRITICAL",
                    "category": "L2 Loop Detect",
                    "description": f"Active L2 Loop! Circular physical path: {cycle_path}. No STP blocking port is active, risk of Broadcast Storm."
                })
            else:
                loop_reports.append({
                    "severity": "INFO",
                    "category": "STP Loop Prevent",
                    "description": f"Loop path prevented by STP: {cycle_path}. Blocked ports: {', '.join(blocked_ports_detail) if blocked_ports_detail else 'None'}."
                })
                
        return loop_reports

    def check_layer3_loops(self):
        import networkx as nx
        import ipaddress
        loop_reports = []
        
        # Check loops per destination prefix present in OSPF/routing tables
        subnets = set()
        for ip, code, dest, gateway, interface in self.routes:
            if dest and dest.lower() != "destination" and dest != "0.0.0.0" and dest != "default":
                subnets.add(dest)
                
        for subnet in subnets:
            dg = nx.DiGraph()
            
            for sw_ip, host in self.devices:
                sw_routes = [r for r in self.routes if r[0] == sw_ip]
                best_route = None
                best_len = -1
                
                for ip, code, dest, gateway, interface in sw_routes:
                    try:
                        if "/" in dest:
                            net = ipaddress.IPv4Network(dest, strict=False)
                        else:
                            net = ipaddress.IPv4Network(f"{dest}/32")
                            
                        target_net = ipaddress.IPv4Network(subnet, strict=False)
                        if target_net.network_address in net:
                            if net.prefixlen > best_len:
                                best_len = net.prefixlen
                                best_route = (gateway, interface)
                    except Exception:
                        continue
                        
                if best_route:
                    gateway, interface = best_route
                    if gateway and gateway != "0.0.0.0":
                        next_sw, _ = self.get_interface_owner(gateway)
                        if next_sw:
                            dg.add_edge(self.ip_to_host(sw_ip), self.ip_to_host(next_sw))
                            
            try:
                cycles = list(nx.simple_cycles(dg))
                for cycle in cycles:
                    cycle_path = " -> ".join(cycle) + " -> " + cycle[0]
                    loop_reports.append({
                        "severity": "CRITICAL",
                        "category": "L3 Loop Detect",
                        "description": f"L3 routing loop for subnet {subnet}! Path: {cycle_path}."
                    })
            except Exception:
                continue
                
        return loop_reports

    def trace_route_path(self, src_host_or_ip, dst_host_or_ip):
        src_mgmt = self.host_to_ip(src_host_or_ip) or src_host_or_ip
        dst_mgmt = self.host_to_ip(dst_host_or_ip) or dst_host_or_ip
        
        src_loopback = self.get_loopback_ip_of_switch(src_mgmt)
        dst_loopback = self.get_loopback_ip_of_switch(dst_mgmt)
        
        src_ip = src_loopback or src_mgmt
        dst_ip = dst_loopback or dst_mgmt
        
        try:
            ipaddress.IPv4Address(src_ip)
            ipaddress.IPv4Address(dst_ip)
        except Exception:
            return {"error": "Invalid source or destination IP / Hostname."}
 
        start_sw = None
        start_iface = None
        for ip, name, ip_addr, netmask, vlanid in self.interfaces:
            if not ip_addr or not netmask:
                continue
            try:
                iface = ipaddress.IPv4Interface(f"{ip_addr}/{netmask}")
                if ipaddress.IPv4Address(src_ip) in iface.network:
                    start_sw = ip
                    start_iface = name
                    break
            except Exception:
                continue
        
        if not start_sw:
            if src_mgmt in [d[0] for d in self.devices]:
                start_sw = src_mgmt
            elif src_ip in [d[0] for d in self.devices]:
                start_sw = src_ip
            else:
                return {"error": f"Cannot determine starting switch for source IP {src_ip}."}
 
        path = []
        curr_sw = start_sw
        last_valid_sw = start_sw
        visited = set()
        hops_count = 0
        max_hops = 15
        
        while curr_sw and hops_count < max_hops:
            sw_name = self.ip_to_host(curr_sw)
            if curr_sw in visited:
                path.append({"switch": sw_name, "ip": curr_sw, "interface": "LOOP DETECTED", "action": "Routing loop detected, tracing aborted."})
                break
            visited.add(curr_sw)
            hops_count += 1
            last_valid_sw = curr_sw
            
            connected_iface = None
            for ip, name, ip_addr, netmask, vlanid in self.interfaces:
                if ip == curr_sw and ip_addr and netmask:
                    try:
                        iface = ipaddress.IPv4Interface(f"{ip_addr}/{netmask}")
                        if ipaddress.IPv4Address(dst_ip) in iface.network:
                            connected_iface = name
                            break
                    except Exception:
                        continue
            
            if connected_iface:
                path.append({
                    "switch": sw_name,
                    "ip": curr_sw,
                    "interface": connected_iface,
                    "action": f"Destination directly connected on interface {connected_iface}."
                })
                break
                
            sw_routes = [r for r in self.routes if r[0] == curr_sw]
            best_route = None
            best_len = -1
            
            for ip, code, dest, gateway, interface in sw_routes:
                if not dest or dest.lower() == "destination":
                    continue
                try:
                    if "/" in dest:
                        net = ipaddress.IPv4Network(dest, strict=False)
                    elif dest == "0.0.0.0" or dest == "default":
                        net = ipaddress.IPv4Network("0.0.0.0/0")
                    else:
                        net = ipaddress.IPv4Network(f"{dest}/32")
                        
                    if ipaddress.IPv4Address(dst_ip) in net:
                        if net.prefixlen > best_len:
                            best_len = net.prefixlen
                            best_route = (code, dest, gateway, interface)
                except Exception:
                    continue
            
            if not best_route:
                path.append({
                    "switch": sw_name,
                    "ip": curr_sw,
                    "interface": "None",
                    "action": "No route to destination. Trace packet dropped."
                })
                break
                
            code, dest, gateway, interface = best_route
            route_desc = f"Matched route {dest} via {gateway or 'Direct'} [{code}]"
            
            if not gateway or gateway == "0.0.0.0":
                next_sw = None
                for ip, arp_ip, mac, arp_iface in self.arp:
                    if ip == curr_sw and arp_ip == dst_ip:
                        pass
                
                for ip, neigh_id, priority, state, up_time, dead_time, address, local_interface in self.ospf_neighbors:
                    if ip == curr_sw and address == dst_ip:
                        next_sw = self.host_to_ip(neigh_id) or address
                        break
                
                if next_sw:
                    path.append({
                        "switch": sw_name,
                        "ip": curr_sw,
                        "interface": interface,
                        "action": f"{route_desc}. Advancing to neighbor {self.ip_to_host(next_sw)}."
                    })
                    curr_sw = next_sw
                else:
                    path.append({
                        "switch": sw_name,
                        "ip": curr_sw,
                        "interface": interface,
                        "action": f"{route_desc}. Directly connected interface link, final destination owner is un-queried."
                    })
                    break
            else:
                next_sw, next_iface = self.get_interface_owner(gateway)
                if next_sw:
                    path.append({
                        "switch": sw_name,
                        "ip": curr_sw,
                        "interface": interface,
                        "action": f"{route_desc}. Next Hop Gateway {gateway} is on {self.ip_to_host(next_sw)} ({next_iface})."
                    })
                    curr_sw = next_sw
                else:
                    for ip, neigh_id, priority, state, up_time, dead_time, address, local_interface in self.ospf_neighbors:
                        if ip == curr_sw and address == gateway:
                            next_sw = self.host_to_ip(neigh_id) or address
                            break
                    
                    if next_sw:
                        path.append({
                            "switch": sw_name,
                            "ip": curr_sw,
                            "interface": interface,
                            "action": f"{route_desc}. Next Hop Gateway {gateway} matches OSPF Neighbor {self.ip_to_host(next_sw)}."
                        })
                        curr_sw = next_sw
                    else:
                        path.append({
                            "switch": sw_name,
                            "ip": curr_sw,
                            "interface": interface,
                            "action": f"{route_desc}. Gateway IP {gateway} cannot be matched to any switch interface."
                        })
                        break
        
        if hops_count >= max_hops:
            path.append({"switch": "TRUNCATED", "ip": "", "interface": "", "action": "Maximum hop count reached."})
            
        # Determine if destination was reached
        reached = (last_valid_sw == dst_mgmt)
        if not reached and path:
            troubleshoot_msg = self.troubleshoot_path_stop(last_valid_sw, dst_mgmt)
            return {"path": path, "troubleshoot": troubleshoot_msg}
            
        return {"path": path}

    def process_natural_query(self, query):
        # Configuration Backup Check
        config_req_match = re.search(r'(?:show|get|display|view|print)\s+(?:config|configuration|backup)\s+(?:of|for)?\s*(\S+)', query, re.IGNORECASE)
        if config_req_match:
            target = config_req_match.group(1).strip()
            target_ip = self.host_to_ip(target) or target
            config_text = self.backups.get(target_ip)
            if config_text:
                sw_name = self.ip_to_host(target_ip)
                lines = config_text.splitlines()
                if len(lines) > 200:
                    truncated_config = "\n".join(lines[:200]) + f"\n\n... [Configuration truncated, total {len(lines)} lines. Use 'Extract Backup' to download the full file] ..."
                else:
                    truncated_config = config_text
                return f"[OK] **Configuration Backup for {sw_name} ({target_ip})**:\n\n```\n{truncated_config}\n```"
            else:
                return f"[WARNING] No configuration backup found for `{target}` in scan `{self.scan_name}`. Please perform a DB sync first."

        mac_match = re.search(r'(?:search|find|locate|where\s+is)\s+mac\s+([0-9a-fA-F\:\.\-\s]+)', query, re.IGNORECASE)
        if mac_match:
            mac_str = mac_match.group(1).strip()
            return self.process_mac_search_query(mac_str)

        # Fallback: Detect raw MAC address pattern (colon, dash, dot, or flat format) anywhere in the query
        mac_pattern = r'\b((?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}|[0-9a-fA-F]{4}\.[0-9a-fA-F]{4}\.[0-9a-fA-F]{4}|\b[0-9a-fA-F]{12}\b)'
        mac_raw_match = re.search(mac_pattern, query, re.IGNORECASE)
        if mac_raw_match:
            mac_str = mac_raw_match.group(1).strip()
            return self.process_mac_search_query(mac_str)

        import os
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            try:
                if os.path.exists(get_base_path(".env")):
                    with open(get_base_path(".env"), "r") as env_f:
                        for line in env_f:
                            if line.strip().startswith("GEMINI_API_KEY="):
                                api_key = line.split("=", 1)[1].strip().strip('"').strip("'")
                                break
            except Exception:
                pass

        if api_key:
            try:
                import google.generativeai as genai
                genai.configure(api_key=api_key)
                model = genai.GenerativeModel('gemini-2.5-flash')
                
                # Assemble network topology & configurations context for the LLM
                context = (
                    "You are a professional Network Troubleshooting Agent called 'Network Mind Agent'.\n"
                    "Your goal is to help check the network configurations and troubleshoot any issues.\n\n"
                )
                
                # Check if we have topology map data
                topo_nodes = getattr(self, "topology_nodes", [])
                topo_links = getattr(self, "topology_links", [])
                if topo_nodes or topo_links:
                    context += "Here is the user-defined visual topology map for this network scan:\n"
                    context += "- Switch Nodes on Map:\n"
                    for node in topo_nodes:
                        context += f"  • {node[0]} ({node[1]}) at screen coordinates (X={node[2]:.1f}, Y={node[3]:.1f})\n"
                    context += "- Connection Links drawn on Map (including parallel/redundant links):\n"
                    for link in topo_links:
                        context += f"  • {link[1]} connected to {link[2]} (Description/Trunk: '{link[3]}')\n"
                    context += "\n"
                    
                context += (
                    "Here is the database configuration scan details of the network (20 switches):\n"
                    f"- Devices: {self.devices}\n"
                    f"- L3 Interfaces: {self.interfaces}\n"
                    f"- L2 Trunks/STP links: {self.trunks}\n"
                    f"- OSPF Adjacency States: {self.ospf_neighbors}\n"
                    f"- Routing Table Paths: {self.routes}\n\n"
                )
                
                anomalies = self.run_full_audit()
                context += "Here is the list of detected configuration anomalies:\n"
                for idx, anomaly in enumerate(anomalies):
                    context += f"{idx+1}. [{anomaly['severity']}] {anomaly['category']}: {anomaly['description']}\n"
                context += "\n"
                
                context += (
                    "Respond to the user's question or request. Analyze the data if requested, explain where faults "
                    "or suboptimal settings are, and provide standard FortiSwitch CLI commands to fix them if possible.\n"
                    "Always prefix headings or alerts using [CRITICAL], [WARNING], [OK], [INFO] tags in the text where relevant "
                    "so they can be colorized in the UI chat window.\n"
                    "Keep your answer concise and structured.\n\n"
                    f"User Request: {query}\n"
                )
                
                response = model.generate_content(context)
                return response.text
            except Exception as e:
                print(f"Gemini agent generation failed, falling back to local rule engine: {e}")

        q = query.strip().lower()
        
        if any(kw in q for kw in ["health", "check network", "diagnose network", "audit", "run check"]):
            issues = self.run_full_audit()
            if not issues:
                return "[OK] **Network Mind Diagnostics Complete**: No critical errors or configuration anomalies detected. Your OSPF routing, STP states, and VLAN configurations are healthy!"
            
            res = "[Mind] **Network Mind - Full Network Diagnostics Report**\n"
            res += f"Analyzed scan: `{self.scan_name}`. Found **{len(issues)}** config issues.\n\n"
            
            criticals = [i for i in issues if i["severity"] == "CRITICAL"]
            warnings = [i for i in issues if i["severity"] == "WARNING"]
            infos = [i for i in issues if i["severity"] == "INFO"]
            
            if criticals:
                res += "### [CRITICAL] Critical Issues\n"
                for i in criticals:
                    res += f"- **[{i['category']}]** {i['description']}\n"
                res += "\n"
                
            if warnings:
                res += "### [WARNING] Warnings\n"
                for i in warnings:
                    res += f"- **[{i['category']}]** {i['description']}\n"
                res += "\n"
                
            if infos:
                res += "### [INFO] Optimizations / Info\n"
                for i in infos:
                    res += f"- **[{i['category']}]** {i['description']}\n"
                    
            return res

        if "loop" in q:
            l2_loops = self.check_layer2_loops()
            l3_loops = self.check_layer3_loops()
            issues = l2_loops + l3_loops
            if not issues:
                return "[OK] **Loop Audit Complete**: No active Layer 2 physical loops or Layer 3 OSPF routing loops detected in this configuration database scan."
            
            res = "[Loop Audit] **Detected Loop Inconsistencies Report**\n\n"
            for i in l2_loops:
                emoji = "[CRITICAL]" if i["severity"] == "CRITICAL" else "[INFO]"
                res += f"{emoji} **{i['category']}**: {i['description']}\n"
            for i in l3_loops:
                emoji = "[CRITICAL]" if i["severity"] == "CRITICAL" else "[INFO]"
                res += f"{emoji} **{i['category']}**: {i['description']}\n"
            return res

        path_match = re.search(r"(?:path|trace|route)\s+(?:from\s+)?(\S+)\s+(?:to\s+)?(\S+)", q)
        if path_match:
            src = path_match.group(1)
            dst = path_match.group(2)
            
            orig_match = re.search(r"(?:path|trace|route)\s+(?:from\s+)?(\S+)\s+(?:to\s+)?(\S+)", query, re.IGNORECASE)
            if orig_match:
                src = orig_match.group(1)
                dst = orig_match.group(2)
                
            trace = self.trace_route_path(src, dst)
            if "error" in trace:
                return f"[FAIL] **Error tracing path**: {trace['error']}"
                
            res = f"[PATH] **Network Mind Path Trace**: From `{src}` to `{dst}`\n\n"
            res += f"Here is the simulated hop-by-hop route based on routing and adjacency tables:\n\n"
            
            for idx, hop in enumerate(trace["path"]):
                emoji = "[FINAL]" if idx == len(trace["path"]) - 1 else "-->"
                res += f"{emoji} **Hop {idx+1}: {hop['switch']}** ({hop['ip'] or 'directly connected'})\n"
                res += f"   - Outgoing Interface: `{hop['interface']}`\n"
                res += f"   - Decision/Action: *{hop['action']}*\n\n"
                
            if "troubleshoot" in trace:
                res += "### [Troubleshooting Report]\n"
                res += trace["troubleshoot"] + "\n"
                
            return res

        if "vlan" in q or "trunk" in q:
            issues = [i for i in self.run_full_audit() if i["category"] in ["VLAN Mismatch", "STP Blocking", "STP State"]]
            if not issues:
                return "[OK] **VLAN & Trunk Audit Complete**: All VLAN configurations and trunk links are clean and matching!"
            res = "[VLAN/Trunk] **VLAN & Trunk Configuration Report**\n\n"
            for i in issues:
                emoji = "[CRITICAL]" if i["severity"] == "CRITICAL" else "[WARNING]"
                res += f"{emoji} **{i['category']}**: {i['description']}\n"
            return res

        if "ospf" in q:
            issues = [i for i in self.run_full_audit() if "OSPF" in i["category"]]
            if not issues:
                return f"[OK] **OSPF Health Check**: All active OSPF neighbor adjacencies are in the FULL state. Interface metrics and costs are stable."
            res = "[OSPF] **OSPF Routing Health Report**\n\n"
            for i in issues:
                emoji = "[WARNING]" if i["severity"] == "WARNING" else "[INFO]"
                res += f"{emoji} **{i['category']}**: {i['description']}\n"
            return res

        if "conflict" in q or "subnet" in q or "ip" in q:
            issues = [i for i in self.run_full_audit() if i["category"] in ["IP Conflict", "Subnet Mismatch"]]
            if not issues:
                return "[OK] **IP & Subnet Audit**: No IP conflicts or subnet mask inconsistencies detected."
            res = "[IP/Subnet] **IP & Subnet Allocation Report**\n\n"
            for i in issues:
                emoji = "[CRITICAL]" if i["severity"] == "CRITICAL" else "[WARNING]"
                res += f"{emoji} **{i['category']}**: {i['description']}\n"
            return res

        return (
            "[HELP] **Welcome to Network Mind!**\n\n"
            "I am your local Network Engineering Assistant. I parse configuration tables dynamically to troubleshoot your environment.\n\n"
            "Here are some examples of what you can ask me:\n"
            "1. [AUDIT] `check network` or `diagnose network` - Runs a complete audit on VLANs, Trunks, OSPF, and Subnets.\n"
            "2. [PATH] `path from SITE-A-CORESW to SITE-B-CORESW` - Traces routing tables and interface gateways hop-by-hop.\n"
            "3. [VLAN/Trunk] `vlan issues` - Lists allowed VLAN mismatches on all trunk links.\n"
            "4. [OSPF] `ospf health` - Shows OSPF neighbors not in FULL state or abnormal costs.\n"
            "5. [IP/Subnet] `subnet conflict` - Checks duplicate IPs or subnet mask overlaps."
        )

    def process_mac_search_query(self, mac_str):
        # Normalize MAC
        hex_chars = "".join(c for c in mac_str.lower() if c in "0123456789abcdef")
        if len(hex_chars) == 12:
            normalized = ":".join(hex_chars[i:i+2] for i in range(0, 12, 2))
        else:
            normalized = mac_str.strip().lower()
            
        res = f"[Mind] **MAC Address Search**: `{mac_str}` (Normalized: `{normalized}`)\n\n"
        
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute(
                "SELECT ip, vlanid, type, port FROM mac_table WHERE scan_name = ? AND mac = ?",
                (self.scan_name, normalized)
            )
            l2_rows = cursor.fetchall()
            
            cursor.execute(
                "SELECT ip, arp_ip, interface FROM arp WHERE scan_name = ? AND mac = ?",
                (self.scan_name, normalized)
            )
            l3_rows = cursor.fetchall()
            
            ip_to_host = {ip: host for ip, host in self.devices}
            conn.close()
            
            if not l2_rows and not l3_rows:
                res += f"[WARNING] MAC address `{normalized}` was not found in the configuration cache for scan `{self.scan_name}`.\n\n"
                res += "You can run a live switch lookup using the **'Locate MAC Address'** button in the sidebar panel."
                return res
                
            if l2_rows:
                res += "### Layer 2 Forwarding Database (MAC Table) Matches:\n"
                for ip, vlan, mtype, port in l2_rows:
                    sw_name = ip_to_host.get(ip, ip)
                    port_type = "Trunk Link" if port.startswith("PO") or "to-" in port.lower() else "Access Port"
                    res += f"- **Switch**: `{sw_name}` | **VLAN**: `{vlan}` | **Port**: `{port}` ({port_type}) | Type: `{mtype}`\n"
                res += "\n"
                
            if l3_rows:
                res += "### Layer 3 IP Address Mapping (ARP Table) Matches:\n"
                for ip, arp_ip, interface in l3_rows:
                    sw_name = ip_to_host.get(ip, ip)
                    res += f"- **Switch**: `{sw_name}` | **IP Address**: `{arp_ip}` | **SVI Interface**: `{interface}`\n"
                    
        except Exception as e:
            res += f"[ERROR] Failed to execute database MAC lookup: {e}"
            
        return res



if __name__ == "__main__":
    enable_dpi_awareness()      # before the window exists, or Windows blurs it
    root = tk.Tk()
    app = FortiSwitchGUI(root)
    root.mainloop()
