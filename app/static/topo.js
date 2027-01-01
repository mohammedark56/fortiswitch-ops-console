/* ---------- topology: draw.io layout, live links, SFP optics ---------- */
(()=>{const css=`
:root{--dg-bg:#f3f5f8;--dg-grid:#dde2ea;--dg-node:#ffffff;--dg-node-line:#cfd6e0;--dg-text:#141a24;--dg-sub:#5d6878;--dg-chip:#ffffff;--dg-chip-line:#d6dce5;
  --dg-trunk:#0f9f8f;--dg-single:#c98a12;--dg-doc:#8a94a3;--dg-ok:#1a8f4c;--dg-warn:#b7791f;--dg-bad:#d23f3f;--dg-sel:#2f6fde;--dg-ghost:#eef1f5}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--dg-bg:#12151c;--dg-grid:#1e2430;--dg-node:#1a202b;--dg-node-line:#2c3442;--dg-text:#e8ecf2;--dg-sub:#8e99aa;
  --dg-chip:#181d27;--dg-chip-line:#2c3442;--dg-trunk:#3cc8b4;--dg-single:#e5b04a;--dg-doc:#5f6b7c;--dg-ok:#4cc38a;--dg-warn:#e8a849;--dg-bad:#f06a6a;--dg-sel:#6aa1f5;--dg-ghost:#151a22}}
:root[data-theme="dark"]{--dg-bg:#12151c;--dg-grid:#1e2430;--dg-node:#1a202b;--dg-node-line:#2c3442;--dg-text:#e8ecf2;--dg-sub:#8e99aa;
  --dg-chip:#181d27;--dg-chip-line:#2c3442;--dg-trunk:#3cc8b4;--dg-single:#e5b04a;--dg-doc:#5f6b7c;--dg-ok:#4cc38a;--dg-warn:#e8a849;--dg-bad:#f06a6a;--dg-sel:#6aa1f5;--dg-ghost:#151a22}
.topo{display:grid;grid-template-columns:minmax(0,1fr) 360px;gap:16px;align-items:start}
@media(max-width:1100px){.topo{grid-template-columns:1fr}}
.canvas{position:relative;border:1px solid var(--line);border-radius:10px;overflow:hidden;background:var(--dg-bg);display:grid;grid-template-columns:196px minmax(0,1fr)}
.canvas.rail-off{grid-template-columns:42px minmax(0,1fr)}
.stage{position:relative;min-width:0}
.canvas svg{user-select:none;-webkit-user-select:none;display:block;width:100%;height:calc(100vh - 210px);min-height:520px;cursor:grab;touch-action:none;font-family:"Segoe UI Variable Text","Segoe UI",system-ui,sans-serif}
.canvas svg.panning{cursor:grabbing}
.tools{background:var(--panel);border-right:1px solid var(--line);padding:10px 10px 12px;display:flex;flex-direction:column;gap:14px;overflow:auto;height:calc(100vh - 210px);min-height:520px;box-sizing:border-box}
.tl-hd{display:flex;align-items:center;justify-content:space-between;font-size:12.5px;font-weight:600}
.tl-hd button{width:26px;height:26px;padding:0;border:1px solid var(--line);border-radius:7px;background:var(--panel2);color:var(--muted);cursor:pointer;font-size:15px;line-height:1;transition:transform .16s ease-out}
.tl-hd button:active{transform:scale(.94)}
.canvas.rail-off .tools{padding:10px 7px}.canvas.rail-off .tl-body,.canvas.rail-off .tl-hd span{display:none}.canvas.rail-off .tl-hd button{transform:rotate(180deg)}
.tl-body{display:flex;flex-direction:column;gap:16px}
.tools h4{font-size:10.5px;text-transform:uppercase;letter-spacing:.07em;color:var(--muted);margin:0 0 6px;font-weight:600}
.tools label.tg{display:flex;gap:8px;align-items:center;padding:5px 6px;margin:0 -6px;border-radius:6px;font-size:13px;color:var(--text);cursor:pointer}
.tools label.tg input{margin:0;accent-color:var(--accent)}
@media (hover:hover) and (pointer:fine){.tools label.tg:hover{background:var(--panel2)}}
.tools .rg{display:grid;grid-template-columns:1fr auto;gap:2px 8px;font-size:12.5px;color:var(--muted);margin-top:8px}
.tools .rg output{font-variant-numeric:tabular-nums;color:var(--text);font-size:12px}
.tools .rg input{grid-column:1/-1;width:100%;accent-color:var(--accent);margin:2px 0 0;padding:0;border:0;background:none}
.tl-btns{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin-top:10px}
.tools .tl-btns button{background:var(--panel2);border:1px solid var(--line);border-radius:8px;padding:6px 4px;font-size:12.5px;color:var(--text);cursor:pointer;transition:transform .16s ease-out}
.tools .tl-btns button:active{transform:scale(.97)}
.zoomhint{position:absolute;right:12px;bottom:10px;font-size:12px;color:var(--dg-sub);background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:4px 8px}
/* VLAN path: switches and trunks that carry one VLAN stay lit, the rest of the map steps back */
:root{--dg-vl:#c2367f}@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--dg-vl:#f06bb4}}:root[data-theme="dark"]{--dg-vl:#f06bb4}
.vlan-mode .edge.v-none,.vlan-mode .edge.doc{opacity:.1}.vlan-mode .lab.v-none,.vlan-mode .lab.doc{display:none}
.vlan-mode .node.v-off{opacity:.28}.vlan-mode .edge .e-alarm,.vlan-mode .edge .e-flow,.vlan-mode .edge .e-vmis{display:none}
.vlan-mode .edge.v-carry .e-line{stroke:var(--dg-vl);stroke-width:10}
.vlan-mode .edge.v-blk .e-line,.vlan-mode .edge.v-half .e-line,.vlan-mode .edge.v-down .e-line{stroke-width:8}.vlan-mode .e-vflow{stroke-width:3.4;stroke-dasharray:2 16}
.vlan-mode .edge.v-blk .e-line{stroke:var(--dg-warn);stroke-dasharray:7 5}
.vlan-mode .edge.v-half .e-line{stroke:var(--dg-bad);stroke-dasharray:3 4}.vlan-mode .edge.v-down .e-line{stroke:var(--dg-bad);stroke-opacity:.6;stroke-dasharray:1 5;stroke-linecap:round}
.vlan-mode .node.v-on .n-box{stroke:var(--dg-vl);stroke-width:2.4}.vlan-mode .node.v-iso .n-box{stroke:var(--dg-warn);stroke-dasharray:5 3}
.e-vflow{fill:none;stroke:#fff;stroke-opacity:.9;stroke-width:1.5;stroke-linecap:round;stroke-dasharray:1.5 13;pointer-events:none}
@media (prefers-reduced-motion:no-preference){.e-vflow{animation:vflow 1.1s linear infinite}}@keyframes vflow{to{stroke-dashoffset:-14.5}}@keyframes vflow2{to{stroke-dashoffset:-18}}.vlan-mode .e-vflow{animation-name:vflow2}
.vlbar{position:absolute;left:50%;top:12px;transform:translateX(-50%);display:flex;align-items:center;gap:10px;max-width:calc(100% - 24px);
  background:var(--panel);border:1px solid var(--line);border-left:4px solid var(--dg-vl);border-radius:10px;padding:7px 8px 7px 12px;font-size:13px;box-shadow:0 6px 20px rgba(0,0,0,.18)}
.vlbar[hidden]{display:none}.vlbar b{font-size:14px;white-space:nowrap}.vlbar span{color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.vlbar button{padding:3px 9px;font-size:12px}
.tools #oVlan{width:100%;background:var(--panel2);border:1px solid var(--line);border-radius:8px;padding:6px 8px;font-size:12.5px;color:var(--text);box-sizing:border-box}
.vstat{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin:4px 0 10px}.vstat div{border:1px solid var(--line);border-radius:8px;padding:6px 8px;display:grid}
.vstat b{font-size:18px}.vstat span{font-size:11px;color:var(--muted)}
.vnote{border:1px solid var(--line);border-left:3px solid var(--dg-warn);border-radius:8px;padding:8px 10px;font-size:12.5px;margin:8px 0}
.vchips{display:flex;flex-wrap:wrap;gap:5px}.vchips a,.vchips span{font-size:12px;border:1px solid var(--line);border-radius:999px;padding:2px 9px}
/* svg classes */
.n-box{fill:var(--dg-node);stroke:color-mix(in srgb,var(--dg-node-line) 80%,var(--dg-text) 20%);stroke-width:1.3}
.n-box.alarm{stroke:var(--dg-bad);stroke-width:1.6}
.n-box.ghost{fill:var(--dg-ghost);stroke:var(--dg-doc);stroke-dasharray:5 4}
.n-host{fill:var(--dg-text);font-size:13px;font-weight:600;letter-spacing:.1px}
.n-sub{fill:var(--dg-sub);font-size:11px;font-variant-numeric:tabular-nums}
.n-ip{cursor:pointer}.n-ip tspan{fill:var(--dg-sel);text-decoration:underline;text-decoration-color:transparent;transition:text-decoration-color .15s ease}.n-ip:hover tspan{text-decoration-color:currentColor}
.n-meta{fill:var(--dg-sub);font-size:10.5px}
.n-ok{fill:var(--dg-ok)}.n-warn{fill:var(--dg-warn)}.n-bad{fill:var(--dg-bad)}.n-na{fill:var(--dg-doc)}
.node.hw .n-box{fill:#e6e8eb;stroke:#a9b0b9;stroke-width:1.2}.node.hw .n-box.alarm{stroke:#e5484d;stroke-width:2}.node.hw .n-box.e-drop{stroke:var(--dg-sel);stroke-width:2.5}
.n-grid{fill:#da291c}.node.hw .n-gap{fill:#e6e8eb}
body.face-black .node.hw .n-box{fill:#1c1f24;stroke:#454b55}body.face-black .node.hw .n-gap{fill:#1c1f24}
body.face-black .node.hw .n-host{fill:#f2f4f7}body.face-black .node.hw .n-sub,body.face-black .node.hw .n-meta,body.face-black .n-rl,body.face-black .n-model{fill:#a9b2be}
body.face-black .node.hw .n-ip tspan{fill:#6ea8ff}body.face-black .node.hw .n-ok{fill:#3cd37a}body.face-black .node.hw .n-warn{fill:#f3b23a}body.face-black .node.hw .n-bad{fill:#ff6b6f}
body.face-black .node.hw .n-port{fill:#33383f;stroke:#555c66}body.face-black .node.hw .n-led-na{fill:#555c66}
body.face-black .node.hw .n-port.p-ok{fill:#2fc46a;stroke:#167a3c}body.face-black .node.hw .n-port.p-warn{fill:#f3b23a;stroke:#9a650b}body.face-black .node.hw .n-port.p-bad{fill:#e5484d;stroke:#93191d}body.face-black .node.hw .n-port.p-na{fill:#9db8dc;stroke:#4e6f9c}
body.face-black .node.hw .n-port.lk{stroke:#6ea8ff}
body.face-black .fp-body{fill:#1c1f24;stroke:#454b55}body.face-black .fp-brand{fill:#da291c}body.face-black .fp-model,body.face-black .fp-num,body.face-black .fp-grp{fill:#a9b2be}
body.face-black .fp-p{fill:#33383f;stroke:#555c66}body.face-black .fp-p.p-ok{fill:#2fc46a;stroke:#167a3c}body.face-black .fp-p.p-warn{fill:#f3b23a;stroke:#9a650b}body.face-black .fp-p.p-bad{fill:#e5484d;stroke:#93191d}body.face-black .fp-p.p-na{fill:#9db8dc;stroke:#4e6f9c}body.face-black .fp-p.lk{stroke:#6ea8ff}
.fp-grid{fill:#da291c}.fp-gap{fill:#e6e8eb}body.face-black .fp-gap{fill:#1c1f24}
.n-brand{fill:#da291c;font-size:6.8px;font-weight:800;letter-spacing:1.1px}.n-model{fill:#4a525c;font-size:5.8px;font-weight:500}
.node.hw .n-host{fill:#1f2328}.n-rl{fill:#4a525c;font-size:10.5px}.node.hw .n-sub,.node.hw .n-meta{fill:#4a525c}.node.hw .n-ip tspan{fill:#1f5fc4}
.node.hw .n-ok{fill:#16924a}.node.hw .n-warn{fill:#b7770c}.node.hw .n-bad{fill:#c8282d}.node.hw .n-led-na{fill:#b4bac2}
.node.hw .n-port{fill:#cfd3d8;stroke:#8f969f;stroke-width:.45}.node.hw .n-port.p-ok{fill:#2fc46a;stroke:#167a3c}.node.hw .n-port.p-warn{fill:#f3b23a;stroke:#9a650b}
.node.hw .n-port.p-bad{fill:#e5484d;stroke:#93191d}.node.hw .n-port.p-na{fill:#9db8dc;stroke:#4e6f9c}.node.hw .n-port.lk{stroke:#1f5fc4;stroke-width:.8}.node.hw .n-port.p-miss{fill:#cfd3d8;stroke:#9a650b;stroke-dasharray:1.4 1}
.n-ear{fill:color-mix(in srgb,var(--dg-node-line) 75%,var(--dg-node))}.n-screw{fill:var(--dg-bg)}
.n-bevel{fill:color-mix(in srgb,var(--dg-node-line) 85%,var(--dg-text) 15%)}
.n-badge{fill:#d92b2b}.n-badge-bar{fill:#fff}
.n-led-up{fill:var(--dg-ok)}.n-led-down{fill:var(--dg-bad)}.n-led-na{fill:var(--dg-node-line)}
.n-port{fill:color-mix(in srgb,var(--dg-node-line) 70%,var(--dg-node))}
.n-port.p-ok{fill:var(--dg-ok)}.n-port.p-warn{fill:var(--dg-warn)}.n-port.p-bad{fill:var(--dg-bad)}.n-port.p-na{fill:var(--dg-sel)}
.n-port.p-miss{fill:none;stroke:var(--dg-warn);stroke-width:.9;stroke-dasharray:1.6 1.2}
.e-trunk{stroke:var(--dg-trunk)}.e-single{stroke:var(--dg-single)}.e-doc{stroke:var(--dg-doc)}
.e-line{fill:none;stroke-linejoin:round}
.edge.vr-main .e-line{stroke-width:3.4}.edge.vr-plain .e-line{stroke-dasharray:2 5;stroke-opacity:.7}.edge.vr-backup .e-line{stroke-dasharray:9 6;stroke-opacity:.85}
.vr-badge{display:inline-block;padding:1px 7px;border-radius:9px;font:600 11px var(--mono);background:var(--panel2);border:1px solid var(--line)}.vr-badge.main{color:var(--ok);border-color:var(--ok)}.vr-badge.backup{color:var(--warn);border-color:var(--warn)}
.e-alarm{fill:none;stroke:var(--dg-bad);stroke-opacity:.28}
.e-vmis{fill:none;stroke:var(--dg-warn);stroke-opacity:.35;stroke-dasharray:2 5;stroke-linecap:round}
.chip.k-vmis{stroke:var(--dg-warn);stroke-width:1.4}
.e-hit{fill:none;stroke:transparent;stroke-width:16}
.e-sel .e-line{stroke:var(--dg-sel)!important}
.chip{fill:var(--dg-chip);stroke:var(--dg-chip-line)}
.chip.k-trunk{stroke:color-mix(in srgb,var(--dg-trunk) 55%,var(--dg-chip-line))}
.chip.k-single{stroke:color-mix(in srgb,var(--dg-single) 55%,var(--dg-chip-line))}
.c-t1{fill:var(--dg-text);font-size:11px;font-weight:600}
.c-t2{fill:var(--dg-sub);font-size:10px}
.c-rx{font-size:10px;font-variant-numeric:tabular-nums}.mid text{white-space:pre}.c-wl{font-size:10.5px}.mid tspan[data-side]{cursor:pointer}.mid tspan[data-side]:hover .c-pv{text-decoration:underline}
.c-cost{font-size:10.5px;font-variant-numeric:tabular-nums}.c-val{font-size:10.5px}.c-pv{fill:var(--dg-text);font-size:10.5px;font-weight:600;font-variant-numeric:tabular-nums}.c-ok{fill:var(--dg-ok);font-weight:600}.c-warn{fill:var(--dg-warn);font-weight:600}.c-bad{fill:var(--dg-bad);font-weight:600}.c-na{fill:var(--dg-sub)}
.midc{display:none}
.c-lead{fill:none;stroke:var(--muted,#8b93a1);stroke-width:1;stroke-dasharray:2 3;opacity:.7;vector-effect:non-scaling-stroke;pointer-events:none}
.n-ov{display:none}
.node .nc{transform-box:fill-box;transform-origin:center;transform:scale(var(--nk,1))}   /* zoomed out: cards grow so details stay readable */
.n-ov{fill:var(--dg-text);font-weight:600;font-size:var(--ov,14px)}
.mid .sc,.end .sc{transform:scale(var(--ls,1))}svg.lod-1 .mid .sc,svg.lod-1 .end .sc{transform:scale(calc(var(--kc,1) * var(--ls,1)))}   /* zoomed out: enlarge labels so they stay readable */
.topo.wide{grid-template-columns:minmax(0,1fr) 0}.topo.wide .insp{display:none}
.end text{white-space:pre;font-variant-numeric:tabular-nums}
svg.focus .node:not(.on),svg.focus .edge:not(.on){opacity:.14}
svg.hide-optics .c-rx,svg.hide-ports .c-port{display:none}   /* labels are rebuilt per toggle; these cover any leftover spans */
/* label scope: only the selected link, the hovered / clicked switch's links, or alarms */
svg.scope-sel .edge:not(.e-sel):not(.on):not(.e-nsel) :is(.mid,.end){display:none}
svg.scope-alarm .edge:not(.alarm):not(.vmis):not(.e-sel):not(.on):not(.e-nsel) :is(.mid,.end){display:none}
.e-nsel .e-line{stroke-opacity:1;filter:none}.tools select{width:100%;background:var(--panel2);border:1px solid var(--line);border-radius:8px;padding:6px 8px;font-size:12.5px;color:var(--text)}
.e-ends{transform-box:fill-box;transform-origin:center;transform:scale(var(--hs,1))}
.e-endh{fill:var(--dg-sel);stroke:var(--dg-node);stroke-width:1.2;pointer-events:none}
.e-endg{transform:translate(calc(var(--dx,0) * (var(--nk,1) - 1) * 1px),calc(var(--dy,0) * (var(--nk,1) - 1) * 1px))}
.e-endhit{fill:transparent;cursor:move}.e-endg:hover .e-endh,.e-endg.on .e-endh{fill:var(--dg-node);stroke:var(--dg-sel);stroke-width:1.6}
.n-box.e-drop{stroke:var(--dg-sel);stroke-width:2.5;stroke-dasharray:6 4}
.e-grip{fill:none;stroke:transparent;stroke-width:calc(16px * var(--hs,1))}.e-grip.endg{stroke-width:calc(14px * var(--hs,1))}.e-grip:hover{stroke:var(--dg-sel);stroke-opacity:.25}.e-flow{fill:none;stroke:var(--dg-bad);stroke-width:4.5;stroke-linecap:round;pointer-events:none;opacity:0;filter:drop-shadow(0 0 3px var(--dg-bad))}.e-flow.dim{stroke-width:3.5}
.e-ripple{fill:none;stroke:var(--dg-bad);stroke-width:2;pointer-events:none;opacity:0}
.e-pulse{fill:var(--dg-bad);stroke:var(--dg-bg);stroke-width:2;pointer-events:none}.e-handle{fill:var(--dg-sel);stroke:var(--dg-node);stroke-width:1.5;pointer-events:none;transform-box:fill-box;transform-origin:center;transform:scale(var(--hs,1))}.e-handle{fill:var(--dg-node);stroke:var(--dg-sel);stroke-width:1.4}
.node{cursor:pointer}svg.editing .node{cursor:move}.edge{cursor:pointer}
.stage.editing{box-shadow:inset 0 0 0 2px color-mix(in srgb,var(--accent) 55%,transparent)}.zoomhint.edit{color:var(--accent);border-color:color-mix(in srgb,var(--accent) 45%,var(--line));font-weight:600}
.tools label.tg.edit{background:var(--accent-soft);margin-top:8px;font-weight:600}
/* inspector */
.insp{position:sticky;top:70px;max-height:calc(100vh - 90px);overflow:auto}
.insp h2{font-size:15px;margin:0 0 4px}.insp h3{font-size:13px;margin:18px 0 8px;color:var(--muted);font-weight:600}
.stat{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.stat div{background:var(--panel2);border:1px solid var(--line);border-radius:8px;padding:8px 10px}
.stat b{display:block;font-size:18px;font-variant-numeric:tabular-nums}.stat span{font-size:11.5px;color:var(--muted)}
.alist button{display:block;width:100%;text-align:left;background:none;border:0;border-bottom:1px solid var(--line);border-radius:0;padding:8px 2px;font-size:13px}
.alist button:hover{background:var(--panel2)}
.alist small{display:block;color:var(--muted);font-size:12px}
.lg{display:grid;grid-template-columns:28px 1fr;gap:6px 10px;align-items:center;font-size:12.5px;color:var(--muted)}
.lg i{display:block;height:3px;border-radius:2px}.lg i.d{background:repeating-linear-gradient(90deg,var(--dg-doc) 0 6px,transparent 6px 10px)}
.lg i.c{width:10px;height:10px;border-radius:50%}
.sfpr{font-family:Consolas,"Courier New",monospace;font-size:12.5px;font-variant-numeric:tabular-nums}
.sfpr .ttl{color:var(--accent);font-weight:600;margin:4px 0 12px}
.sfpr table{width:100%;border-collapse:separate;border-spacing:0 2px}
.sfpr th{text-align:left;font-weight:700;color:var(--text);padding:4px 10px 6px;border-bottom:1px solid var(--line);white-space:nowrap}
.sfpr td{padding:3px 10px;white-space:nowrap;color:var(--text);font-weight:600}.sfpr .ttl,.sfpr.glass th{font-weight:700}.sfpr tr.lane td{font-weight:500}
.sfpr tbody tr td:first-child{border-left:3px solid transparent;color:var(--accent)}
.sfpr tr.bad td{background:color-mix(in srgb,var(--bad) 30%,transparent)}.sfpr tr.bad td:first-child{border-left-color:var(--bad)}
.sfpr tr.warn td{background:color-mix(in srgb,var(--warn) 30%,transparent)}.sfpr tr.warn td:first-child{border-left-color:var(--warn)}
.sfpr tr.bad td.st{color:var(--bad);font-weight:700}.sfpr tr.warn td.st,.sfpr tr.warn td.rxv{color:var(--warn);font-weight:700}
.sfpr .otype{display:inline-block;min-width:28px;text-align:center;padding:1px 6px;border-radius:6px;font-weight:700;font-size:11.5px;background:color-mix(in srgb,var(--c) 18%,transparent);color:var(--c)}.ot-SR{--c:#a6e3a1}.ot-LR{--c:#89b4fa}.ot-ER{--c:#f9e2af}.ot-ZR{--c:#f5a97f}.ot-SM{--c:#9399b2}.sfpr td.mod{color:color-mix(in srgb,var(--text) 72%,transparent)}.sfpr tr.lane td{font-size:11.5px;color:var(--muted)}.sfpr tr.lane td:first-child{padding-left:26px}
.sfpr .lg{display:flex;gap:22px;align-items:center;margin-top:14px;color:var(--muted);font-size:12px}
.sfpr .lg span{display:inline-flex;align-items:center;gap:7px}.sfpr .lg i{width:14px;height:12px;border:1px solid;border-radius:2px}
.sfpr .lg i.b{background:color-mix(in srgb,var(--bad) 35%,transparent);border-color:var(--bad)}.sfpr .lg i.w{background:color-mix(in srgb,var(--warn) 35%,transparent);border-color:var(--warn)}
.sfpg{position:relative;isolation:isolate;border-radius:18px;padding:2px;overflow:hidden}
.sfpg .amb{position:absolute;inset:0;z-index:-1;pointer-events:none}
.sfpg .amb i{position:absolute;border-radius:50%;filter:blur(60px);opacity:.55}
.sfpg .amb .a1{width:46%;height:70%;left:-8%;top:-20%;background:var(--accent)}
.sfpg .amb .a2{width:40%;height:65%;right:-6%;top:15%;background:var(--bad);opacity:calc(.15 + var(--bad-share,0) * .6)}
.sfpg .amb .a3{width:50%;height:55%;left:30%;bottom:-25%;background:var(--warn);opacity:calc(.12 + var(--warn-share,0) * .55)}
.sfpr.glass{position:relative;border-radius:16px;padding:16px 16px 14px;
  background:linear-gradient(135deg,rgb(255 255 255 / .09),rgb(255 255 255 / .02)),color-mix(in srgb,var(--panel) 55%,transparent);
  -webkit-backdrop-filter:blur(26px) saturate(170%);backdrop-filter:blur(26px) saturate(170%);
  border:1px solid rgb(255 255 255 / .14);
  box-shadow:inset 0 1px 0 rgb(255 255 255 / .22),inset 0 -1px 0 rgb(255 255 255 / .05),0 24px 60px -24px rgb(0 0 0 / .55)}
/* specular light: follows the pointer (GSAP quickTo drives --mx / --my) */
.sfpr.glass::before{content:"";position:absolute;inset:0;border-radius:inherit;pointer-events:none;
  background:radial-gradient(520px circle at var(--mx,30%) var(--my,0%),rgb(255 255 255 / .10),transparent 60%)}
.sfpr.glass::after{content:"";position:absolute;inset:1px;border-radius:15px;pointer-events:none;border:1px solid rgb(255 255 255 / .05)}
.sfpr.glass table{border-spacing:0 4px;position:relative}
.sfpr.glass th{border-bottom:0;color:var(--muted);font-weight:600;background:transparent;position:static}
.sfpr.glass tbody td{background:rgb(255 255 255 / .035);box-shadow:inset 0 1px 0 rgb(255 255 255 / .06);padding:6px 10px}
.sfpr.glass tbody td:first-child{border-radius:9px 0 0 9px}.sfpr.glass tbody td:last-child{border-radius:0 9px 9px 0}
.sfpr.glass tr.bad td{background:color-mix(in srgb,var(--bad) 24%,rgb(255 255 255 / .03))}
.sfpr.glass tr.warn td{background:color-mix(in srgb,var(--warn) 20%,rgb(255 255 255 / .03))}
.sfpr.glass tr.lane td{background:rgb(255 255 255 / .02)}
@media (hover:hover) and (pointer:fine){.sfpr.glass tbody tr:hover td{background-color:rgb(255 255 255 / .07)}.sfpr.glass tbody tr.bad:hover td{background:color-mix(in srgb,var(--bad) 32%,rgb(255 255 255 / .05))}.sfpr.glass tbody tr.warn:hover td{background:color-mix(in srgb,var(--warn) 28%,rgb(255 255 255 / .05))}}
.sfpr.glass .lg i{border-radius:4px}
@media (prefers-color-scheme:light){:root:not([data-theme="dark"]) .sfpr.glass{background:linear-gradient(135deg,rgb(255 255 255 / .75),rgb(255 255 255 / .45));border-color:rgb(255 255 255 / .9);box-shadow:inset 0 1px 0 #fff,0 24px 50px -28px rgb(30 40 60 / .35)}
  :root:not([data-theme="dark"]) .sfpr.glass tbody tr:not(.bad):not(.warn) td{background:rgb(255 255 255 / .55);box-shadow:inset 0 1px 0 rgb(255 255 255 / .9)}
  :root:not([data-theme="dark"]) .sfpg .amb i{opacity:.35}}
:root[data-theme="light"] .sfpr.glass{background:linear-gradient(135deg,rgb(255 255 255 / .75),rgb(255 255 255 / .45));border-color:rgb(255 255 255 / .9);box-shadow:inset 0 1px 0 #fff,0 24px 50px -28px rgb(30 40 60 / .35)}
:root[data-theme="light"] .sfpr.glass tbody tr:not(.bad):not(.warn) td{background:rgb(255 255 255 / .55);box-shadow:inset 0 1px 0 rgb(255 255 255 / .9)}
@media (prefers-reduced-transparency:reduce){.sfpr.glass{-webkit-backdrop-filter:none;backdrop-filter:none;background:var(--panel)}.sfpg .amb{display:none}}
.fplate{margin:14px 0 4px}.fplate svg{display:block;width:100%;height:auto}
.dv-fp{margin:0 0 16px;padding:14px 16px}.dv-fp svg{max-width:920px}.dv-fp .fp-lg{font-size:12.5px}
.fp-body{fill:#e6e8eb;stroke:#b4bac2;stroke-width:1}.fp-brand{fill:#da291c;font:800 9px system-ui;letter-spacing:1.2px}.fp-model{fill:#3b424b;font:500 7.5px system-ui}
.fp-num{fill:#4a525c;font:500 6.6px system-ui;text-anchor:middle}.fp-grp{fill:#3b424b;font:600 7px system-ui;text-anchor:middle}
.fp-p{fill:#cfd3d8;stroke:#8f969f;stroke-width:.8}.fp-p.p-ok{fill:#2fc46a;stroke:#167a3c}.fp-p.p-warn{fill:#f3b23a;stroke:#9a650b}.fp-p.p-bad{fill:#e5484d;stroke:#93191d}.fp-p.p-na{fill:#9db8dc;stroke:#4e6f9c}
.fp-p.lk{stroke:#1f5fc4;stroke-width:1.6}.fp-p.miss{stroke:#9a650b;stroke-width:1.2;stroke-dasharray:2 1.4}.fp-hit{cursor:pointer}.fp-hit:hover .fp-p{filter:brightness(1.12)}
.fp-lg{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:11.5px;color:var(--muted);margin-top:7px}.fp-lg span{display:inline-flex;align-items:center;gap:5px}
.fp-lg i{width:11px;height:9px;border-radius:2px;border:1px solid}
.mtab{width:100%;font-size:12.5px}.mtab th,.mtab td{padding:5px 6px}
.bdl-tr{display:flex;align-items:center;gap:8px;font-size:12px;font-weight:600;margin:2px 0 10px}
.bdl-tr i{flex:1;height:4px;border-radius:2px;background:var(--accent);transform-origin:center}
.bdl-hd{display:grid;grid-template-columns:1fr 34px 1fr;font-size:11.5px;color:var(--muted);font-weight:600;padding-bottom:4px}.bdl-hd span:last-child{text-align:right}
.bm{display:grid;grid-template-columns:1fr 34px 1fr;align-items:center;padding:8px 0;border-top:1px solid var(--line)}
.bm.blk{background:color-mix(in srgb,var(--warn) 10%,transparent)}
.bm-e .pt{font:600 12px/1.25 Consolas,"Courier New",monospace;display:flex;justify-content:space-between;gap:6px}
.bm-e .md{font-size:10.5px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.bm-e.b .pt{flex-direction:row-reverse}.bm-e.b .md{text-align:right}
.bm-w{height:2px;border-radius:2px;margin:0 5px;background:var(--line);transform-origin:center}
.bm-w.ok{background:var(--ok)}.bm-w.warn{background:var(--warn)}.bm-w.bad{background:var(--bad)}
.ln{display:grid;grid-template-columns:16px 1fr 34px;gap:5px;align-items:center;font-size:11px;font-variant-numeric:tabular-nums;margin-top:3px}
.bm-e.b .ln{grid-template-columns:34px 1fr 16px}.ln b{text-align:right}.bm-e.b .ln b{text-align:left}.ln .muted{font-size:10px}
.pbar{height:5px;border-radius:3px;background:var(--panel2);border:1px solid var(--line);overflow:hidden}
.pbar i{display:block;height:100%;transform-origin:left;background:var(--muted)}.bm-e.b .pbar i{transform-origin:right}
.bm.miss{background:repeating-linear-gradient(135deg,transparent 0 6px,color-mix(in srgb,var(--warn) 7%,transparent) 6px 12px)}
.bm-w.gone{background:repeating-linear-gradient(90deg,var(--warn) 0 4px,transparent 4px 7px)}
.mtag{grid-column:1/-1;justify-self:center;margin-top:5px;font-size:10.5px;font-weight:600;color:var(--warn);border:1px solid color-mix(in srgb,var(--warn) 45%,transparent);border-radius:99px;padding:0 8px}
.missbox{border:1px solid color-mix(in srgb,var(--warn) 45%,var(--line));background:color-mix(in srgb,var(--warn) 8%,transparent);border-radius:8px;padding:8px 10px;margin:0 0 12px;font-size:12.5px}
.missbox b{color:var(--warn);display:block;margin-bottom:3px}.missbox small{display:block;color:var(--muted);margin-top:4px;font-size:11.5px}
.iph{display:block;font-size:12px;font-weight:400;margin:1px 0 4px}.iph a{font-family:Consolas,"Courier New",monospace}
.pbar i.ok{background:var(--ok)}.pbar i.warn{background:var(--warn)}.pbar i.bad{background:var(--bad)}
.osr{border:1px solid var(--line);border-radius:8px;padding:8px 10px;margin-bottom:8px;background:var(--panel2)}
.osh{display:flex;gap:8px;align-items:baseline;font-size:12.5px}.osh span:last-child{margin-left:auto;font-size:12px;font-weight:600}
.osc{display:grid;grid-template-columns:1fr 24px 1fr;align-items:center;margin-top:6px}.osc i{height:2px;background:var(--line);border-radius:2px}
.osc div{display:grid;font-size:11.5px}.osc div:last-child{text-align:right}.osc b{font-size:16px;line-height:1.3}.osc small{color:var(--muted);font-size:10.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pcard{border:1px solid var(--line);border-radius:8px;padding:10px 12px;margin-bottom:10px;background:var(--panel2)}.pcard .ph{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}
.pcard dl.meta dd{font-size:13px}
.files{font-size:12.5px;color:var(--muted)}.files div{display:flex;gap:8px;align-items:center;justify-content:space-between;padding:6px 0;border-bottom:1px solid var(--line)}
`;const st=document.createElement('style');st.textContent=css+`
.n-port.p-up,.fp-p.p-up{fill:#8fd9ac;stroke:#2b8a50}.n-port.p-down,.fp-p.p-down{fill:#5b616b;stroke:#3a3f46}
.n-port.lk.p-up,.fp-p.lk.p-up{stroke:#1f5fc4}
.fp-box{fill:none;stroke:#2f5fd0;stroke-width:1}.fp-box.fp-box2{stroke:#8f969f;stroke-width:.7}.fp-grp.fp-grp-b{fill:#2f5fd0}.fp-tab{fill:#000;opacity:.28;pointer-events:none}
.n-box-poe{fill:none;stroke:#2f5fd0;stroke-width:.5}`;document.head.appendChild(st)})();

const HRANK={bad:3,warn:2,ok:1,na:0};
// the mark: one rounded rectangle cut into a 3x3 grid by wide gaps, centre left empty (proportions of the reference)
function mark9(x,y,w,h){const cw=w/3.49,gx=cw*.245,rh=h/3.84,gy=rh*.42,R=h*.27,o=[];
  const cell=(x0,y0,cw_,ch,[tl,tr,br,bl])=>`<path d="M${x0+tl},${y0}H${x0+cw_-tr}${tr?`A${tr},${tr} 0 0 1 ${x0+cw_},${y0+tr}`:''}V${y0+ch-br}${br?`A${br},${br} 0 0 1 ${x0+cw_-br},${y0+ch}`:''}H${x0+bl}${bl?`A${bl},${bl} 0 0 1 ${x0},${y0+ch-bl}`:''}V${y0+tl}${tl?`A${tl},${tl} 0 0 1 ${x0+tl},${y0}`:''}Z"/>`;
  for(let r=0;r<3;r++)for(let c=0;c<3;c++){if(r===1&&c===1)continue;const rr=[r===0&&c===0?R:0,r===0&&c===2?R:0,r===2&&c===2?R:0,r===2&&c===0?R:0];
    o.push(cell(x+c*(cw+gx),y+r*(rh+gy),cw,rh,rr))}return o.join('')}
const fmt=v=>v==null?'-':(+v).toFixed(2);
// FortiSwitch faceplates per model: port groups, odd numbers on top and even below as on the real units
function panelSpec(model,nums){const m=String(model||'').toUpperCase();
  // 1048 as on the unit: 48 SFP+ cages in six framed blocks of 8 (odd on top), then 6 QSFP28 (49-54)
  if(/1048/.test(m))return[1,9,17,25,33,41].map((f,i)=>({from:f,to:f+7,kind:'sfp',label:i?'':'SFP+',box:2}))
    .concat([{from:49,to:54,kind:'qsfp',label:'QSFP28',wt:1.45,box:2}]);
  // 124G-FPOE as on the unit: 24 PoE+ RJ45 in three framed blocks of 8, then SFP+ 25-30 (detect-by-module slots)
  if(/124/.test(m))return[{from:1,to:8,kind:'rj',label:'PoE+',box:1},{from:9,to:16,kind:'rj',label:'PoE+',box:1},
    {from:17,to:24,kind:'rj',label:'PoE+',box:1},{from:25,to:30,kind:'sfp',label:'SFP+'}];
  // 110G-FPOE as on the unit: PoE+ 1-8 and PoE++ 9-10 in blue frames, then SFP+ 11-14
  if(/110/.test(m))return[{from:1,to:8,kind:'rj',label:'PoE+',box:1},{from:9,to:10,kind:'rj',label:'PoE++',box:1},{from:11,to:14,kind:'sfp',label:'SFP+'}];
  const mx=Math.max(0,...(nums||[]).map(Number).filter(x=>x>0))||48;return[{from:1,to:mx,kind:'sfp',label:'Ports'}]}
// max: cap on the column pitch so a small switch keeps square, compact ports instead of stretching
function panelSlots(spec,x0,x1,y0,rowH,gap,max){const cols=spec.map(g=>Math.ceil((g.to-g.from+1)/2)*(g.wt||1)),tot=cols.reduce((a,b)=>a+b,0),
  unit=Math.min(max||1e9,(x1-x0-gap*(spec.length-1))/tot),out=[];let x=x0;
  spec.forEach((g,gi)=>{const p=unit*(g.wt||1);g.x=x;g.w=cols[gi]*unit;
    for(let pn=g.from;pn<=g.to;pn++){const i=pn-g.from;out.push({pn,x:x+Math.floor(i/2)*p,y:y0+(i%2)*rowH,w:p*.84,kind:g.kind,top:i%2===0})}
    x+=cols[gi]*unit+gap});return out}
// up / down from the latest poll: n.ports = {number: [status, speed, description]}
const portState=(n,pn)=>{const v=n.ports&&n.ports[pn];return v?{up:v[0]==='up',speed:v[1]&&v[1]!=='-'?v[1]:'',desc:v[2]||'',vlans:v[3]||''}:null};
const portCls=(L,S)=>L?' p-'+L.h+' lk'+(L.miss?' miss':''):S?(S.up?' p-up':' p-down'):'';
function frontPanel(n,sfps,links,N){const st={};
  (sfps||[]).forEach(s=>{const pn=+((s.port||'').match(/(\d+)$/)||[0,0])[1];if(pn)st[pn]={h:s.health||'na',t:`${s.port}  ${s.description||''}\n${s.module||''}\nRx ${s.rx_los?'LOS':fmt(s.rx)} dBm, Tx ${fmt(s.tx)} dBm\n${s.status||''}`}});
  (links||[]).forEach(l=>{if(l.kind==='doc')return;['a','b'].forEach(e=>{if(l[e]!==n.id)return;l.members.forEach(m=>{const pn=+((m[e+'_port']||'').match(/(\d+)$/)||[0,0])[1];if(!pn)return;
    const sf=m[e+'_sfp'],cur=st[pn]||{h:sf?sf.health:'na',t:m[e+'_port']};cur.link=l.id;cur.miss=!!m.missing;
    cur.t=(cur.t||m[e+'_port'])+`\nto ${N[l[e==='a'?'b':'a']]?.host||''} ${m[e==='a'?'b_port':'a_port']||''}${m.missing?' (not seen by LLDP)':''}`;st[pn]=cur})})});
  const spec=panelSpec(n.model,Object.keys(n.ports||{})),nP=spec.reduce((a,g)=>a+g.to-g.from+1,0),
    small=nP<=30,   // 110G / 124G: compact square ports right of the logo, like the real faceplates
    H=small?11:9,slots=small?(nP<=16?panelSlots(spec,138,355,46,13,14,16):panelSlots(spec,124,357,46,13,9,16))
      :panelSlots(spec,12,362,46,13,spec.length>3?8:7);
  const port=sl=>{const q=st[sl.pn],S=portState(n,sl.pn);
    const t=[q?q.t:'port'+sl.pn,S?`${S.up?'UP':'DOWN'}${S.speed?' '+S.speed:''}`:'',S&&S.desc&&!(q&&q.t.includes(S.desc))?S.desc:'',S&&S.vlans?'VLAN '+S.vlans:''].filter(Boolean).join(String.fromCharCode(10));
    // RJ45: square jack with the latch notch (top row notch up, bottom row notch down, as on the unit)
    const tab=sl.kind==='rj'?`<rect class="fp-tab" x="${sl.x+sl.w*.3}" y="${sl.top?sl.y+.8:sl.y+H-2.8}" width="${sl.w*.4}" height="2"/>`:'';
    return `<g class="fp-hit" data-p="${sl.pn}"${q&&q.link?` data-l="${q.link}"`:''}><rect class="fp-p${sl.kind==='rj'?' rj':''}${portCls(q,S)}" x="${sl.x}" y="${sl.y}" width="${sl.w}" height="${H}" rx="${sl.kind==='rj'?.8:1.5}"/>${tab}<title>${esc(t)}</title></g>`};
  let g='';const fs=slots.length>40?1:1.15;
  // blue frames around the PoE groups (110G); group label inside the frame
  spec.forEach(gp=>{const p=slots.find(s=>s.pn===gp.to)||{},right=(p.x||gp.x)+(p.w||0);
    if(gp.box)g+=small?`<rect class="fp-box" x="${gp.x-4}" y="30" width="${right-gp.x+8}" height="52" rx="1.5"/>`:`<rect class="fp-box${gp.box===2?" fp-box2":""}" x="${gp.x-2.5}" y="36" width="${right-gp.x+5}" height="45" rx="1.5"/>`;
    g+=`<text class="fp-grp${gp.box?' fp-grp-b':''}" x="${small?(gp.x+right)/2:gp.x}" y="${small?37:34}"${small?' text-anchor="middle"':''}>${gp.label}</text>`});
  slots.forEach(sl=>{g+=`<text class="fp-num" x="${sl.x+sl.w/2}" y="${sl.top?(small?44.5:43):(small?78.5:76)}" style="font-size:${(sl.w<8?5.2:6)*fs}px">${sl.pn}</text>`+port(sl)});
  const model=String(n.model||'').replace(/-/,' ');
  const nUp=Object.values(n.ports||{}).filter(v=>v[0]==='up').length,nAll=Object.keys(n.ports||{}).length;
  return `<svg viewBox="0 0 400 86" role="img" aria-label="${esc(n.host)} front panel">
    <rect class="fp-body" x=".5" y=".5" width="399" height="85" rx="6"/>
    <g class="fp-grid">${mark9(400-10-30,7,30,21.5)}</g>
    <text class="fp-brand" x="10" y="16">${esc(/^forti/i.test(n.model||'')?'FORTINET':(n.vendor||'').toUpperCase())}</text><text class="fp-model" x="10" y="27">${esc(model)}</text>
    ${g}<text class="fp-grp" x="371" y="52">MGMT</text><rect class="fp-p" x="373" y="56" width="16" height="12" rx="1.5"><title>MGMT ${esc(n.mgmt||'')}</title></rect></svg>
    <div class="fp-lg"><span><i style="background:#2fc46a;border-color:#167a3c"></i>Optics OK</span><span><i style="background:#f3b23a;border-color:#9a650b"></i>High Rx</span>
    <span><i style="background:#e5484d;border-color:#93191d"></i>LOS / low</span><span><i style="background:#8fd9ac;border-color:#2b8a50"></i>Up</span><span><i style="background:#5b616b;border-color:#3a3f46"></i>Down</span>
    <span><i style="background:#cfd3d8;border-color:#1f5fc4;border-width:2px"></i>LLDP link</span><span>${nAll?`${nUp}/${nAll} ports up`:'no port status yet'}</span></div>`}
// QSFP modules report per lane; SFP has no lanes. Lane status uses the same wording as the server's health rule.
const laneHealth=st=>{const s=(st||'').toUpperCase();if(s.includes('NO DDM'))return'na';if(s.includes('LOS')||s.includes('LOW'))return'bad';if(s.includes('HIGH'))return'warn';return s.startsWith('OK')?'ok':(s?'warn':'na')};
const lanesOf=s=>s&&s.lanes&&s.lanes.length?s.lanes:null;
function powerCell(s,key){if(!s)return'<span class="muted">-</span>';
  const v=o=>key==='rx'?(o.rx_los?'LOS':fmt(o.rx)):(o.tx_off?'OFF':fmt(o.tx));
  const L=lanesOf(s);if(!L)return key==='rx'?`<b class="${s.health}">${v(s)}</b>`:v(s);
  return L.map(l=>`<div style="white-space:nowrap"><span class="muted">L${l.lane}</span> ${key==='rx'?`<b class="${laneHealth(l.status)}">${v(l)}</b>`:v(l)}</div>`).join('')}
const shortModel=m=>String(m||'').replace(/^FortiSwitch-/,'FS-').replace(/^FortiGate-/,'FG-');
function portsLabel(ps){const n=[...new Set(ps.filter(Boolean).map(p=>+(String(p).match(/(\d+)$/)||[0,0])[1]))].sort((a,b)=>a-b);
  if(!n.length)return ps.filter(Boolean).join(',');const o=[];let s=n[0],p=n[0];for(const x of n.slice(1).concat([NaN])){if(x===p+1){p=x;continue}o.push(s===p?`p${s}`:`p${s}-${p}`);s=p=x}return o.join(',')}
function endSummary(ms,side){const s=ms.map(m=>m[side+'_sfp']).filter(Boolean);const ports=portsLabel(ms.map(m=>m[side+'_port']));
  if(!s.length)return{ports,rx:'',h:'na'};const w=s.reduce((a,b)=>HRANK[b.health]>HRANK[a.health]?b:a);
  const all=s.flatMap(x=>lanesOf(x)||[x]),rx=all.map(x=>x.rx).filter(v=>v!=null),los=all.some(x=>x.rx_los);
  if(!rx.length)return{ports,rx:los?'LOS':'no Rx',h:w.health};
  if(los){const lo=Math.min(...rx);return{ports,rx:`LOS, ${lo.toFixed(1)} dBm`,h:'bad'}}const lo=Math.min(...rx),hi=Math.max(...rx);
  return{ports,rx:Math.abs(hi-lo)<.05?`${lo.toFixed(1)} dBm`:`${lo.toFixed(1)} to ${hi.toFixed(1)} dBm`,h:w.health}}
function linkHealth(l){let h='na';l.members.forEach(m=>['a_sfp','b_sfp'].forEach(k=>{if(m[k]&&HRANK[m[k].health]>HRANK[h])h=m[k].health}));return h}
const modules=l=>[...new Set(l.members.flatMap(m=>[m.a_sfp?.module,m.b_sfp?.module]).filter(Boolean).map(x=>x.replace('SFP/SFP+ ','')))];
// management web UI of a switch, opened from its loopback (10.222.222.x)
const ipLink=ip=>`<a href="https://${esc(ip)}/" target="_blank" rel="noopener" title="Open the switch web UI">${esc(ip)} ↗</a>`;
const lsGet=(k,d)=>{try{const v=localStorage.getItem(k);return v==null?d:JSON.parse(v)}catch(e){return d}};
const lsSet=(k,v)=>{try{localStorage.setItem(k,JSON.stringify(v))}catch(e){}};

// one renderer, two maps: Core (no site) and a site's access tier (TSITE, e.g. 'HQ') with its own saved layout
let TSITE='';
const THASH=()=>TSITE?'#site/'+encodeURIComponent(TSITE):'#topology';
const TQ=u=>TSITE?u+(u.includes('?')?'&':'?')+'site='+encodeURIComponent(TSITE):u;
async function vTopology(site){
  TSITE=site||'';
  await loadDevices();
  const o=lsGet('nd-topo2',{labels:true,ports:true,optics:true,doc:true,spacing:1.3,scope:'sel'});
  view.innerHTML=`<div class="bar" style="margin-bottom:14px"><h1 style="margin:0">${esc(TSITE||'Core')}</h1><span class="muted" id="tsub"></span></div>
  <div class="topo"><div class="canvas">
    <div class="tools" id="tools">
      <div class="tl-hd"><span>Map controls</span><button id="railBtn" title="Collapse controls" aria-label="Collapse controls">&lsaquo;</button></div>
      <div class="tl-body">
        <section><h4>VLAN path</h4><input id="oVlan" list="vlList" placeholder="VLAN ID, e.g. 1020" inputmode="numeric" autocomplete="off"><datalist id="vlList"></datalist></section>
        <section><h4>Labels</h4>
          <select id="oScope" title="Which links show labels"><option value="sel">Selected link</option><option value="alarm">Alarms + selected</option><option value="all">All links</option></select>
          <label class="rg">Label size <output id="oLsV">${Math.round((o.lsize||1)*100)}%</output><input type="range" id="oLs" min="0.8" max="1.8" step="0.1" value="${o.lsize||1}"></label></section>
        <section><h4>Show on links</h4>
          <label class="tg"><input type="checkbox" id="oLab" ${o.labels?'checked':''}>Trunk / VLAN</label>
          <label class="tg"><input type="checkbox" id="oPort" ${o.ports!==false?'checked':''}>Ports</label>
          <label class="tg"><input type="checkbox" id="oOpt" ${o.optics?'checked':''}>SFP power</label>
          <label class="tg"><input type="checkbox" id="oOspf" ${o.ospf!==false?'checked':''}>OSPF cost</label>
          <label class="tg"><input type="checkbox" id="oDoc" ${o.doc?'checked':''}>Drawn-only links</label></section>
        <section><h4>Layout</h4>
          <label class="tg edit" title="Show link handles and allow moving switches and link segments"><input type="checkbox" id="oEdit" ${o.edit?'checked':''}>Edit mode</label>
          <label class="rg">Switch colour<select id="oFace" style="grid-column:1/-1"><option value="light">Light grey</option><option value="black">Black</option></select></label>
          <label class="rg">Spacing <output id="oSpV">${Math.max(1.2,o.spacing).toFixed(1)}x</output><input type="range" id="oSp" min="1.2" max="2.4" step="0.1" value="${Math.max(1.2,o.spacing)}"></label>
          <div class="tl-btns"><button id="fitBtn">Fit</button><button id="panBtn">Hide panel</button><button id="saveBtn" title="Make the current arrangement the one Reset returns to">Set default</button><button id="resetBtn" title="Back to the default arrangement">Reset</button></div></section>
      </div>
    </div>
    <div class="stage"><svg id="dg"></svg><div class="vlbar" id="vlbar" hidden></div><div class="zoomhint" id="zhint"></div></div></div>
    <aside class="panel insp" id="insp"></aside></div>`;
  const D=await api(TQ('/api/diagram')),svg=$('#dg');
  // VLAN path: #topology/vlan/<id> opens the map with that VLAN traced; the box in the controls switches VLAN in place
  D.vlans=await api('/api/vlans').catch(()=>[]);o.vlan=+((location.hash.match(new RegExp('^'+THASH()+'/vlan/(\\d+)'))||[])[1])||null;
  $('#vlList').innerHTML=D.vlans.map(v=>`<option value="${v.vlanid}">${esc(v.names.join(' / '))}</option>`).join('');$('#oVlan').value=o.vlan||'';
  $('#oVlan').oninput=e=>{const t=e.target.value.trim(),v=+t;if(t&&!D.vlans.some(x=>x.vlanid===v))return;
    history.replaceState(null,'',v?THASH()+'/vlan/'+v:THASH());TOPO&&TOPO.vlan(v||null)};
  const live=D.links.filter(l=>l.kind!=='doc');
  $('#tsub').textContent=TSITE?`${TSITE} access switches and their uplinks · layout saved separately from Core · links from live LLDP and trunk data`:`Layout from ${D.diagram_file||'auto'}, links from live LLDP and trunk data`;
  const read=()=>({scope:$('#oScope').value,labels:$('#oLab').checked,ports:$('#oPort').checked,optics:$('#oOpt').checked,doc:$('#oDoc').checked,ospf:$('#oOspf').checked,spacing:+$('#oSp').value,lsize:+$('#oLs').value,edit:$('#oEdit').checked,face:$('#oFace').value});
  $('#oScope').value=o.scope||'sel';
  $('#oFace').value=o.face||'light';
  ['#oScope','#oLab','#oPort','#oOpt','#oOspf','#oDoc','#oEdit','#oFace'].forEach(s=>$(s).onchange=()=>{const v=read();lsSet('nd-topo2',v);TOPO&&TOPO.opts(v)});
  $('#oSp').oninput=()=>{const v=read();lsSet('nd-topo2',v);$('#oSpV').textContent=v.spacing.toFixed(1)+'x';TOPO&&TOPO.spacing(v.spacing)};
  $('#oLs').oninput=()=>{const v=read();lsSet('nd-topo2',v);$('#oLsV').textContent=Math.round(v.lsize*100)+'%';TOPO&&TOPO.opts(v)};
  // collapse the control rail to a thin strip; the map grows into the space (Flip), then re-fits
  const railOff=lsGet('nd-rail',false);$('.canvas').classList.toggle('rail-off',railOff);
  $('#railBtn').onclick=()=>{const off=!$('.canvas').classList.contains('rail-off');lsSet('nd-rail',off);$('#railBtn').title=off?'Show controls':'Collapse controls';
    if(!MOTION()){$('.canvas').classList.toggle('rail-off',off);setTimeout(()=>TOPO&&TOPO.fit(),0);return}
    const st=Flip.getState('.stage, .tools');$('.canvas').classList.toggle('rail-off',off);
    Flip.from(st,{duration:.3,ease:'power2.inOut',scale:false,onComplete:()=>TOPO&&TOPO.fit(true)});
    if(!off)gsap.from('.tl-body',{autoAlpha:0,x:-8,duration:.22,delay:.1,ease:'power2.out',clearProps:'opacity,visibility,transform'})};
  $('#saveBtn').onclick=async()=>{try{await api(TQ('/api/layout/commit'),{method:'POST',body:'{}'});toast('Current arrangement saved as the default layout')}catch(e){toast(e.message)}};
  $('#resetBtn').onclick=async()=>{if(!confirm('Discard moves since the last default and go back to it?'))return;if(TOPO)TOPO.resetLayout();else{await api(TQ('/api/layout'),{method:'DELETE'});vTopology(TSITE)}};
  const wide=lsGet('nd-wide',false);$('.topo').classList.toggle('wide',wide);$('#panBtn').textContent=wide?'Show panel':'Hide panel';
  $('#panBtn').onclick=()=>{const w=!$('.topo').classList.contains('wide');lsSet('nd-wide',w);$('#panBtn').textContent=w?'Show panel':'Hide panel';
    if(!MOTION()){$('.topo').classList.toggle('wide',w);setTimeout(()=>TOPO&&TOPO.fit(),0);return}
    // Flip: the canvas grows into the freed space instead of snapping; the camera follows once it lands
    const state=Flip.getState('.canvas');$('.topo').classList.toggle('wide',w);
    Flip.from(state,{duration:.45,ease:'power2.inOut',scale:false,onComplete:()=>TOPO&&TOPO.fit(true)});
    if(!w)gsap.from('#insp',{opacity:0,x:24,duration:.4,ease:'power2.out',clearProps:'opacity,transform'})};
  // live poll: watch the server's 15-minute SSH poll and redraw quietly when a new one lands
  LIVE=await api('/api/poll').catch(()=>null);const seen=LIVE&&LIVE.last_end;
  clearInterval(window._livePoll);window._livePoll=setInterval(async()=>{
    if(!location.hash.startsWith(THASH())){clearInterval(window._livePoll);return}
    const s=await api('/api/poll').catch(()=>null);if(!s)return;LIVE=s;renderLive(s);
    if(s.last_end&&s.last_end!==seen&&!s.running){toast('Live poll finished, map updated');SKIP_INTRO=true;vTopology(TSITE)}},20000);
  let done=false;new ResizeObserver(()=>{if(!done&&svg.clientWidth>0){done=true;TOPO=drawDiagram(D,svg,o);if(!SKIP_INTRO)TOPO.intro();SKIP_INTRO=false}}).observe(svg);
}
let TOPO=null,LIVE=null,SKIP_INTRO=false;
function renderLive(s){const box=$('#livebox');if(!box)return;
  if(!s){box.innerHTML='';return}
  const devs=Object.values(s.devices||{}),bad=devs.filter(d=>!d.ok);
  const state=s.running?'<span class="warn">polling switches now</span>':!s.configured?'<span class="bad">no SSH credentials</span>':s.last_end?`<span class="ok">live</span>`:'<span class="muted">waiting for first poll</span>';
  box.innerHTML=`<h3 style="margin-top:4px">Live data</h3><div class="files">
    <div><span>Status: ${state}${s.user?` <span class="muted">as ${esc(s.user)}</span>`:''}</span><button id="pollNow" ${!s.configured||s.running?'disabled':''}>Poll now</button></div>
    <div><span>Last poll</span><span>${esc(s.last_end||'never')}${devs.length?` <span class="${bad.length?'warn':'ok'}">${devs.length-bad.length}/${devs.length} switches</span>`:''}</span></div>
    <div><span>Next poll</span><span>${esc(s.running?'after this one':(s.next||'-'))} <span class="muted">every ${s.interval_min} min</span></span></div></div>
    ${!s.configured?'<p class="muted" style="font-size:12.5px">Run <span class="mono">python set_credentials.py</span> in the netdash folder, then click Poll now.</p>':''}
    ${bad.length?`<details style="font-size:12.5px;margin-top:6px"><summary class="warn">${bad.length} switch${bad.length>1?'es':''} not reached</summary>${bad.map(d=>`<div style="padding:4px 0;border-bottom:1px solid var(--line)"><b>${esc(d.host)}</b><br><span class="muted">${esc(d.error)}</span></div>`).join('')}</details>`:''}`;
  const b=$('#pollNow');if(b)b.onclick=async()=>{b.disabled=true;try{await api('/api/poll/run',{method:'POST',body:'{}'});toast('Polling switches over SSH, the map updates when it finishes');
    setTimeout(async()=>{LIVE=await api('/api/poll').catch(()=>LIVE);renderLive(LIVE)},1500)}catch(e){toast(e.message);b.disabled=false}}}
async function upload(file,url,msg){if(!file)return;try{const r=await api(url,{method:'POST',headers:{'X-Filename':file.name},body:await file.text()});toast(msg(r));route()}catch(e){toast(e.message)}}

function drawDiagram(D,svg,opt){
  const NS='http://www.w3.org/2000/svg';
  const mk=(t,a={},tx)=>{const e=document.createElementNS(NS,t);for(const k in a)if(a[k]!=null&&a[k]!=='')e.setAttribute(k,a[k]);if(tx!=null)e.textContent=tx;return e};
  const W=184,H=70,N={};let S=Math.max(1.2,opt.spacing);
  const placed=D.nodes.filter(n=>n.x!=null);const maxY=placed.length?Math.max(...placed.map(n=>n.y)):0,minX=placed.length?Math.min(...placed.map(n=>n.x)):0;let k=0;
  D.nodes.forEach(n=>{if(n.x==null){n.x=minX+(k%8)*200;n.y=maxY+150+Math.floor(k/8)*110;k++}N[n.id]=n});
  const links=D.links.filter(l=>N[l.a]&&N[l.b]);
  const X=n=>n.x*S+(n._ox||0),Y=n=>n.y*S*1.3+(n._oy||0);   // drawio coordinates -> canvas, spread for label room
  svg.innerHTML=`<defs><pattern id="dgGrid" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" fill="var(--dg-grid)"/></pattern></defs>`;
  const bg=mk('rect',{x:-1e5,y:-1e5,width:2e5,height:2e5,fill:'url(#dgGrid)'});
  const cdefs=mk('defs'),ccl=mk('clipPath',{id:'ncard',clipPathUnits:'userSpaceOnUse'});ccl.appendChild(mk('rect',{x:1.4,y:1.4,width:W-2.8,height:H-2.8,rx:5}));cdefs.appendChild(ccl);svg.appendChild(cdefs);   // card outline, inset so alarm / selection outlines stay whole
  const root=mk('g'),gE=mk('g'),gP=mk('g'),gN=mk('g'),gH=mk('g');root.append(bg,gE,gP,gN,gH);svg.appendChild(root);   // gP: link labels, above every line
  let sel=null,hover=null,selNode=null,VL=null,VH=new Set(),VNAME='';

  // chip: rounded rect sized to its text lines. lines=[[cls,text,[ [cls,text],... ]]]
  function chip(parent,x,y,lines,{anchor='middle',kind='',cls=''}={}){
    const g=mk('g',{class:cls}),sc=mk('g',{class:'sc'}),t=mk('text',{'text-anchor':'start'});sc.append(t);g.append(sc);parent.appendChild(g);
    lines.forEach((ln,i)=>{const ts=mk('tspan',{x:0,dy:i?(ln.gap?19:13):0,'data-side':ln.side});
      (Array.isArray(ln)?ln:[ln]).forEach(([c,s,col])=>ts.appendChild(mk('tspan',{class:c,'data-col':col},s)));t.appendChild(ts)});
    // columns: each starts just past the widest content of the column before it, in every row
    const rows=[...t.children].map(r=>{let col=0;const grp={};[...r.children].forEach(sp=>{if(sp.dataset.col!=null)col=+sp.dataset.col;(grp[col]??=[]).push(sp)});return grp});
    const cols=[...new Set(rows.flatMap(g=>Object.keys(g).map(Number)))].sort((a,b)=>a-b),cx={0:0};
    cols.filter(c=>c>0).forEach(c=>{let end=0;rows.forEach(g=>{if(!g[c])return;const pv=Math.max(...Object.keys(g).map(Number).filter(k=>k<c));
        if(pv>-Infinity)end=Math.max(end,(cx[pv]||0)+g[pv].reduce((w,sp)=>w+sp.getComputedTextLength(),0))});
      cx[c]=end+12;rows.forEach(g=>{if(g[c])g[c][0].setAttribute('x',cx[c])})});
    const bb=t.getBBox(),px=7,py=4,w=bb.width+px*2,h=bb.height+py*2;
    const ox=anchor==='middle'?-w/2:anchor==='end'?-w:0;
    t.setAttribute('transform',`translate(${ox+px-bb.x},${-h/2+py-bb.y})`);
    sc.insertBefore(mk('rect',{class:'chip '+kind,x:ox,y:-h/2,width:w,height:h,rx:6}),t);
    g.setAttribute('transform',`translate(${x},${y})`);g._bx=x;g._by=y;return g}

  /* ---- orthogonal routing: per-side attachment slots, separated channels, draggable middle segment ---- */
  const EL=D.edge_layout||{};   // saved middle-segment positions, drawio units, keyed by ekey()
  const ekey=l=>`${N[l.a].host}|${N[l.b].host}|${l.trunk_a||l.trunk_b||(l.members[0]&&l.members[0].a_port)||''}`.toLowerCase();
  let R=new Map();
  function layoutRoutes(vis){
    R=new Map();
    const VSW=new Set(vis.filter(l=>l.vrrp).map(l=>l.vrrp.sw));   // switches served by a VRRP gateway (access switches)
    vis.forEach(l=>{const a=N[l.a],b=N[l.b],ax=X(a)+W/2,ay=Y(a)+H/2,bx=X(b)+W/2,by=Y(b)+H/2;
      const horiz=Math.abs(bx-ax)-W>Math.abs(by-ay)-H,s=horiz?(Math.sign(bx-ax)||1):(Math.sign(by-ay)||1);
      const r={horiz,s,ax,ay,bx,by,oa:0,ob:0,sideA:horiz?(s>0?'R':'L'):(s>0?'B':'T'),sideB:horiz?(s>0?'L':'R'):(s>0?'T':'B')};
      // a straight run that would pass behind another box goes around it instead (both ends on the same side)
      const blocked=D.nodes.some(n=>{if(n.id===l.a||n.id===l.b)return false;const cx=X(n)+W/2,cy=Y(n)+H/2;
        return horiz?(Math.abs(cy-(ay+by)/2)<H/2+4&&Math.abs(ay-by)<H&&cx>Math.min(ax,bx)&&cx<Math.max(ax,bx))
                    :(Math.abs(cx-(ax+bx)/2)<W/2+4&&Math.abs(ax-bx)<W&&cy>Math.min(ay,by)&&cy<Math.max(ay,by))});
      if(blocked){r.detour=true;r.horiz=!horiz;if(horiz){r.sideA=r.sideB='B'}else{r.sideA=r.sideB='R'}}
      // VRRP gateway link (core above the switch it serves): straight down from the core, into the top of the switch
      // gateway link (a core above the switch: VRRP main / backup, or a plain core link): down from the core, into the top
      {const isC=n=>n&&(n.role==='core'||/CORE/i.test(n.host||''));let gw=l.vrrp&&l.vrrp.gw,sw=l.vrrp&&l.vrrp.sw,role=l.vrrp&&l.vrrp.role;
        if(!gw){if(isC(N[l.a])&&!isC(N[l.b])&&VSW.has(l.b)){gw=l.a;sw=l.b}else if(isC(N[l.b])&&!isC(N[l.a])&&VSW.has(l.a)){gw=l.b;sw=l.a}role='plain'}
        if(gw&&N[gw]&&N[sw]&&Y(N[gw])<Y(N[sw])){r.horiz=false;r.detour=false;r.s=l.a===gw?1:-1;r.sideA=l.a===gw?'B':'T';r.sideB=l.b===gw?'B':'T';r.vr=role;r.gw=gw}}
      const ov=EL[ekey(l)];   // sides the user dragged an endpoint to (T/B/L/R)
      if(ov&&(ov.sa||ov.sb)){r.generic=true;if(ov.sa)r.sideA=ov.sa;if(ov.sb)r.sideB=ov.sb}
      R.set(l,r)});
    // spread the ends sharing a box side, ordered by where each far end sits, so lines leave the box without crossing
    const slots={};
    vis.forEach(l=>{const r=R.get(l);(slots[l.a+'|'+r.sideA]??=[]).push([l,'a']);(slots[l.b+'|'+r.sideB]??=[]).push([l,'b'])});
    for(const k in slots){const side=k.slice(-1),list=slots[k],vert=side==='L'||side==='R';
      const far=([l,e])=>{const r=R.get(l),key=ekey(l),sv=EL[key];
        if(sv&&sv.m!=null)return r.horiz===vert?(vert?sv.m*S*1.3:sv.m*S):(vert?(e==='a'?r.by:r.ay):(e==='a'?r.bx:r.ax));
        return vert?(e==='a'?r.by:r.ay):(e==='a'?r.bx:r.ax)};
      list.sort((p,q)=>far(p)-far(q)||(p[0].id<q[0].id?-1:1));
      const n=list.length,step=Math.min((vert?H-14:W-30)/Math.max(n,1),vert?16:28);
      list.forEach(([l,e],i)=>{R.get(l)['o'+e]=(i-(n-1)/2)*step})}
    const DIR={T:[0,-1],B:[0,1],L:[-1,0],R:[1,0]};
    const attach=(cx,cy,side,off)=>{const lim=side==='T'||side==='B'?W/2-10:H/2-6,o=Math.max(-lim,Math.min(lim,off||0));
      return side==='T'?[cx+o,cy-H/2]:side==='B'?[cx+o,cy+H/2]:side==='L'?[cx-W/2,cy+o]:[cx+W/2,cy+o]};
    // hand-edited route: each end on its chosen side, then the user's inner segment positions (w) in order.
    // Segments alternate vertical / horizontal; the first leaves its box straight out, the last arrives straight in.
    function wpRoute(l,r,sv){const A=attach(r.ax,r.ay,r.sideA,sv.a),B=attach(r.bx,r.by,r.sideB,sv.b),vA=r.sideA==='T'||r.sideA==='B',vB=r.sideB==='T'||r.sideB==='B';
      const VK=k=>k%2===0?vA:!vA,pA=vA?A[0]:A[1],pB=vB?B[0]:B[1];let P;
      if(!sv.w.length&&vA===vB){if(Math.abs(pA-pB)>.5)return false;P=[A,B]}
      else{const n=sv.w.length+2;if(VK(n-1)!==vB)return false;
        const pos=[pA,...sv.w.map((v,i)=>VK(i+1)?v*S:v*S*1.3),pB],dA=DIR[r.sideA],dB=DIR[r.sideB],G=12;
        const out=(v,p,d)=>d[0]+d[1]>0?Math.max(v,p+G):Math.min(v,p-G);   // keep the first / last turn outside the box
        if(n>=3){pos[1]=out(pos[1],vA?A[1]:A[0],dA);pos[n-2]=out(pos[n-2],vB?B[1]:B[0],dB)}
        P=[A];for(let k=0;k<n-1;k++)P.push(VK(k)?[pos[k],pos[k+1]]:[pos[k+1],pos[k]]);P.push(B);
        if(n===2){const c=P[1];if((c[0]-A[0])*dA[0]+(c[1]-A[1])*dA[1]<0||(c[0]-B[0])*dB[0]+(c[1]-B[1])*dB[1]<0)return false}}
      P=simplify(P);r.P=P;r.d='M'+P.map(q=>q.join(',')).join('L');r.segs=[];let best=null;
      for(let i=1;i<P.length;i++){const [x1,y1]=P[i-1],[x2,y2]=P[i],h=y1===y2,len=Math.abs(x2-x1)+Math.abs(y2-y1),inner=i>1&&i<P.length-1;
        r.segs.push(h?{h:1,at:y1,a:Math.min(x1,x2),b:Math.max(x1,x2)}:{h:0,at:x1,a:Math.min(y1,y2),b:Math.max(y1,y2)});
        const sc=len*(inner||P.length<=3?1.6:1);if(!best||sc>best.sc)best={sc,mid:[(x1+x2)/2,(y1+y2)/2],v:x1===x2}}
      [r.sx,r.sy]=A;[r.tx,r.ty]=B;r.mid=best.mid;r.horiz=best.v;r.m=r.horiz?r.mid[0]:r.mid[1];r.grip=r.gripA=r.gripB='';r.fixed=true;return true}
    function genericRoute(l,r,sv){if(sv&&Array.isArray(sv.w)&&wpRoute(l,r,sv))return;
      const A=attach(r.ax,r.ay,r.sideA,sv&&sv.a!=null?sv.a:r.oa),B=attach(r.bx,r.by,r.sideB,sv&&sv.b!=null?sv.b:r.ob);
      const dA=DIR[r.sideA],dB=DIR[r.sideB],ST=22,As=[A[0]+dA[0]*ST,A[1]+dA[1]*ST],Bs=[B[0]+dB[0]*ST,B[1]+dB[1]*ST];
      const vA=dA[0]===0,vB=dB[0]===0,pts=[A,As];
      // both ends leave up/down (or both sideways): the joining segment is draggable, kept on the outer side of same-facing stubs
      let mg=null;
      if(vA&&vB){const lo=dA[1]<0&&dB[1]<0?-Infinity:dA[1]>0&&dB[1]>0?Math.max(As[1],Bs[1]):-Infinity,hi=dA[1]<0&&dB[1]<0?Math.min(As[1],Bs[1]):Infinity;
        const auto=dA[1]<0&&dB[1]<0?hi:dA[1]>0&&dB[1]>0?lo:(As[1]+Bs[1])/2,m=sv&&sv.m!=null?Math.max(lo,Math.min(hi,sv.m*S*1.3)):auto;
        pts.push([As[0],m],[Bs[0],m]);r.horiz=false;mg={m,grip:`M${As[0]},${m}H${Bs[0]}`,mid:[(As[0]+Bs[0])/2,m]}}
      else if(!vA&&!vB){const lo=dA[0]>0&&dB[0]>0?Math.max(As[0],Bs[0]):-Infinity,hi=dA[0]<0&&dB[0]<0?Math.min(As[0],Bs[0]):Infinity;
        const auto=dA[0]<0&&dB[0]<0?hi:dA[0]>0&&dB[0]>0?lo:(As[0]+Bs[0])/2,m=sv&&sv.m!=null?Math.max(lo,Math.min(hi,sv.m*S)):auto;
        pts.push([m,As[1]],[m,Bs[1]]);r.horiz=true;mg={m,grip:`M${m},${As[1]}V${Bs[1]}`,mid:[m,(As[1]+Bs[1])/2]}}
      else if(vA){const ok=(Bs[1]-As[1])*dA[1]>=0&&(As[0]-Bs[0])*dB[0]>=0;pts.push(ok?[As[0],Bs[1]]:[Bs[0],As[1]])}
      else{const ok=(Bs[0]-As[0])*dA[0]>=0&&(As[1]-Bs[1])*dB[1]>=0;pts.push(ok?[Bs[0],As[1]]:[As[0],Bs[1]])}
      pts.push(Bs,B);
      const P=simplify(pts);r.P=P;
      r.d='M'+P.map(q=>q.join(',')).join('L');r.segs=[];let best=null;
      for(let i=1;i<P.length;i++){const [x1,y1]=P[i-1],[x2,y2]=P[i],h=y1===y2,len=Math.abs(x2-x1)+Math.abs(y2-y1);
        r.segs.push(h?{h:1,at:y1,a:Math.min(x1,x2),b:Math.max(x1,x2)}:{h:0,at:x1,a:Math.min(y1,y2),b:Math.max(y1,y2)});
        if(!best||len>best.len)best={len,mid:[(x1+x2)/2,(y1+y2)/2]}}
      [r.sx,r.sy]=A;[r.tx,r.ty]=B;r.gripA=r.gripB='';r.fixed=true;
      if(mg&&(r.horiz?Math.abs(Bs[1]-As[1]):Math.abs(Bs[0]-As[0]))>8){r.m=mg.m;r.grip=mg.grip;r.mid=mg.mid}
      else{r.mid=best.mid;r.m=r.horiz?r.mid[0]:r.mid[1];r.grip=''}}
    vis.forEach(l=>{const r=R.get(l),sv=EL[ekey(l)];r.fixed=!!(sv&&sv.m!=null);
      if(r.generic){genericRoute(l,r,sv);return}
      const lim=r.horiz?H/2-6:W/2-10,cl=v=>Math.max(-lim,Math.min(lim,v));
      if(sv&&sv.a!=null)r.oa=cl(sv.a);if(sv&&sv.b!=null)r.ob=cl(sv.b);
      if(r.detour&&r.horiz){r.sx=r.ax+W/2;r.tx=r.bx+W/2;r.sy=r.ay+r.oa;r.ty=r.by+r.ob;r.lo=Math.max(r.sx,r.tx)+18;r.m=r.fixed?sv.m*S:r.lo+16}
      else if(r.detour){r.sy=r.ay+H/2;r.ty=r.by+H/2;r.sx=r.ax+r.oa;r.tx=r.bx+r.ob;r.lo=Math.max(r.sy,r.ty)+18;r.m=r.fixed?sv.m*S*1.3:r.lo+16}
      else if(r.horiz){r.sx=r.ax+r.s*W/2;r.tx=r.bx-r.s*W/2;r.sy=r.ay+r.oa;r.ty=r.by+r.ob;r.m=r.fixed?sv.m*S:(r.sx+r.tx)/2}
      else{r.sy=r.ay+r.s*H/2;r.ty=r.by-r.s*H/2;r.sx=r.ax+r.oa;r.tx=r.bx+r.ob;r.m=r.fixed?sv.m*S*1.3:(r.sy+r.ty)/2}});
    // Gateway links (a core above a switch: VRRP main / backup, or a plain core link): every link its own horizontal
    // lane between the cores and the switches, spaced to fit the room there, so no two lines share a segment.
    // Main links take the lanes nearest the switches, backup / plain links the band above. Per core and side the
    // farthest switch gets the highest lane of its group, so the lines nest instead of crossing.
    {const gws=[];
      vis.forEach(l=>{const r=R.get(l);if(r.generic||r.fixed||!r.vr||r.horiz)return;const gwA=l.a===r.gw,gx=gwA?r.sx:r.tx,sx=gwA?r.tx:r.sx;
        gws.push({l,r,gw:r.gw,band:r.vr==='main'?0:1,side:sx<gx?0:1,dist:Math.abs(sx-gx),top:Math.max(r.sy,r.ty),bot:Math.min(r.sy,r.ty)})});
      if(gws.length){
        gws.sort((p,q)=>p.band-q.band||(p.gw<q.gw?-1:p.gw>q.gw?1:0)||p.side-q.side||p.dist-q.dist);
        const room=Math.min(...gws.map(g=>g.top-g.bot)),slots=gws.length+2,gap=Math.max(5,Math.min(H*0.32,room/(slots+1)));
        let k=0,prevBand=0;
        gws.forEach(g=>{if(g.band!==prevBand){k++;prevBand=g.band}k++;g.r.m=g.top-k*gap;g.r.fixed=true})}}
    // place each free middle segment where it crosses / overlaps the fewest already-placed lines
    const segsFor=(r,m)=>r.horiz?[{h:1,at:r.sy,a:Math.min(r.sx,m),b:Math.max(r.sx,m)},{h:0,at:m,a:Math.min(r.sy,r.ty),b:Math.max(r.sy,r.ty)},{h:1,at:r.ty,a:Math.min(m,r.tx),b:Math.max(m,r.tx)}]
                                 :[{h:0,at:r.sx,a:Math.min(r.sy,m),b:Math.max(r.sy,m)},{h:1,at:m,a:Math.min(r.sx,r.tx),b:Math.max(r.sx,r.tx)},{h:0,at:r.tx,a:Math.min(m,r.ty),b:Math.max(m,r.ty)}];
    const placed=[];
    const boxes=D.nodes.map(n=>({id:n.id,x:X(n),y:Y(n)}));
    const cost=(ss,l)=>{let c=0;for(const s of ss){if(s.b-s.a<1)continue;
      for(const b of boxes){if(b.id===l.a||b.id===l.b)continue;
        if(s.h?(s.at>b.y-4&&s.at<b.y+H+4&&s.a<b.x+W&&s.b>b.x):(s.at>b.x-4&&s.at<b.x+W+4&&s.a<b.y+H&&s.b>b.y))c+=60}for(const t of placed){if(t.b-t.a<1)continue;
      if(s.h===t.h){if(Math.abs(s.at-t.at)<12&&Math.min(s.b,t.b)-Math.max(s.a,t.a)>-6)c+=40-Math.abs(s.at-t.at)}
      else{const H=s.h?s:t,V=s.h?t:s;if(V.at>H.a+2&&V.at<H.b-2&&H.at>V.a+2&&H.at<V.b-2)c+=10}}}return c};
    const ord=[...vis].sort((p,q)=>R.get(q).fixed-R.get(p).fixed||(q.members.length-p.members.length));
    ord.forEach(l=>{const r=R.get(l);
      if(!r.fixed){const span=r.horiz?[r.sx,r.tx]:[r.sy,r.ty],mn=r.detour?r.lo:Math.min(...span)+14,mx=r.detour?r.lo+160:Math.max(...span)-14,m0=r.m;
        let best=m0,bc=cost(segsFor(r,m0),l);
        if(bc>0&&mx>mn)for(let c=mn;c<=mx;c+=8){const v=cost(segsFor(r,c),l)+Math.abs(c-m0)/60;if(v<bc){bc=v;best=c}}
        r.m=best}
      placed.push(...(r.generic?r.segs:segsFor(r,r.m)))});
    vis.forEach(l=>{const r=R.get(l);if(r.generic)return;
      if(r.horiz){r.d=`M${r.sx},${r.sy}H${r.m}V${r.ty}H${r.tx}`;r.grip=`M${r.m},${r.sy}V${r.ty}`;r.mid=[r.m,(r.sy+r.ty)/2];
        r.gripA=`M${r.sx},${r.sy}H${r.m}`;r.gripB=`M${r.m},${r.ty}H${r.tx}`;r.hA=[(r.sx+r.m)/2,r.sy];r.hB=[(r.m+r.tx)/2,r.ty]}
      else{r.d=`M${r.sx},${r.sy}V${r.m}H${r.tx}V${r.ty}`;r.grip=`M${r.sx},${r.m}H${r.tx}`;r.mid=[(r.sx+r.tx)/2,r.m];
        r.gripA=`M${r.sx},${r.sy}V${r.m}`;r.gripB=`M${r.tx},${r.m}V${r.ty}`;r.hA=[r.sx,(r.sy+r.m)/2];r.hB=[r.tx,(r.m+r.ty)/2]}});
    vis.forEach(l=>{const r=R.get(l);if(!r.generic)r.P=parseD(r.d)});
  }
  // point list of a route: drop repeats and the middle of straight runs
  function simplify(pts){const P=pts.filter((q,i)=>i===0||q[0]!==pts[i-1][0]||q[1]!==pts[i-1][1]);
    for(let i=P.length-2;i>0;i--){const [a,b,c]=[P[i-1],P[i],P[i+1]];if((a[0]===b[0]&&b[0]===c[0])||(a[1]===b[1]&&b[1]===c[1]))P.splice(i,1)}return P}
  const parseD=d=>{const P=[];let x=0,y=0;(d.match(/[MLHV][^MLHV]*/g)||[]).forEach(t=>{const v=t.slice(1).split(/[ ,]+/).filter(Boolean).map(Number);
    if(t[0]==='H')x=v[0];else if(t[0]==='V')y=v[0];else{x=v[0];y=v[1]}P.push([x,y])});return simplify(P)};
  let dragEdge=null;
  function selectLink(l,fly){sel=l.id;selNode=null;drawEdges();showLink(l);
    if(fly)focusLink(l);
    if(!MOTION())return;
    if(l.kind!=='doc'){const ln=gE.querySelector('.e-sel .e-line');if(ln)gsap.fromTo(ln,{drawSVG:'50% 50%'},{drawSVG:'0% 100%',duration:.45,ease:'power3.out',clearProps:'strokeDasharray,strokeDashoffset'})}
    gsap.from([...gP.querySelectorAll('.e-sel g.mid.midf')],{opacity:0,duration:.22,stagger:.05,delay:.16,ease:'power1.out',clearProps:'opacity'})}
  // draw.io-style editing: grab any segment and move it across; the first / last segment slides that end along its switch
  function startSegDrag(e,l,k){e.stopPropagation();if(e.button)return;svg.setPointerCapture(e.pointerId);const r=R.get(l),key=ekey(l);
    dragEdge={l,part:'seg',k,key,moved:false,x:e.clientX,y:e.clientY,row:e.target.closest?.('[data-side]')?.dataset.side,orig:EL[key]?JSON.parse(JSON.stringify(EL[key])):null,P:r.P.map(p=>[...p])}}
  const sideOf=(n,[x,y])=>{const cx=X(n)+W/2,cy=Y(n)+H/2,d={T:Math.abs(y-(cy-H/2)),B:Math.abs(y-(cy+H/2)),L:Math.abs(x-(cx-W/2)),R:Math.abs(x-(cx+W/2))};
    return Object.keys(d).reduce((a,b)=>d[b]<d[a]?b:a)};
  // the drawn route as waypoints: sides, each end's slide, inner segment positions (x in spacing units, y in spacing*1.3)
  function toWP(l,P){const na=N[l.a],nb=N[l.b],A=P[0],B=P[P.length-1],sa=sideOf(na,A),sb=sideOf(nb,B);
    const off=(n,s,[x,y])=>Math.round(s==='T'||s==='B'?x-(X(n)+W/2):y-(Y(n)+H/2));
    const w=[];for(let k=1;k<P.length-2;k++){const v=P[k][0]===P[k+1][0];w.push(+(v?P[k][0]/S:P[k][1]/(S*1.3)).toFixed(2))}
    return{sa,sb,a:off(na,sa,A),b:off(nb,sb,B),w}}
  // a segment dragged level with its neighbour's neighbour makes a straight run: drop the zero-length pair
  function tidyWP(v){const vA=v.sa==='T'||v.sa==='B',vB=v.sb==='T'||v.sb==='B',w=[...v.w];
    for(let guard=0;guard<12;guard++){const n=w.length+2;let hit=-1;
      for(let j=1;j<=n-2;j++){const pv=j-1>=1?w[j-2]:null,nx=j+1<=n-2?w[j]:null;if(pv!=null&&nx!=null&&Math.abs(pv-nx)<.05){hit=j;break}}
      if(hit<0)break;w.splice(hit-1,2)}
    return{...v,w}}
  function startEdgeDrag(e,l,part='m'){e.stopPropagation();svg.setPointerCapture(e.pointerId);if(part==='sa'||part==='sb')NE[l[part==='sa'?'a':'b']]?.querySelector('.n-box')?.classList.add('e-drop');dragEdge={l,part,key:ekey(l),horiz:R.get(l).horiz,moved:false,x:e.clientX,y:e.clientY}}

  const pulses=new Map();   // link id -> tween, so a redraw resumes the pulse where it was
  function drawEdges(){const keep=svg.getAttribute('class')||'';svg.setAttribute('class','');
    const prog={};pulses.forEach((t,id)=>{prog[id]=t.progress();t.kill()});pulses.clear();gE.innerHTML='';gP.innerHTML='';gH.innerHTML='';const newPulses=[];
    const vis=links.filter(l=>opt.doc||l.kind!=='doc');layoutRoutes(vis);
    vis.forEach(l=>{
      const r=R.get(l),hl=linkHealth(l),kc='e-'+l.kind;
      const on=hover&&(l.a===hover||l.b===hover);
      const vs=VL?' v-'+vstate(l):'';
      const vm=l.vlan_check==='mismatch',ecls=`edge ${l.kind}${r.vr?' vr-'+r.vr:''}${vs}${hl==='bad'?' alarm':''}${vm?' vmis':''}${sel===l.id?' e-sel':''}${on?' on':''}${selNode&&(l.a===selNode||l.b===selNode)?' e-nsel':''}`;const g=mk('g',{class:ecls,'data-id':l.id});gE.appendChild(g);
      const gp=mk('g',{class:ecls+' lab','data-id':l.id});gP.appendChild(gp);gp.onclick=e=>{e.stopPropagation();selectLink(l)};gp.onpointerdown=e=>e.stopPropagation();
      if(hl==='bad')g.appendChild(mk('path',{class:'e-alarm',d:r.d,'stroke-width':9}));
      if(vm)g.appendChild(mk('path',{class:'e-vmis',d:r.d,'stroke-width':10}));   // VLANs differ between the two ends
      g.appendChild(mk('path',{class:'e-hit',d:r.d}));
      const w=l.kind==='trunk'?Math.min(2.5+l.members.length*.3,5):l.kind==='single'?2:1.6;
      const line=mk('path',{class:'e-line '+kc,d:r.d,'stroke-width':w,'stroke-dasharray':l.kind==='doc'?'7 6':''});g.appendChild(line);
      if(vs===' v-carry')g.appendChild(mk('path',{class:'e-vflow',d:r.d}));   // traffic dots along the VLAN path
      if(hl==='bad'&&MOTION()&&l.kind!=='doc'){
        const los=side=>l.members.some(m=>{const s=m[side+'_sfp'];return s&&(s.rx_los||(lanesOf(s)||[]).some(x=>x.rx_los))});
        const la=los('a'),lb=los('b'),runs=la||lb?[...(lb?[['ab',1]]:[]),...(la?[['ba',1]]:[])]:[['ab',0]];
        runs.forEach(([dir,dies])=>{const f=mk('path',{class:'e-flow'+(dies?'':' dim'),d:r.d});g.appendChild(f);let rp=null;
          if(dies){const [px,py]=dir==='ab'?[r.tx,r.ty]:[r.sx,r.sy];rp=mk('circle',{class:'e-ripple',cx:px,cy:py,r:3});g.appendChild(rp)}
          newPulses.push([l.id+dir,f,line,dir,dies,rp])})}
      const resetEdge=e=>{e.stopPropagation();delete EL[ekey(l)];api(TQ('/api/edge-layout'),{method:'PUT',body:JSON.stringify({[ekey(l)]:null})});drawEdges()};
      const P=r.P||[];
      if(opt.edit)for(let k=1;k<P.length;k++){const [x1,y1]=P[k-1],[x2,y2]=P[k],vert=x1===x2,ends=k===1||k===P.length-1;
        const sg=mk('path',{class:'e-grip'+(ends?' endg':''),d:`M${x1},${y1}L${x2},${y2}`,style:`cursor:${vert?'ew-resize':'ns-resize'}`});
        sg.appendChild(mk('title',{},(ends&&P.length>2?`Drag to slide this end along ${N[l[k===1?'a':'b']].host}.`:'Drag to move this segment.')+' Double-click to reset the link.'));
        sg.onpointerdown=e=>startSegDrag(e,l,k-1);sg.ondblclick=resetEdge;g.appendChild(sg)}
      // middle chip: trunk name, members x module, VLANs
      const name=l.trunk_a||l.trunk_b,vl=compress(l.vlans),mods=modules(l);
      const l1=name||(l.kind==='doc'?'Drawn link':'Link'),
            l2=[l.members.filter(m=>!m.missing).length>1?`${l.members.filter(m=>!m.missing).length} links`:'',mods.join(', '),l.unconfirmed?'not seen in LLDP':(l.kind==='doc'&&!l.unconfirmed?'far end not in inventory':'')].filter(Boolean).join(', '),
            l3=vl?'VLAN '+(vl.length>40?vl.slice(0,39)+'...':vl):'';
      // one label per link, read top to bottom: what it is, each end's ports and light, routing, then problems.
      // Each section follows its own toggle; a section after the first starts with a little extra space.
      const sh=h=>h.split('-').slice(0,2).join('-'),lines=[[['c-t1',l1]]],sect=rows=>{if(!rows.length)return;rows[0].gap=true;lines.push(...rows)};
      if(opt.labels){if(l2)lines.push([['c-t2',l2]]);if(l3)lines.push([['c-t2',l3]])}
      const showP=opt.ports!==false,showR=!!opt.optics,endRows=[];
      if(showP||showR)['a','b'].forEach(side=>{const e=endSummary(l.members,side);if(!e.ports)return;const host=['c-t2',sh(N[l[side]].host)+'  ',0];
        const qsfp=showR&&l.members.some(m=>lanesOf(m[side+'_sfp'])),head=[host];
        if(showP)head.push(['c-pv',e.ports,1]);
        if(qsfp){head.push(['c-t2','Rx per lane, dBm',2]);head.side=side;endRows.push(head);
          // QSFP: every lane of every port, each coloured by its own status
          l.members.forEach(m=>{const sf=m[side+'_sfp'],L=lanesOf(sf);if(!L)return;
            const row=[['c-t2','',0],['c-pv','p'+((m[side+'_port']||'').match(/\d+$/)||[''])[0],1]];
            L.forEach((ln,i)=>{row.push(['c-t2',(i?'   ':'')+'L'+ln.lane+' ',i?undefined:2]);row.push(['c-val c-'+laneHealth(ln.status),ln.rx_los?'LOS':ln.rx==null?'-':(+ln.rx).toFixed(1)])});
            row.side=side;endRows.push(row)})}
        else{if(showR&&e.rx)head.push(['c-t2','Rx ',2],['c-val c-'+e.h,e.rx]);head.side=side;endRows.push(head)}});
      sect(endRows);
      // OSPF has its own toggle: independent of Trunk / VLAN and of SFP power
      const ospfL=opt.ospf!==false?(l.ospf||[]).slice(0,3).map(o=>{const same=o.a_cost===o.b_cost;
        return [['c-t2','OSPF'+(o.vlan?' V'+o.vlan:'')+' cost '],[same?'c-cost c-ok':'c-cost c-warn',same?String(o.a_cost):`${o.a_cost} / ${o.b_cost}`],...(o.state?[]:[['c-wl c-warn','   no adjacency']])]}):[];
      sect(ospfL);
      const warn=[];
      if(opt.labels&&vm){if(l.vlan_only_a.length)warn.push([['c-wl c-warn','VLAN '+compress(l.vlan_only_a.join(','))+' only on '+sh(N[l.a].host)]]);
        if(l.vlan_only_b.length)warn.push([['c-wl c-warn','VLAN '+compress(l.vlan_only_b.join(','))+' only on '+sh(N[l.b].host)]])}
      {const ms=l.members.filter(m=>m.missing);if(ms.length)warn.push([['c-wl c-warn',`${ms.length} member${ms.length>1?'s':''} missing: ${portsLabel(ms.map(m=>m.a_port||m.b_port))}`]])}
      if(l.members.some(m=>m.blocked&&!m.missing))warn.push([['c-wl c-warn','STP blocked member']]);
      ['a','b'].forEach(e=>{const st=String(l['stp_'+e]||'').toUpperCase();if(l['trunk_'+e]&&st&&!st.includes('FORWARD')&&!st.includes('N/A'))
        warn.push([['c-wl c-warn',`STP ${st.split('/')[0].toLowerCase()} on ${sh(N[l[e]].host)}: trunk discarding`]])});
      sect(warn);
      if(lines.length>1||opt.labels){const mc=chip(gp,r.mid[0],r.mid[1],lines,{kind:vm?'k-vmis':'k-'+l.kind,cls:'mid midf'});
        // a port / power row opens the full optics of that end
        mc.addEventListener('click',ev=>{const row=ev.target.closest('[data-side]');if(!row)return;ev.stopPropagation();sel=l.id;selNode=null;drawEdges();showEnd(l,row.dataset.side)});
        mc.appendChild(mk('title',{},'Click a port row for the full optics of that end'))}
      if(name)chip(gp,r.mid[0],r.mid[1],[[['c-t1',l1]]],{kind:'k-'+l.kind,cls:'mid midc'});
      const ms=P.findIndex((q,i)=>i>0&&Math.min(P[i-1][0],q[0])-.5<=r.mid[0]&&r.mid[0]<=Math.max(P[i-1][0],q[0])+.5&&Math.min(P[i-1][1],q[1])-.5<=r.mid[1]&&r.mid[1]<=Math.max(P[i-1][1],q[1])+.5);
      gp.querySelectorAll('.mid').forEach(c=>{c.style.cursor=!opt.edit?'pointer':ms>0&&P[ms][0]===P[ms-1][0]?'ew-resize':'ns-resize';c.onpointerdown=e=>opt.edit&&ms>0?startSegDrag(e,l,ms-1):e.stopPropagation()});
      if(opt.edit&&sel===l.id){const lab=gp.querySelector('g.mid.midf'),lb=lab?lab.getBBox():null,ls=opt.lsize||1;
        for(let k=1;k<P.length;k++){const [x1,y1]=P[k-1],[x2,y2]=P[k],vert=x1===x2,len=Math.abs(x2-x1)+Math.abs(y2-y1);if(len<14)continue;
          let [hx,hy]=[(x1+x2)/2,(y1+y2)/2];
          if(k===ms&&lb&&lab.getBoundingClientRect().width>0){const half=(vert?lb.height:lb.width)*ls/2+10;if(len/2<half+6)continue;
            const sg=vert?Math.sign(y2-y1):Math.sign(x2-x1);if(vert)hy+=sg*half;else hx+=sg*half}
          gH.appendChild(mk('rect',{class:'e-handle',x:hx-4,y:hy-4,width:8,height:8}))}
        [['sa',r.sx,r.sy,'a'],['sb',r.tx,r.ty,'b']].forEach(([part,hx,hy,end])=>{const nn=N[l[end]],c=mk('g',{class:'e-endg'+(dragEdge&&dragEdge.part===part&&dragEdge.l===l?' on':''),
            style:`--dx:${(hx-(X(nn)+W/2)).toFixed(1)};--dy:${(hy-(Y(nn)+H/2)).toFixed(1)}`});
          const sq=mk('g',{class:'e-ends'});sq.append(mk('rect',{class:'e-endhit',x:hx-9,y:hy-9,width:18,height:18}),mk('rect',{class:'e-endh',x:hx-3.5,y:hy-3.5,width:7,height:7}));c.appendChild(sq);
          c.appendChild(mk('title',{},`Drag around ${N[l[end]].host} to connect on another side. Double-click for automatic.`));
          c.onpointerdown=e=>startEdgeDrag(e,l,part);
          c.ondblclick=e=>{e.stopPropagation();const k=ekey(l),v={...(EL[k]||{})};delete v[part];delete v[end];
            if(Object.keys(v).length)EL[k]=v;else delete EL[k];api(TQ('/api/edge-layout'),{method:'PUT',body:JSON.stringify({[k]:EL[k]||null})});drawEdges()};
          gH.appendChild(c)})}
      g.onpointerdown=e=>e.stopPropagation();
      g.onclick=e=>{e.stopPropagation();selectLink(l)}});svg.setAttribute('class',keep);scheduleDeclutter();
    // faulty fiber: a pulse of light runs from the sending switch. With LOS at the far end it fades out on the way
    // and a ring pings the switch that receives nothing; with low power it arrives, dimmer. Nothing else on the map moves.
    newPulses.forEach(([id,f,line,dir,dies,rp])=>{const len=line.getTotalLength(),dur=Math.max(1.4,len/170),stop=dies?.7:1,TL=.16,o={p:0};
      const draw=()=>{const h=Math.min(o.p,stop),t=Math.max(0,o.p-TL);if(t>=h){f.style.opacity=0;return}
        const [a,b]=dir==='ab'?[t,h]:[1-h,1-t];gsap.set(f,{drawSVG:`${a*100}% ${b*100}%`});
        f.style.opacity=dies?gsap.utils.clamp(0,1,(stop-t)/.32):.7};
      const tl=gsap.timeline({repeat:-1,repeatDelay:.45});
      tl.to(o,{p:stop+TL,duration:dur*(stop+TL),ease:'none',onUpdate:draw});
      if(rp)tl.fromTo(rp,{attr:{r:3},opacity:.95},{attr:{r:15},opacity:0,duration:.75,ease:'power2.out'},dur*stop);
      if(prog[id])tl.progress(prog[id]);pulses.set(id,tl)})}

  let dcRaf=0;
  function scheduleDeclutter(){if(!dcRaf)dcRaf=requestAnimationFrame(()=>{dcRaf=0;declutter()})}
  function declutter(){if(!vb)return;const ppu=svg.clientWidth/vb.w,PAD=5;
    const chips=[...gP.querySelectorAll('g.mid')];
    gP.querySelectorAll('.c-lead').forEach(x=>x.remove());
    chips.forEach(c=>{if(c._bx!=null)c.setAttribute('transform',`translate(${c._bx},${c._by})`)});
    const boxes=[...gN.querySelectorAll('.n-box')].map(b=>b.getBoundingClientRect());
    const placed=[],ov=(r,o)=>Math.max(0,Math.min(r.r,o.right+PAD)-Math.max(r.l,o.left-PAD))*Math.max(0,Math.min(r.b,o.bottom+PAD)-Math.max(r.t,o.top-PAD)),
      cost=r=>boxes.reduce((s,o)=>s+3*ov(r,o),0)+placed.reduce((s,o)=>s+ov(r,o),0);   // covering a switch counts 3x
    // candidate offsets (screen px), nearest first: the label stays as close to its link as it can,
    // searching outward far enough that a crowded spot still finds a free place
    const cand=[];for(let dy=-16;dy<=16;dy++)for(let dx=-8;dx<=8;dx++)cand.push([dx*30,dy*16]);
    cand.sort((p,q)=>Math.hypot(...p)-Math.hypot(...q));
    // largest labels first: they are hardest to fit, small ones slot in around them
    const vis=chips.map(c=>[c,c.getBoundingClientRect()]).filter(([,r])=>r.width&&r.height).sort((a,b)=>b[1].width*b[1].height-a[1].width*a[1].height);
    for(const [c,r0] of vis){let best=null,bc=Infinity;
      for(const [dx,dy] of cand){const r={l:r0.left+dx,r:r0.right+dx,t:r0.top+dy,b:r0.bottom+dy},k=cost(r);
        if(k<bc){bc=k;best=[dx,dy,r]}if(!k)break}   // first free spot wins; if none, the least covered one
      const [dx,dy,r]=best;
      if(dx||dy){c.setAttribute('transform',`translate(${c._bx+dx/ppu},${c._by+dy/ppu})`);
        // moved off its link: a thin leader ties it back to the link's middle
        if(Math.hypot(dx,dy)>24)c.parentNode.insertBefore(mk('path',{class:'mid c-lead',d:`M${c._bx},${c._by}L${c._bx+dx/ppu},${c._by+dy/ppu}`}),c)}
      placed.push({left:r.l,right:r.r,top:r.t,bottom:r.b})}}
  const NE={};
  D.nodes.forEach(n=>{const g=mk('g',{class:'node'}),c=mk('g',{class:'nc'});g.appendChild(c);
    const o=n.optics||{},alarm=n.known&&(o.bad||0)>0;
    // switch front panel, same look as the side-panel view: light grey face, vendor name in red, model,
    // power LED (ping), details, then the port panel
    if(n.known)g.classList.add('hw');
    c.appendChild(mk('rect',{class:'n-box'+(n.known?'':' ghost')+(alarm?' alarm':''),width:W,height:H,rx:6}));
    if(n.known){const led=mk('circle',{class:'n-led-'+(n.ping?(n.ping.up?'up':'down'):'na'),cx:W-9,cy:8.5,r:2.6});
      led.appendChild(mk('title',{},n.ping?(n.ping.up?`Ping: up ${n.ping.rtt||''}`:'Ping: no reply'):'Ping: not checked'));c.appendChild(led)}
    c.appendChild(mk('text',{class:'n-host',x:n.known?7:13,y:n.known?12:20},n.host));
    c.appendChild(mk('text',{class:'n-ov',x:W/2,y:H/2,'text-anchor':'middle','dominant-baseline':'central'},n.host));
    if(n.known){const t=mk('text',{class:'n-sub',x:7,y:23}),a=mk('a',{href:'https://'+n.id+'/',target:'_blank',rel:'noopener',class:'n-ip'});
      a.appendChild(mk('tspan',{},n.id));a.appendChild(mk('title',{},`Open https://${n.id}/ (mgmt ${n.mgmt||'-'})`));
      a.onpointerdown=e=>e.stopPropagation();a.onclick=e=>e.stopPropagation();
      const nl=links.filter(l=>l.kind!=='doc'&&(l.a===n.id||l.b===n.id)).length;
      t.append(a,mk('tspan',{class:'n-rl'},`  · ${nl} link${nl===1?'':'s'}`));c.appendChild(t)}
    else c.appendChild(mk('text',{class:'n-sub',x:13,y:38},`${n.mgmt||'no IP'}  not in inventory`));
    if(n.known){const nl=links.filter(l=>l.kind!=='doc'&&(l.a===n.id||l.b===n.id)).length;
      // optics counts on the right, the port panel below shows where they are
      if(n.sfp_total){const oc=mk('text',{class:'n-meta','text-anchor':'end',x:W-7,y:23});
        [['ok','n-ok'],['warn','n-warn'],['bad','n-bad']].forEach(([h,cl],i)=>{oc.appendChild(mk('tspan',{class:cl},(i?'  ':'')+'●'));oc.appendChild(mk('tspan',{},` ${o[h]||0}`))});c.appendChild(oc)}
      // the switch's real faceplate (same drawing as the side panel / device page), scaled into the card:
      // frames, port numbers, linked ports in their optics health, the rest up / down from the latest poll
      const svgTxt=frontPanel(n,null,links,N),inner=(svgTxt.match(/<svg[^>]*>([\s\S]*?)<\/svg>/)||[,''])[1],
        fp=mk('g',{class:'n-face',transform:`translate(2,${H-2-86*(W-4)/400}) scale(${(W-4)/400})`});
      fp.innerHTML=inner;c.appendChild(fp)}
    g.appendChild(mk('title',{},n.known?`${n.host} (${n.role})\nloopback ${n.id}\noptics on linked ports: ${o.ok||0} OK, ${o.warn||0} HIGH, ${o.bad||0} LOW/LOS`:n.host));
    gN.appendChild(g);NE[n.id]=g;
    // long host names shrink to fit between the badge and the power LED
    {const ht=c.querySelector('.n-host'),room=n.known?W-22:W-26,len=ht.getComputedTextLength();if(len>room)ht.style.fontSize=Math.max(10,13*room/len).toFixed(2)+'px'}
    g.onpointerenter=()=>{hover=n.id;focus()};g.onpointerleave=()=>{hover=null;focus()};
    let drag=null,tap=null;g.onpointerdown=e=>{if(!opt.edit){tap={x:e.clientX,y:e.clientY};return}e.stopPropagation();g.setPointerCapture(e.pointerId);const p=pt(e);drag={dx:p.x-X(n),dy:p.y-Y(n),moved:false}};
    g.onpointermove=e=>{if(!drag)return;const p=pt(e);
      const nx=Math.round((p.x-drag.dx-(n._ox||0))/S/10)*10,ny=Math.round((p.y-drag.dy-(n._oy||0))/(S*1.3)/10)*10;
      if(nx===n.x&&ny===n.y)return;n.x=nx;n.y=ny;drag.moved=true;place(n);drawEdges()};
    g.onpointerup=e=>{if(tap){const t=tap;tap=null;if(Math.abs(e.clientX-t.x)+Math.abs(e.clientY-t.y)<5){e.stopPropagation();pan=null;svg.classList.remove('panning');showNode(n)}return}
      if(!drag)return;const m=drag.moved;drag=null;
      if(m){api(TQ('/api/layout'),{method:'PUT',body:JSON.stringify({[n.host]:{x:n.x,y:n.y}})}).catch(e=>toast(e.message));relax();D.nodes.forEach(place);drawEdges()}else showNode(n)}});
  const place=n=>NE[n.id].setAttribute('transform',`translate(${X(n)},${Y(n)})`);
  // K: how much a card may grow when zoomed out. Spacing is solved for that size, so enlarged
  // cards never touch; zooming in shrinks them back to 1x inside the same gaps.
  let K=1;
  function relaxOnce(){const CW=W*K+110,CH=H*K+80;   // gaps leave room for the link labels between cardsD.nodes.forEach(n=>{n._ox=0;n._oy=0});
    for(let it=0;it<120;it++){let moved=false;
      for(let i=0;i<D.nodes.length;i++)for(let j=i+1;j<D.nodes.length;j++){const a=D.nodes[i],b=D.nodes[j];
        const dx=X(b)-X(a),dy=Y(b)-Y(a),ox=CW-Math.abs(dx),oy=CH-Math.abs(dy);
        if(ox>0&&oy>0){moved=true;if(ox/CW<oy/CH){const d=(dx>=0?1:-1)*ox/2;a._ox-=d;b._ox+=d}else{const d=(dy>=0?1:-1)*oy/2;a._oy-=d;b._oy+=d}}}
      if(!moved)break}}
  const fitPPU=()=>{const xs=D.nodes.map(X),ys=D.nodes.map(Y),w=Math.max(...xs)-Math.min(...xs)+W*K+120,h=Math.max(...ys)-Math.min(...ys)+H*K+120;
    return Math.min(svg.clientWidth/w,svg.clientHeight/h)};
  const NK=ppu=>Math.min(2.3,Math.max(1,0.95/ppu));   // card scale for a zoom level: readable at ~12px host text
  function relax(){K=1;for(let i=0;i<4;i++){relaxOnce();const k=NK(fitPPU());if(Math.abs(k-K)<.05)break;K=k}relaxOnce()}
  relax();
  function focus(){svg.classList.toggle('focus',!!hover);
    const rel=new Set(hover?[hover,...links.filter(l=>l.a===hover||l.b===hover).flatMap(l=>[l.a,l.b])]:[]);
    D.nodes.forEach(n=>NE[n.id].classList.toggle('on',rel.has(n.id)));
    drawEdges()}
  function applyOpts(){const sc=opt.scope||'sel';svg.classList.toggle('scope-sel',sc==='sel');svg.classList.toggle('scope-alarm',sc==='alarm');
    const zh=$('#zhint');if(zh){zh.classList.toggle('edit',!!opt.edit);zh.textContent=opt.edit?'Edit mode: drag switches and link segments. Esc cancels a drag.':sc==='all'?'Scroll to zoom, drag to pan.':'Click a link or switch to show its labels. Scroll to zoom.'}
svg.classList.toggle('hide-labels',!opt.labels);svg.classList.toggle('hide-ports',opt.ports===false);svg.classList.toggle('hide-optics',!opt.optics);svg.classList.toggle('hide-doc',!opt.doc);svg.style.setProperty('--ls',opt.lsize||1);svg.classList.toggle('editing',!!opt.edit);document.body.classList.toggle('face-black',opt.face==='black');svg.parentElement.classList.toggle('editing',!!opt.edit)}
  D.nodes.forEach(place);applyOpts();drawEdges();
  function intro(){if(!MOTION())return;
    const nodes=[...gN.children].sort((a,b)=>a.getBBox().y-b.getBBox().y);
    const lines=[...gE.querySelectorAll('.edge:not(.doc) .e-line')];
    const rest=[...gE.querySelectorAll('.e-alarm,.edge.doc .e-line'),...gP.querySelectorAll('g.mid')];
    gsap.timeline({defaults:{ease:'power2.out'}})
      .from(nodes,{opacity:0,duration:.35,stagger:.025,clearProps:'opacity'})
      .fromTo(lines,{drawSVG:'0%'},{drawSVG:'100%',duration:.6,stagger:.02,ease:'power1.inOut',clearProps:'strokeDasharray,strokeDashoffset'},.15)
      .from(rest,{opacity:0,duration:.35,clearProps:'opacity'},'-=.25')}

  // pan / zoom with level of detail
  let vb;const setVB=()=>{svg.setAttribute('viewBox',`${vb.x} ${vb.y} ${vb.w} ${vb.h}`);
    const ppu=svg.clientWidth/vb.w;svg.classList.toggle('lod-1',ppu<.62);svg.classList.toggle('lod-2',ppu>=.62&&ppu<.85);
    const ov=Math.min(22,Math.max(13,10/ppu));svg.style.setProperty('--ov',ov+'px');svg.style.setProperty('--k',(ov/12).toFixed(3));svg.style.setProperty('--kc',Math.min(1.45,Math.max(1,ov/12*.7)).toFixed(3));
    svg.style.setProperty('--hs',Math.max(.5,1/ppu).toFixed(3));svg.style.setProperty('--nk',Math.min(K,NK(ppu)).toFixed(3));scheduleDeclutter()};
  let cam=null;
  const flyTo=(to,dur=.7)=>{if(cam)cam.kill();if(!vb||!MOTION()){vb={...to};setVB();return}
    const o={...vb};cam=gsap.to(o,{...to,duration:dur,ease:'power3.inOut',onUpdate:()=>{vb={...o};setVB()}})};
  const box=(x0,y0,x1,y1)=>{const r=svg.clientWidth/svg.clientHeight,w=Math.max(x1-x0,(y1-y0)*r),h=w/r;return{x:(x0+x1-w)/2,y:(y0+y1-h)/2,w,h}};
  const fit=anim=>{const xs=D.nodes.map(X),ys=D.nodes.map(Y),mx=W*(K-1)/2+50,my=H*(K-1)/2+50,t=box(Math.min(...xs)-mx,Math.min(...ys)-my,Math.max(...xs)+W+mx,Math.max(...ys)+H+my);
    if(anim===true)flyTo(t);else{vb=t;setVB()}};
  fit();$('#fitBtn').onclick=()=>fit(true);
  function focusLink(l){const r=R.get(l);if(!r)return;const xs=[r.sx,r.tx],ys=[r.sy,r.ty];(r.horiz?xs:ys).push(r.m);
    const cx=(Math.min(...xs)+Math.max(...xs))/2,cy=(Math.min(...ys)+Math.max(...ys))/2,rt=svg.clientWidth/svg.clientHeight;
    const w=Math.max(Math.max(...xs)-Math.min(...xs)+W*2+120,(Math.max(...ys)-Math.min(...ys)+H*2+120)*rt,svg.clientWidth/1.05);
    flyTo({x:cx-w/2,y:cy-w/rt/2,w,h:w/rt})}
  const pt=e=>{const p=svg.createSVGPoint();p.x=e.clientX;p.y=e.clientY;return p.matrixTransform(root.getScreenCTM().inverse())};
  svg.onwheel=e=>{e.preventDefault();if(cam)cam.kill();const p=pt(e),z=e.deltaY>0?1.12:.89;vb={x:p.x-(p.x-vb.x)*z,y:p.y-(p.y-vb.y)*z,w:vb.w*z,h:vb.h*z};setVB()};
  // touch: two-finger pinch zoom + pan, double-tap = Fit (helper in index.html)
  touchZoom(svg,()=>vb&&[vb.x,vb.y,vb.w,vb.h],v=>{if(cam)cam.kill();vb={x:v[0],y:v[1],w:v[2],h:v[3]};setVB()},()=>fit(true));
  let pan=null;svg.onpointerdown=e=>{if(cam)cam.kill();pan={x:e.clientX,y:e.clientY,vb:{...vb},moved:false};svg.classList.add('panning')};
  let raf=0;
  svg.onpointermove=e=>{if(dragEdge){const p=pt(e),d=dragEdge;if(Math.abs(e.clientX-d.x)+Math.abs(e.clientY-d.y)>3)d.moved=true;if(!d.moved)return;
      if(d.part==='seg'){if(!d.base)d.base=toWP(d.l,d.P);const cur=JSON.parse(JSON.stringify(d.base)),P=d.P,k=d.k,n=P.length-1,vert=P[k][0]===P[k+1][0];
        let c=Math.round((vert?p.x:p.y)/4)*4;
        const posOf=j=>j<0||j>=n?null:(P[j][0]===P[j+1][0]?P[j][0]:P[j][1]);
        for(const j of [k-2,k+2]){const q=posOf(j);if(q!=null&&Math.abs(c-q)<7)c=q}   // snap level with the segment two away: straightens the run
        const node=e=>N[d.l[e]],ctr=(e,s)=>s==='T'||s==='B'?X(node(e))+W/2:Y(node(e))+H/2;
        if(n===1){const dl=c-posOf(0);cur.a+=dl;cur.b+=dl}
        else if(k===0)cur.a=Math.round(c-ctr('a',cur.sa));
        else if(k===n-1)cur.b=Math.round(c-ctr('b',cur.sb));
        else cur.w[k-1]=+(vert?c/S:c/(S*1.3)).toFixed(2);
        EL[d.key]=cur;if(!raf)raf=requestAnimationFrame(()=>{raf=0;drawEdges()});return}
      const cur={...(EL[d.key]||{})};
      if(d.part==='m')cur.m=d.horiz?Math.round(p.x/S):Math.round(p.y/(S*1.3));
      else if(d.part==='sa'||d.part==='sb'){const end=d.part==='sa'?'a':'b',n=N[d.l[end]],cx=X(n)+W/2,cy=Y(n)+H/2,dx=p.x-cx,dy=p.y-cy;
        const nk=+getComputedStyle(svg).getPropertyValue('--nk')||1,sn=v=>Math.round(v/nk/4)*4,was=cur[d.part];if(Math.abs(dx)/(W/2)>Math.abs(dy)/(H/2)){cur[d.part]=dx>0?'R':'L';cur[end]=sn(dy)}else{cur[d.part]=dy>0?'B':'T';cur[end]=sn(dx)}
        delete cur.m;if(cur.w&&cur[d.part]!==was)delete cur.w}
      else{const r=R.get(d.l),cx=d.part==='a'?r.ax:r.bx,cy=d.part==='a'?r.ay:r.by;cur[d.part]=Math.round(r.horiz?p.y-cy:p.x-cx)}
      EL[d.key]=cur;if(!raf)raf=requestAnimationFrame(()=>{raf=0;drawEdges()});return}
    if(!pan)return;const s=vb.w/svg.clientWidth;if(Math.abs(e.clientX-pan.x)+Math.abs(e.clientY-pan.y)>3)pan.moved=true;vb.x=pan.vb.x-(e.clientX-pan.x)*s;vb.y=pan.vb.y-(e.clientY-pan.y)*s;setVB()};
  svg.onpointerup=()=>{if(dragEdge){const d=dragEdge;dragEdge=null;svg.querySelectorAll('.e-drop').forEach(b=>b.classList.remove('e-drop'));
      if(d.moved&&EL[d.key]&&Array.isArray(EL[d.key].w))EL[d.key]=tidyWP(EL[d.key]);if(d.moved)drawEdges();
      if(d.moved)api(TQ('/api/edge-layout'),{method:'PUT',body:JSON.stringify({[d.key]:EL[d.key]})}).catch(e=>toast(e.message));
      else if(d.row){sel=d.l.id;selNode=null;drawEdges();showEnd(d.l,d.row)}else selectLink(d.l);return}
    svg.classList.remove('panning');if(pan&&!pan.moved&&(sel||selNode)){sel=null;selNode=null;drawEdges();showSummary()}pan=null};

  // a pan released outside the map (over the panel, past the edge) still ends the pan
  if(window._panUp)window.removeEventListener('pointerup',window._panUp);
  window._panUp=()=>{if(pan){pan=null;svg.classList.remove('panning')}};window.addEventListener('pointerup',window._panUp);
  // Esc while dragging a link: put it back as it was
  if(window._edgeEsc)document.removeEventListener('keydown',window._edgeEsc);
  window._edgeEsc=e=>{if(e.key!=='Escape'||!dragEdge)return;const d=dragEdge;dragEdge=null;if(d.orig)EL[d.key]=d.orig;else delete EL[d.key];
    svg.querySelectorAll('.e-drop').forEach(b=>b.classList.remove('e-drop'));drawEdges()};
  document.addEventListener('keydown',window._edgeEsc);
  /* inspector */
  const insp=$('#insp'),name=id=>N[id]?.known?devLink(id):esc(N[id]?.host||id);
  const sfpCell=s=>powerCell(s,'rx');
  function showSummary(){if(VL)return showVlan();
    const live=links.filter(l=>l.kind!=='doc'),tot={ok:0,warn:0,bad:0};D.nodes.forEach(n=>{for(const h in tot)tot[h]+=n.optics?.[h]||0});
    const alarms=links.filter(l=>linkHealth(l)==='bad').sort((a,b)=>(b.kind!=='doc')-(a.kind!=='doc'));
    insp.innerHTML=`<h2>Network</h2><p class="muted" style="margin:0 0 12px;font-size:13px">Click a switch or link for details. Hover a switch to isolate its links.</p>
      <div id="livebox"></div>
      <div class="stat"><div><b>${D.nodes.filter(n=>n.known).length}</b><span>switches</span></div><div><b>${live.length}</b><span>live links</span></div><div><b>${links.length-live.length}</b><span>drawn only</span></div></div>
      <h3>Optics on linked ports</h3>
      <div class="stat"><div><b class="ok">${tot.ok}</b><span>OK</span></div><div><b class="warn">${tot.warn}</b><span>HIGH alarm</span></div><div><b class="bad">${tot.bad}</b><span>LOW / LOS</span></div></div>
      ${(()=>{const vl=links.filter(l=>l.vlan_check==='mismatch');return `<h3>Trunks with different VLANs on each end</h3><div class="alist">${vl.length?vl.map(l=>`<button data-id="${l.id}"><b>${esc(N[l.a].host)} to ${esc(N[l.b].host)}</b><small>${l.vlan_only_a.length?`only ${esc(N[l.a].host)}: <span class="warn">${esc(compress(l.vlan_only_a.join(',')))}</span> `:''}${l.vlan_only_b.length?`only ${esc(N[l.b].host)}: <span class="warn">${esc(compress(l.vlan_only_b.join(',')))}</span>`:''}</small></button>`).join(''):'<p class="muted">None. Every compared trunk carries the same VLANs on both ends.</p>'}</div>`})()}
      <h3>Links with LOW / LOS optics</h3><div class="alist">${alarms.length?alarms.map(l=>{const bad=l.members.flatMap(m=>[[l.a,m.a_port,m.a_sfp],[l.b,m.b_port,m.b_sfp]]).filter(([,,s])=>s?.health==='bad');
        return `<button data-id="${l.id}"><b>${esc(N[l.a].host)} to ${esc(N[l.b].host)}</b><small>${esc(l.trunk_a||l.trunk_b||'link')}: ${bad.map(([id,p,s])=>`${esc(N[id].host.split('-').slice(0,2).join('-'))} ${esc(p)} ${s.rx==null?'LOS':fmt(s.rx)+' dBm'}`).join(', ')}</small></button>`}).join(''):'<p class="muted">None</p>'}</div>
      <h3>Legend</h3><div class="lg"><i style="background:var(--dg-trunk);height:4px"></i>Trunk (LACP), width grows with member count
        <i style="background:var(--dg-single)"></i>Single link<i class="d"></i>In the drawing but not seen in LLDP
        <i class="c" style="background:var(--dg-ok)"></i>Rx OK<i class="c" style="background:var(--dg-warn)"></i>Rx/Tx above HIGH threshold<i class="c" style="background:var(--dg-bad)"></i>Rx LOW or loss of signal<i style="background:repeating-linear-gradient(90deg,var(--dg-warn) 0 2px,transparent 2px 6px);height:4px"></i>VLANs differ between the two ends</div>
      <h3>Data</h3><div class="files"><div><span>Layout: ${esc(D.diagram_file||'none')}</span><button onclick="impDio.click()">Replace</button></div>
        <div><span>SFP readings</span><button onclick="impSfp.click()">Import CSV</button></div>
        <div><span>Diagram with live links</span><a href="/api/diagram.drawio"><button class="primary">Export .drawio</button></a></div></div>
      <input type="file" id="impDio" accept=".drawio,.xml" hidden><input type="file" id="impSfp" accept=".csv" hidden>`;
    insp.querySelectorAll('.alist button').forEach(b=>b.onclick=()=>selectLink(links.find(x=>x.id===b.dataset.id),true));
    renderLive(LIVE);panelIn();
    $('#impDio').onchange=e=>upload(e.target.files[0],'/api/import-drawio',r=>`Diagram imported: ${r.nodes} boxes, ${r.links} links`);
    $('#impSfp').onchange=e=>upload(e.target.files[0],'/api/import-sfp',r=>`Optics imported: ${r.rows} SFPs on ${r.switches} switches`+(r.unknown_switches.length?` (unknown: ${r.unknown_switches.join(', ')})`:''));
  }
  const back=`<button style="float:right" id="ib">Back</button>`;
  let ptl=null;
  const panelIn=()=>{if(ptl){ptl.progress(1).kill();ptl=null}if(!MOTION())return null;
    insp.scrollTop=0;ptl=gsap.timeline();
    ptl.from([...insp.children],{autoAlpha:0,y:6,duration:.24,stagger:.022,ease:'power2.out',clearProps:'opacity,visibility,transform'},0);return ptl};
  const wireBack=()=>{$('#ib').onclick=()=>{sel=null;selNode=null;drawEdges();showSummary()};panelIn()};
  function showEnd(l,side){
    const ot=side==='a'?'b':'a',me=N[l[side]],far=N[l[ot]];
    const f1=v=>v==null?'-':(+v).toFixed(1),f2=v=>v==null?'-':(+v).toFixed(2),f3=v=>v==null?'-':(+v).toFixed(3);
    const rx=o=>o.rx_los?'<b class="bad">LOS</b>':`<b class="${laneHealth(o.status)}">${f2(o.rx)}</b>`;
    const tx=o=>o.tx_off?'OFF':f2(o.tx);
    const ports=l.members.map(m=>({port:m[side+'_port'],peer:m[ot+'_port'],s:m[side+'_sfp'],blocked:m.blocked}));
    const card=p=>{const s=p.s;
      if(!s)return `<div class="pcard"><div class="ph"><b class="mono">${esc(p.port)}</b><span class="muted">to ${esc(far.host)} ${esc(p.peer||'')}</span></div><p class="muted" style="margin:6px 0 0">No optics reading for this port (copper, DAC or no DDM).</p></div>`;
      const L=lanesOf(s);
      return `<div class="pcard"><div class="ph"><b class="mono">${esc(p.port)}</b><span class="muted">to ${esc(far.host)} ${esc(p.peer||'')}</span><span class="sev ${s.health==='bad'?'high':s.health==='warn'?'med':''}" style="margin-left:auto${s.health==='ok'?';color:var(--ok)':''}">${esc(s.health==='bad'?'LOW/LOS':s.health==='warn'?'HIGH':s.health==='ok'?'OK':'no DDM')}</span></div>
        <dl class="meta" style="grid-template-columns:repeat(3,1fr);margin-top:8px">
          <div><dt>Module</dt><dd>${esc(s.module||'-')}</dd></div><div><dt>Part</dt><dd class="mono" style="font-weight:400">${esc(s.part||'-')}</dd></div><div><dt>Description</dt><dd style="font-weight:400">${esc(s.description||'-')}</dd></div>
          <div><dt>Temp</dt><dd>${f1(s.temp)} °C</dd></div><div><dt>Voltage</dt><dd>${f3(s.voltage)} V</dd></div><div><dt>${L?'Lanes':'Bias'}</dt><dd>${L?L.length:f1(s.bias)+' mA'}</dd></div></dl>
        <table class="mtab" style="margin-top:8px"><thead><tr>${L?'<th>Lane</th>':''}<th>Rx dBm</th><th>Tx dBm</th><th>Bias mA</th><th>Status</th></tr></thead><tbody>${
          (L||[s]).map(o=>`<tr>${L?`<td class="muted">L${o.lane}</td>`:''}<td>${rx(o)}</td><td>${tx(o)}</td><td>${f1(o.bias)}</td><td style="font-size:12px">${esc(o.status||'')}</td></tr>`).join('')}</tbody></table>
        ${p.blocked?'<p class="warn" style="margin:6px 0 0;font-size:12.5px">STP blocked on this member</p>':''}</div>`};
    insp.innerHTML=`${back}<h2>${me.known?devLink(me.id):esc(me.host)}</h2>
      <p class="muted" style="margin:4px 0 4px;font-size:13px">${esc(l['trunk_'+side]||l['trunk_'+ot]||'Link')} to ${esc(far.host)}, ${ports.length} port${ports.length>1?'s':''}</p>
      <div class="bar" style="margin:8px 0 12px"><button id="endFlip">Show ${esc(far.host)} end</button><button id="endLink">Whole link</button></div>
      ${ports.map(card).join('')}`;
    $('#endFlip').onclick=()=>showEnd(l,ot);$('#endLink').onclick=()=>showLink(l);wireBack()}
  function showLink(l){
    const al=l.members.flatMap(m=>[[l.a,m.a_port,m.a_sfp],[l.b,m.b_port,m.b_sfp]]).filter(([,,s])=>s&&s.health!=='ok'&&s.health!=='na');
    const seen=l.members.filter(m=>!m.missing),miss=l.members.filter(m=>m.missing);
    insp.innerHTML=`${back}<h2>${name(l.a)} ${N[l.a]?.known?`<span class="iph">${ipLink(l.a)}</span>`:''}<br><span class="muted" style="font-weight:400">to</span> ${name(l.b)} ${N[l.b]?.known?`<span class="iph">${ipLink(l.b)}</span>`:''}</h2>
      <p class="muted" style="margin:6px 0 12px;font-size:13px">${l.kind==='doc'?(l.unconfirmed?'Drawn in the diagram but not seen in LLDP now.':'From the diagram only. Far end is not in the inventory.'):`${seen.length} member link${seen.length===1?'':'s'} seen by LLDP.`}</p>
      ${miss.length?`<div class="missbox"><b>${miss.length} configured member${miss.length>1?'s':''} not seen by LLDP</b>${miss.map(m=>`<div class="mono">${esc(m.a_port||'?')} <span class="muted">to</span> ${esc(m.b_port||'?')}${m.blocked?' <span class="muted">STP blocked</span>':''}</div>`).join('')}<small>In the trunk config on ${miss.some(m=>m.a_port)&&miss.some(m=>m.b_port)?'both ends':'one end'}, but LLDP sees no neighbour on ${miss.length>1?'them':'it'}: link down, LLDP off, or cabled elsewhere. Pairing is by port order.</small></div>`:''}
      ${l.vrrp?`<p style="margin:0 0 10px"><span class="vr-badge ${esc(l.vrrp.role)}">${l.vrrp.role==='main'?'MAIN gateway':l.vrrp.role==='backup'?'BACKUP gateway':'gateway'}</span> <span class="muted" style="font-size:12.5px">${esc(N[l.vrrp.gw]?.host||l.vrrp.gw)} is VRRP ${esc(l.vrrp.state)} for ${esc(N[l.vrrp.sw]?.host||l.vrrp.sw)} · ${esc(l.vrrp.interface)} · VRID ${esc(l.vrrp.vrid)} · priority ${esc(l.vrrp.priority)} · VIP ${esc(l.vrrp.vrip)}</span></p>`:''}
      <dl class="meta" style="grid-template-columns:1fr">
        ${l.trunk_a?`<div><dt>${esc(N[l.a].host)} trunk</dt><dd>${esc(l.trunk_a)} <span class="muted" style="font-weight:400">${esc(l.stp_a||'')}</span></dd></div>`:''}
        ${l.trunk_b?`<div><dt>${esc(N[l.b].host)} trunk</dt><dd>${esc(l.trunk_b)} <span class="muted" style="font-weight:400">${esc(l.stp_b||'')}</span></dd></div>`:''}
        ${l.vlan_check==='match'?`<div><dt>Allowed VLANs (same on both ends)</dt><dd class="mono" style="font-weight:400">${esc(compress(l.vlans))}</dd></div>`
          :l.vlan_check==='mismatch'?`<div><dt>VLANs on both ends</dt><dd class="mono" style="font-weight:400">${esc(compress(l.vlans_a.split(',').filter(v=>l.vlans_b.split(',').includes(v)).join(',')))||'-'}</dd></div>
            ${l.vlan_only_a.length?`<div><dt class="warn">Only on ${esc(N[l.a].host)} (${esc(l.trunk_a)}), will not cross</dt><dd class="mono warn">${esc(compress(l.vlan_only_a.join(',')))}</dd></div>`:''}
            ${l.vlan_only_b.length?`<div><dt class="warn">Only on ${esc(N[l.b].host)} (${esc(l.trunk_b)}), will not cross</dt><dd class="mono warn">${esc(compress(l.vlan_only_b.join(',')))}</dd></div>`:''}`
          :l.vlans?`<div><dt>Allowed VLANs</dt><dd class="mono" style="font-weight:400">${esc(compress(l.vlans))}</dd><dd class="muted" style="font-weight:400;font-size:12px">Only one end is a PO trunk, so the other end cannot be compared.</dd></div>`:''}
        <div><dt>Transceivers</dt><dd style="font-weight:400">${esc(modules(l).join(', ')||'No DDM data for these ports')}</dd></div></dl>
      ${ospfBlock(l)}${bundleBlock(l)}
      ${al.length?`<h3>Alarms</h3>`+al.map(([id,p,s])=>`<div style="font-size:13px;padding:5px 0;border-bottom:1px solid var(--line)"><span class="sev ${s.health==='bad'?'high':'med'}">${s.health==='bad'?'LOW/LOS':'HIGH'}</span> ${esc(N[id].host)} ${esc(p)}<br><span class="muted">${esc(s.status)}, ${s.temp??'-'} °C, part ${esc(s.part)}</span></div>`).join(''):''}`;
    wireBack();fanOut()}
  // OSPF adjacencies that ride this link: VLAN interface, cost each way, neighbour state
  function ospfBlock(l){const os=l.ospf||[];if(!os.length)return'';const sh=id=>esc(N[id].host.split('-').slice(0,2).join('-'));
    const diff=os.some(o=>o.a_cost!==o.b_cost);
    return `<h3>OSPF over this link</h3>${os.map(o=>{const c=o.a_cost!==o.b_cost?'warn':'ok';
      return `<div class="osr"><div class="osh"><b>${o.vlan?'VLAN '+o.vlan:'VLAN ?'}</b><span class="muted mono">${esc(o.subnet)}</span>
          ${o.state?`<span class="ok">${esc(o.state)}</span>`:'<span class="warn">no adjacency</span>'}</div>
        <div class="osc"><div><span class="muted">${sh(l.a)}</span><b class="mono ${c}">${esc(String(o.a_cost))}</b><small>${esc(o.a_if)}</small></div><i></i>
          <div><span class="muted">${sh(l.b)}</span><b class="mono ${c}">${esc(String(o.b_cost))}</b><small>${esc(o.b_if)}</small></div></div></div>`}).join('')}
      ${diff?'<p class="warn" style="font-size:12px;margin:6px 0 0">Costs differ between the two ends, so traffic may take a different path in each direction.</p>':''}`}
  // port-channel members fanned out: one wire per member, every lane's Rx as a bar (-20 to +2 dBm)
  function bundleBlock(l){if(!l.members.length)return'';
    const sh=id=>esc(N[id].host.split('-').slice(0,2).join('-')),W=v=>v==null?0:Math.max(.04,Math.min(1,(+v+20)/22));
    const lanes=(s,side)=>{if(!s)return'<div class="md">no DDM data</div>';const L=lanesOf(s)||[{...s,lane:null}];
      return L.map(x=>{const h=x.lane!=null?laneHealth(x.status):s.health,los=x.rx_los,val=los?'LOS':fmt(x.rx),
        lab=`<span class="muted">${x.lane!=null?'L'+x.lane:'Rx'}</span>`,bar=`<span class="pbar"><i class="${h}${los?' los':''}" style="transform:scaleX(${los?0:W(x.rx)})"></i></span>`,
        num=`<b class="${h}${los?' los':''}"${!los&&x.rx!=null?` data-v="${(+x.rx).toFixed(2)}"`:''}>${val}</b>`;
        return `<div class="ln" title="Rx ${val} dBm, Tx ${x.tx_off?'OFF':fmt(x.tx)} dBm${x.status?', '+esc(x.status):''}">${side==='a'?lab+bar+num:num+bar+lab}</div>`}).join('')};
    const end=(m,side)=>{const s=m[side+'_sfp'];if(!m[side+'_port'])return `<div class="bm-e ${side}"><div class="pt"><span class="muted">no port</span></div><div class="md">not in this end's trunk</div></div>`;return `<div class="bm-e ${side}"><div class="pt"><span>${esc(m[side+'_port'])}</span>${s&&s.temp!=null?`<span class="muted" style="font-weight:400">${(+s.temp).toFixed(0)} °C</span>`:''}</div>
      ${s&&s.module?`<div class="md" title="${esc(s.module)} ${esc(s.part||'')}">${esc(s.module.replace('SFP/SFP+ ',''))}</div>`:''}${lanes(s,side)}</div>`};
    const worst=m=>{let h='na';[m.a_sfp,m.b_sfp].forEach(s=>{if(s&&HRANK[s.health]>HRANK[h])h=s.health});return h};
    const tn=l.trunk_a||l.trunk_b;
    const nm=l.members.filter(m=>m.missing).length;
    return `<h3>${l.members.length>1?`Port-channel members (${l.members.length})`:'Member port'}${nm?` <span class="warn">${nm} missing</span>`:''}</h3>
      ${tn&&l.members.length>1?`<div class="bdl-tr"><span class="mono">${esc(tn)}</span><i></i></div>`:''}
      <div class="bdl"><div class="bdl-hd"><span>${sh(l.a)}</span><span></span><span>${sh(l.b)}</span></div>
      ${l.members.map(m=>`<div class="bm${m.blocked?' blk':''}${m.missing?' miss':''}"${m.missing?' title="Configured in the trunk, not seen by LLDP"':m.blocked?' title="STP blocked"':''}>${end(m,'a')}<div class="bm-w ${m.missing?'gone':worst(m)}"></div>${end(m,'b')}${m.missing?`<div class="mtag">not seen by LLDP${m.blocked?', STP blocked':''}</div>`:''}</div>`).join('')}</div>`}
  // the bundle splits into its members: rows slide out of the trunk bar, each wire draws from the middle,
  // power bars fill while the dBm values count up to their reading. LOS lanes get light that drops away.
  function fanOut(){const tl=ptl;if(!tl)return;const q=x=>[...insp.querySelectorAll(x)],rows=q('.bm');if(!rows.length)return;
    const T=.14,top0=rows[0].offsetTop,tr=insp.querySelector('.bdl-tr i');
    if(tr)tl.from(tr,{scaleX:0,duration:.35,ease:'power3.out'},T);
    tl.from(rows,{y:(i,el)=>-(el.offsetTop-top0)*.85,autoAlpha:0,duration:.5,stagger:.035,ease:'power3.out',clearProps:'opacity,visibility,transform'},T+.08)
      .from(q('.bm-w'),{scaleX:0,duration:.32,stagger:.035,ease:'power2.out'},T+.3)
      .from(q('.pbar i:not(.los)'),{scaleX:0,duration:.6,stagger:.01,ease:'power2.out'},T+.36);
    q('.ln b[data-v]').forEach(el=>{const v=+el.dataset.v,o={v:Math.min(-20,v-6)};el.textContent=o.v.toFixed(2);
      tl.to(o,{v,duration:.6,ease:'power2.out',onUpdate:()=>{el.textContent=o.v.toFixed(2)}},T+.36)});
    q('.pbar i.los').forEach((el,i)=>tl.fromTo(el,{scaleX:0},{keyframes:[{scaleX:.45,duration:.22,ease:'power2.out'},{scaleX:0,duration:.4,ease:'power2.in'}]},T+.36+i*.02));
    tl.fromTo(q('.ln b.los'),{opacity:0},{keyframes:{opacity:[0,1,.25,1]},duration:.5,ease:'none'},T+.9)
      .from(q('.mtag'),{autoAlpha:0,scale:.92,duration:.3,ease:'back.out(2)',clearProps:'opacity,visibility,transform'},T+.55)}
  function showNode(n){selNode=n.id;sel=null;drawEdges();
    if(MOTION())links.filter(l=>l.kind!=='doc'&&(l.a===n.id||l.b===n.id)).forEach((l,i)=>{const ln=gE.querySelector(`.edge[data-id="${l.id}"] .e-line`);
      if(ln)gsap.fromTo(ln,{drawSVG:l.a===n.id?'0% 0%':'100% 100%'},{drawSVG:'0% 100%',duration:.45,delay:i*.035,ease:'power2.out',clearProps:'strokeDasharray,strokeDashoffset'})});
    const ls=links.filter(l=>l.a===n.id||l.b===n.id),o=n.optics||{};
    insp.innerHTML=`${back}<h2>${n.known?devLink(n.id):esc(n.host)}</h2><p class="muted" style="margin:4px 0 12px;font-size:13px">${n.known?esc(n.model||''):'Documented in the diagram, not in the inventory.'}</p>
      <dl class="meta" style="grid-template-columns:1fr 1fr">
        <div><dt>Mgmt</dt><dd class="mono">${esc(n.mgmt||'-')}</dd></div>${n.known?`<div><dt>Loopback</dt><dd class="mono">${ipLink(n.id)}</dd></div>
        <div><dt>Site</dt><dd>${esc(n.site||'-')}</dd></div><div><dt>Role</dt><dd>${esc(n.role)}</dd></div>
        <div><dt>Ping</dt><dd>${n.ping?(n.ping.up?`<span class="ok">up</span> ${esc(n.ping.rtt||'')}`:'<span class="bad">no reply</span>'):'<span class="muted">not checked</span>'}</dd></div>
        <div><dt>Optics (linked)</dt><dd><span class="ok">${o.ok||0}</span> / <span class="warn">${o.warn||0}</span> / <span class="bad">${o.bad||0}</span></dd></div>`:''}</dl>
      ${n.known?`<div class="fplate" id="fplate">${faceplate(n,null)}</div>`:''}
      <h3>Links</h3><table class="mtab"><thead><tr><th>Neighbor</th><th>Ports</th><th>Local Rx</th></tr></thead><tbody>${ls.map(l=>{const me=l.a===n.id?'a':'b',ot=me==='a'?'b':'a',e=endSummary(l.members,me);
        return `<tr data-id="${l.id}" style="cursor:pointer"><td>${esc(N[l[ot]].host)}<br><span class="muted">${esc(l['trunk_'+me]||l['trunk_'+ot]||l.kind)}</span></td><td class="mono">${esc(e.ports)}</td><td class="${e.h}" style="font-weight:600">${esc(e.rx)||'-'}</td></tr>`}).join('')}</tbody></table>
      ${n.known?`<p style="margin-bottom:0"><a href="#device/${encodeURIComponent(n.id)}">Open device page</a></p>`:''}`;
    insp.querySelectorAll('tr[data-id]').forEach(r=>r.onclick=()=>selectLink(links.find(x=>x.id===r.dataset.id),true));
    wireBack();
    if(n.known){wireFace(n);api('/api/device/'+encodeURIComponent(n.id)).then(dv=>{const fp=insp.querySelector('#fplate');if(!fp||selNode!==n.id)return;
      fp.innerHTML=faceplate(n,dv.sfp||[]);wireFace(n);
      if(MOTION())gsap.from(fp.querySelectorAll('.fp-p.p-ok,.fp-p.p-warn,.fp-p.p-bad,.fp-p.p-na'),{opacity:.25,duration:.35,stagger:.012,ease:'power1.out',clearProps:'opacity'})}).catch(()=>{})}}
  // front panel of the switch: SFP+ 1-48 (odd on top), QSFP28 49-54, MGMT. A port with a module lights in its optics health;
  // ports carrying an LLDP link get a blue edge, configured-but-unseen trunk members a dashed one.
  const faceplate=(n,sfps)=>frontPanel(n,sfps,links,N);
  function wireFace(n){insp.querySelectorAll('#fplate .fp-hit[data-l]').forEach(h=>h.onclick=()=>selectLink(links.find(x=>x.id===h.dataset.l),true))}
  // ---- VLAN path
  const vset=s=>{const o=new Set();String(s||'').split(',').forEach(p=>{const [a,b]=p.split('-').map(Number);if(isNaN(a))return;if(isNaN(b))o.add(a);else for(let i=a;i<=b;i++)o.add(i)});return o};
  const stpBlk=(l,e)=>{const s=String(l['stp_'+e]||'').toUpperCase();return !!(l['trunk_'+e]&&s&&!s.includes('FORWARD')&&!s.includes('N/A'))};
  // carry: allowed on both ends and forwarding; blk: STP discarding; down: trunk DISABLED (no member up); half: allowed on one end only
  function vstate(l){if(l.kind==='doc')return'none';if(!l._va){l._va=vset(l.vlans_a??l.vlans);l._vb=vset(l.vlans_b??l.vlans)}
    const a=l._va.has(VL),b=l._vb.has(VL);if(!(a&&b))return a||b?'half':'none';
    if(['a','b'].some(e=>/DISABLED/i.test(l['stp_'+e]||'')))return'down';return stpBlk(l,'a')||stpBlk(l,'b')?'blk':'carry'}
  const vHas=n=>VH.has(String(n.host||'').toLowerCase());
  function vModel(){const L=links.filter(l=>l.kind!=='doc'),st=new Map(L.map(l=>[l.id,vstate(l)])),by=k=>L.filter(l=>st.get(l.id)===k);
    const used=new Set(L.filter(l=>st.get(l.id)!=='none'&&st.get(l.id)!=='half').flatMap(l=>[l.a,l.b]));
    const on=D.nodes.filter(n=>vHas(n)||used.has(n.id));
    // pieces of the VLAN: switches joined by forwarding trunks that carry it
    const P={};on.forEach(n=>P[n.id]=n.id);const f=x=>P[x]===x?x:(P[x]=f(P[x]));by('carry').forEach(l=>{if(P[l.a]&&P[l.b])P[f(l.a)]=f(l.b)});
    const parts={};on.forEach(n=>(parts[f(n.id)]=parts[f(n.id)]||[]).push(n));
    return{st,carry:by('carry'),blk:by('blk'),down:by('down'),half:by('half'),on,iso:on.filter(n=>!used.has(n.id)),parts:Object.values(parts).sort((a,b)=>b.length-a.length)}}
  function setVlan(v,first){VL=v?+v:null;const r=VL&&(D.vlans||[]).find(x=>x.vlanid===VL);
    VH=new Set((r?.devices||[]).map(h=>String(h).toLowerCase()));VNAME=(r?.names||[]).join(' / ');
    sel=null;selNode=null;svg.classList.toggle('vlan-mode',!!VL);
    const M=VL?vModel():null,on=new Set(M?M.on.map(n=>n.id):[]),iso=new Set(M?M.iso.map(n=>n.id):[]);
    D.nodes.forEach(n=>{const e=NE[n.id].classList;e.toggle('v-on',on.has(n.id));e.toggle('v-off',!!VL&&!on.has(n.id));e.toggle('v-iso',iso.has(n.id))});
    drawEdges();
    const bar=$('#vlbar');if(bar){bar.hidden=!VL;if(VL){bar.innerHTML=`<b>VLAN ${VL}</b><span>${esc(VNAME||'no name')} · ${M.on.length} switches, ${M.carry.length} trunks carry it${M.blk.length?`, ${M.blk.length} blocked`:''}${M.down.length?`, ${M.down.length} down`:''}${M.half.length?`, ${M.half.length} one end only`:''}</span><button id="vlX" title="Show the whole map">Clear</button>`;
      $('#vlX').onclick=clearVlan}}
    if(!first&&MOTION()&&VL){const ls=[...gE.querySelectorAll('.edge.v-carry .e-line,.edge.v-blk .e-line,.edge.v-down .e-line,.edge.v-half .e-line')];
      if(ls.length)gsap.fromTo(ls,{drawSVG:'50% 50%'},{drawSVG:'0% 100%',duration:.55,stagger:.04,ease:'power3.out',clearProps:'strokeDasharray,strokeDashoffset'});
      // fade only: the node <g> carries its map position in its transform, which a scale tween would wipe
      gsap.fromTo(gN.querySelectorAll('.node.v-on > .nc'),{opacity:.35},{opacity:1,duration:.35,stagger:.02,ease:'power2.out',clearProps:'opacity'})}
    showSummary()}
  function clearVlan(){const i=$('#oVlan');if(i)i.value='';history.replaceState(null,'',THASH());setVlan(null)}
  function showVlan(){const M=vModel(),h=id=>esc(N[id].host);
    const item=(l,small)=>`<button data-id="${l.id}"><b>${h(l.a)} to ${h(l.b)}</b><small>${small}</small></button>`;
    const stp=l=>['a','b'].map(e=>l['stp_'+e]?`${esc(N[l[e]].host.split('-').slice(0,2).join('-'))} ${esc(String(l['stp_'+e]).split('/')[0])}`:'').filter(Boolean).join(', ');
    insp.innerHTML=`<button style="float:right" id="vlC">Clear</button><h2>VLAN ${VL}</h2>
      <p class="muted" style="margin:4px 0 10px;font-size:13px">${esc(VNAME||'No name on any switch')}. Lit trunks allow this VLAN on both ends; moving dots mark the forwarding path.</p>
      <div class="vstat"><div><b>${M.on.length}</b><span>switches</span></div><div><b style="color:var(--dg-vl)">${M.carry.length}</b><span>trunks forwarding</span></div>
        <div><b class="warn">${M.blk.length}</b><span>STP blocked</span></div><div><b class="bad">${M.half.length+M.down.length}</b><span>${M.down.length?'down / one end':'one end only'}</span></div></div>
      ${M.parts.length>1?`<div class="vnote"><b>The VLAN is split into ${M.parts.length} parts.</b> No forwarding trunk joins them on this map: ${M.parts.map(p=>p.map(n=>esc(n.host)).join(', ')).map(s=>`<div style="margin-top:4px">${s}</div>`).join('')}</div>`:M.on.length?'<div class="vnote" style="border-left-color:var(--dg-ok)">All switches with this VLAN are joined by forwarding trunks.</div>':''}
      <h3>Forwarding path</h3><div class="alist">${M.carry.map(l=>item(l,`${esc(l.trunk_a||l.trunk_b||'trunk')}${stp(l)?' · '+stp(l):''}`)).join('')||'<p class="muted">No trunk forwards this VLAN.</p>'}</div>
      ${M.blk.length?`<h3>Blocked by spanning tree</h3><div class="alist">${M.blk.map(l=>item(l,`Allowed on both ends, but ${['a','b'].filter(e=>stpBlk(l,e)).map(e=>`${esc(N[l[e]].host)} is <span class="warn">${esc(l['stp_'+e])}</span>`).join(' and ')}. Backup path.`)).join('')}</div>`:''}
      ${M.down.length?`<h3>Trunk down</h3><div class="alist">${M.down.map(l=>item(l,`Allowed on both ends, but the port-channel is <span class="bad">DISABLED</span>: no member port has link.`)).join('')}</div>`:''}
      ${M.half.length?`<h3>Allowed on one end only</h3><div class="alist">${M.half.map(l=>{const a=l._va.has(VL);return item(l,`On ${esc(N[a?l.a:l.b].host)} <span class="mono">${esc(l[a?'trunk_a':'trunk_b']||'')}</span>, <span class="bad">missing on ${esc(N[a?l.b:l.a].host)}</span>`)}).join('')}</div>`:''}
      ${M.iso.length?`<h3>Has the VLAN, no trunk carries it</h3><p class="muted" style="font-size:12.5px;margin:0 0 6px">Defined on the switch, but none of its mapped trunks allow it. It may reach these switches over a link that is not on the map.</p><div class="vchips">${M.iso.map(n=>`<span>${esc(n.host)}</span>`).join('')}</div>`:''}
      <h3>Switches on this VLAN</h3><div class="vchips">${M.on.map(n=>(n.known?devLink(n.id):`<span>${esc(n.host)}</span>`)+(vHas(n)?'':' <small class="muted">transit</small>')).join('')||'<span class="muted">None</span>'}</div>
      ${M.on.some(n=>!vHas(n))?'<p class="muted" style="font-size:12px;margin:6px 0 0">Transit: the trunks allow the VLAN, the switch has no VLAN interface for it (layer 2 only).</p>':''}`;
    insp.querySelectorAll('.alist button').forEach(b=>b.onclick=()=>selectLink(links.find(x=>x.id===b.dataset.id),true));
    $('#vlC').onclick=clearVlan;panelIn()}
  if(opt.vlan)setVlan(opt.vlan,true);else showSummary();
  async function resetLayout(){await api(TQ('/api/layout'),{method:'DELETE'});const D2=await api(TQ('/api/diagram')),to={};D2.nodes.forEach(n=>to[n.id]=n);
    for(const k in EL)delete EL[k];
    if(!MOTION()){D.nodes.forEach(n=>{if(to[n.id]){n.x=to[n.id].x;n.y=to[n.id].y}place(n)});drawEdges();fit(true);return}
    const tl=gsap.timeline({onUpdate:()=>{D.nodes.forEach(place);if(!raf)raf=requestAnimationFrame(()=>{raf=0;drawEdges()})},onComplete:()=>{relax();D.nodes.forEach(place);drawEdges();fit(true)}});
    D.nodes.forEach(n=>{const t=to[n.id];if(t&&t.x!=null)tl.to(n,{x:t.x,y:t.y,duration:.8,ease:'power3.inOut'},0)})}
  return{fit,intro,resetLayout,vlan:v=>setVlan(v),opts(v){opt=v;applyOpts();drawEdges()},spacing(s){S=Math.max(1.2,s);relax();D.nodes.forEach(place);drawEdges();fit()}};
}

/* ---------- optics page ---------- */
async function vOptics(){
  await loadDevices();const S=await api('/api/sfp');
  const c={ok:0,warn:0,bad:0,na:0};S.forEach(s=>c[s.health]=(c[s.health]||0)+1);
  let st={};try{st=JSON.parse(sessionStorage.getItem('nd-opt'))||{}}catch(e){}
  view.innerHTML=`<div class="bar"><h1 style="margin:0">Optics</h1><div class="grow"></div><button onclick="impSfp2.click()">Import SFP CSV</button><input type="file" id="impSfp2" accept=".csv" hidden></div>
  <p class="sub">SFP diagnostics per transceiver. HIGH means above the module's warning threshold, common on short 10G-LR runs. LOW or LOS means weak or no light.</p>
  <div class="kpis"><div class="kpi"><span>Transceivers</span><b>${S.length}</b></div><div class="kpi"><span>OK</span><b class="ok">${c.ok}</b></div>
    <div class="kpi"><span>HIGH alarm</span><b class="warn">${c.warn}</b></div><div class="kpi"><span>LOW / LOS</span><b class="bad">${c.bad}</b></div></div>
  <div class="panel"><div class="bar"><input id="of" placeholder="Filter switch, port, description, part" value="${esc(st.q||'')}" style="width:280px">
    <select id="oh"><option value="">All health</option><option value="bad" ${st.h==='bad'?'selected':''}>LOW / LOS</option><option value="warn" ${st.h==='warn'?'selected':''}>HIGH alarm</option><option value="ok" ${st.h==='ok'?'selected':''}>OK</option></select></div><div id="ot"></div></div>`;
  $('#impSfp2').onchange=e=>upload(e.target.files[0],'/api/import-sfp',r=>`Optics imported: ${r.rows} SFPs on ${r.switches} switches`);
  const draw=()=>{const q=$('#of').value.toLowerCase(),h=$('#oh').value;try{sessionStorage.setItem('nd-opt',JSON.stringify({q,h}))}catch(e){}
    $('#ot').innerHTML=sfpTable(S.filter(s=>(!h||s.health===h)&&(!q||[s.host,s.port,s.description,s.part,s.module,s.status].join(' ').toLowerCase().includes(q))),true)};
  $('#of').oninput=draw;$('#oh').onchange=draw;draw();
}
// device Optics tab: same layout as the GUI's "SFP Power" report. Rows tinted by status, short status words,
// the switch's own wording kept in each row's tooltip. QSFP ports list their lanes underneath.
// optic reach class from the part number (most precise), else the switch's module text:
// SR ~300 m multimode, LR ~10-20 km, ER ~40 km, ZR ~80 km. The FTLX1871 reports only "10G-SM" but is a 10G ZR.
function sfpType(s){const p=(s.part||'').toUpperCase(),m=(s.module||'').toUpperCase();
  const r=[[/ZR|ZX|FTLX1871|80D\b|-80\b/,'ZR','80 km'],[/ER4|\+?ER\b|ER-|-EX-|GLC-EX|40D\b/,'ER','40 km'],
    [/BX20|BX-20/,'LR','20 km BiDi'],[/20D\b/,'LR','20 km'],[/LR|LX|LH|FTLX1475|FTLF1318/,'LR','10 km'],[/SR|SX/,'SR','300 m']];
  for(const [re,t,km] of r)if(re.test(p))return{t,km};
  for(const [re,t,km] of r)if(re.test(m))return{t,km};
  return /-SM\b/.test(m)?{t:'SM',km:''}:null}
function sfpReport(rows,d){const num=p=>+((String(p).match(/\d+$/)||[0])[0]);rows=[...rows].sort((a,b)=>num(a.port)-num(b.port));
  const u=(v,unit,dp)=>v==null?'-':`${(+v).toFixed(dp)} ${unit}`;
  const word=s=>{const t=(s.status||'').toLowerCase(),los=s.rx_los||/los/.test(t);
    if(s.health==='bad')return los?'DOWN / NO RX':'LOW RX';
    if(s.health==='warn')return /tx off/.test(t)?'TX OFF':/rx high/.test(t)?'HIGH RX':/tx high/.test(t)?'HIGH TX':/temp/.test(t)?'TEMP':/volt/.test(t)?'VOLTAGE':(s.status||'').toUpperCase();
    return s.health==='na'?'NO DDM':''};
  const tip=s=>esc([s.module,s.part&&('part '+s.part),s.bias!=null&&('bias '+(+s.bias).toFixed(1)+' mA'),s.status].filter(Boolean).join('  |  '));
  const body=rows.map(s=>{const L=lanesOf(s),h=s.health==='bad'||s.health==='warn'?s.health:'';
    const rx=s.rx_los||s.rx==null?'-':u(s.rx,'dBm',6);
    let out=`<tr class="${h}" title="${tip(s)}"><td>${esc(s.port)}</td><td>${esc(s.description||'-')}</td><td class="mod">${esc((s.module||'-').replace(/^SFP\/SFP\+ /,''))}</td><td>${(T=>T?`<span class="otype ot-${T.t}" title="${esc(T.km)}">${T.t}</span><span class="muted" style="font-size:11px"> ${esc(T.km)}</span>`:'-')(sfpType(s))}</td><td>${u(s.temp,'C',6)}</td><td>${u(s.voltage,'V',6)}</td>
      <td>${L?'':(s.tx_off?'OFF':u(s.tx,'dBm',6))}</td><td class="rxv">${L?'':rx}</td><td class="st">${word(s)}</td></tr>`;
    if(L)out+=L.map(l=>{const lh=laneHealth(l.status),lw=lh==='bad'?(l.rx_los?'DOWN / NO RX':'LOW RX'):lh==='warn'?'HIGH':'';
      return `<tr class="lane ${lh==='bad'||lh==='warn'?lh:''}" title="${esc(l.status||'')}"><td>L${l.lane}</td><td></td><td></td><td></td><td></td><td></td>
        <td>${l.tx_off?'OFF':u(l.tx,'dBm',6)}</td><td class="rxv">${l.rx_los||l.rx==null?'-':u(l.rx,'dBm',6)}</td><td class="st">${lw}</td></tr>`}).join('');
    return out}).join('');
  const env=rows.filter(s=>/temp|volt/i.test(s.status||'')).length;
  const share=h=>(rows.filter(s=>s.health===h).length/Math.max(rows.length,1)).toFixed(2);
  return rows.length?`<div class="sfpg" style="--bad-share:${share('bad')};--warn-share:${share('warn')}"><div class="amb"><i class="a1"></i><i class="a2"></i><i class="a3"></i></div><div class="sfpr glass"><div class="ttl">SFP Power - ${esc(d.host||d.ip)} (${esc(d.ip)}) - ${rows.length} module(s)</div>
    <table><thead><tr><th>Port</th><th>Description</th><th>Module</th><th>Type</th><th>Temp</th><th>Voltage</th><th>TX Power</th><th>RX Power</th><th>Status</th></tr></thead><tbody>${body}</tbody></table>
    <div class="lg"><span><i class="b"></i>DOWN / NO RX</span><span><i class="w"></i>HIGH RX</span><span>${env?`<b class="warn">Temp / voltage alarms: ${env}</b>`:'Temp &amp; voltage: all normal'}</span></div></div></div>`
    :'<p class="muted">No optics data for this switch yet. It fills in on the next live poll, or import an SFP CSV.</p>'}
function glassIn(root){const g=root.querySelector('.sfpr.glass');if(!g||!MOTION())return;
  const tl=gsap.timeline({defaults:{ease:'power3.out'}});
  tl.from(root.querySelectorAll('.sfpg .amb i'),{autoAlpha:0,scale:.85,duration:.7,stagger:.08,clearProps:'opacity,visibility,transform'},0)
    .from(g,{autoAlpha:0,y:10,scale:.985,duration:.45,clearProps:'opacity,visibility,transform'},.05)
    .from(g.querySelectorAll('tbody tr'),{autoAlpha:0,y:6,duration:.3,stagger:{each:.018,amount:.45},clearProps:'opacity,visibility,transform'},.18);
  if(!matchMedia('(hover:hover) and (pointer:fine)').matches)return;
  gsap.set(g,{'--mx':g.clientWidth*.3+'px','--my':'0px'});
  const mx=gsap.quickTo(g,'--mx',{duration:.5,ease:'power3'}),my=gsap.quickTo(g,'--my',{duration:.5,ease:'power3'});
  g.addEventListener('pointermove',e=>{const r=g.getBoundingClientRect();mx(e.clientX-r.left);my(e.clientY-r.top)})}
function sfpTable(rows,withHost){return table([
  ...(withHost?[{h:'Switch',f:s=>devLink(s.ip),v:s=>s.host}]:[]),
  {h:'Port',k:'port',cls:'mono',v:s=>String((s.port.match(/\d+$/)||['0'])[0]).padStart(3,'0')},{h:'Description',k:'description'},{h:'Module',k:'module'},
  {h:'Rx dBm',f:s=>powerCell(s,'rx'),v:s=>s.rx_los?-98:(s.rx??-99)},{h:'Tx dBm',f:s=>powerCell(s,'tx'),v:s=>s.tx??-99},
  {h:'Temp °C',f:s=>s.temp==null?'-':(+s.temp).toFixed(1),v:s=>s.temp??-99},
  {h:'Volt',f:s=>s.voltage==null?'-':(+s.voltage).toFixed(3),v:s=>s.voltage??0},
  {h:'Bias mA',f:s=>{const L=lanesOf(s);return L?L.map(l=>`<div style="white-space:nowrap"><span class="muted">L${l.lane}</span> ${l.bias==null?'-':(+l.bias).toFixed(1)}</div>`).join(''):(s.bias==null?'-':(+s.bias).toFixed(1))},v:s=>s.bias??0},
  {h:'Status',f:s=>`<span class="${s.health}">${esc(s.status)}</span>`,v:s=>HRANK[s.health]},{h:'Part #',k:'part',cls:'mono'}],rows,{empty:'No optics data. Import an SFP CSV.'})}
