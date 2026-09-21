# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas, binaries, hiddenimports = [], [], []
for pkg in ("pysnmp", "pyasn1", "orionsdk", "openpyxl", "networkx"):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hiddenimports += h
hiddenimports += collect_submodules("paramiko")
hiddenimports += collect_submodules("google.generativeai")
hiddenimports += ["pandas", "requests", "urllib3"]

a = Analysis(["fortiswitch_gui.py"], datas=datas, binaries=binaries, hiddenimports=hiddenimports,
             excludes=["matplotlib", "IPython", "jupyter", "notebook", "scipy", "pytest"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="FortiSwitchConsole",
          console=False, upx=False, icon=["fortiswitch_icon.ico"])
