'use client';

import React, { useMemo, useState } from 'react';
import {
  Smartphone,
  Network,
  ShieldCheck,
  ShieldX,
  Layers,
  ArrowRight,
  Repeat,
  Cpu,
} from 'lucide-react';
import androgoat from '@/data/dynamic-recon/androgoat.json';
import insecurebank from '@/data/dynamic-recon/insecurebank.json';
import scopeReport from '@/data/dynamic-recon/scope_report.json';

/**
 * Dynamic Recon (Member 3): what the ADB + UIAutomator driver found on a real
 * Android emulator, and what the scope filter did to live proxy traffic.
 * Data comes from member3/samples/*.json (real runs, not demo data).
 */

type Screen = { package: string; depth: number; labels: string[]; edit_fields: string[] };
type Graph = { screens: Record<string, Screen>; edges: [string, string, string][] };

interface AppOption {
  id: string;
  name: string;
  pkg: string;
  graph: Graph;
  runs: string;
}

const APPS: AppOption[] = [
  { id: 'androgoat', name: 'AndroGoat', pkg: 'owasp.sat.agoat', graph: androgoat as unknown as Graph, runs: '3 identical clean-start runs' },
  { id: 'insecurebank', name: 'InsecureBankv2', pkg: 'com.android.insecurebankv2', graph: insecurebank as unknown as Graph, runs: '2 identical clean-start runs' },
];

const COL_W = 250;
const ROW_H = 40;
const NODE_W = 196;
const NODE_H = 28;
const PAD = 16;

interface Placed {
  id: string;
  name: string;
  depth: number;
  row: number;
  x: number;
  y: number;
}

function titleCase(s: string) {
  return s.toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase());
}

/** Lay the screens out as a left-to-right tree: depth = column, DFS order = row. */
function layout(graph: Graph) {
  const ids = Object.keys(graph.screens);
  const children = new Map<string, { label: string; to: string }[]>();
  const firstIncoming = new Map<string, string>();
  for (const [from, label, to] of graph.edges) {
    if (!children.has(from)) children.set(from, []);
    children.get(from)!.push({ label, to });
    if (!firstIncoming.has(to)) firstIncoming.set(to, label);
  }
  const root = ids.find((id) => graph.screens[id].depth === 0) ?? ids[0];
  const order: string[] = [];
  const seen = new Set<string>();
  const walk = (id: string) => {
    if (seen.has(id) || !graph.screens[id]) return;
    seen.add(id);
    order.push(id);
    for (const c of children.get(id) ?? []) walk(c.to);
  };
  walk(root);
  ids.forEach((id) => { if (!seen.has(id)) order.push(id); });

  const placed = new Map<string, Placed>();
  order.forEach((id, row) => {
    const depth = graph.screens[id].depth;
    const name = id === root ? 'Main screen' : titleCase(firstIncoming.get(id) ?? `Screen ${id.slice(0, 6)}`);
    placed.set(id, { id, name, depth, row, x: PAD + depth * COL_W, y: PAD + row * ROW_H });
  });
  const maxDepth = Math.max(...Array.from(placed.values()).map((p) => p.depth));
  return {
    placed,
    root,
    width: PAD * 2 + maxDepth * COL_W + NODE_W,
    height: PAD * 2 + (order.length - 1) * ROW_H + NODE_H,
  };
}

export default function DynamicReconPage() {
  const [appId, setAppId] = useState('androgoat');
  const app = APPS.find((a) => a.id === appId)!;
  const { placed, root, width, height } = useMemo(() => layout(app.graph), [app]);
  const [selected, setSelected] = useState<string | null>(null);
  const sel = (selected && app.graph.screens[selected] ? selected : root);
  const selScreen = app.graph.screens[sel];
  const selPlaced = placed.get(sel)!;

  const maxDepth = Math.max(...Object.values(app.graph.screens).map((s) => s.depth));
  const incoming = app.graph.edges.filter((e) => e[2] === sel);
  const outgoing = app.graph.edges.filter((e) => e[0] === sel);

  // Draw each edge; the first edge into a screen is the "tree" edge, extras are dashed.
  const drawn = new Set<string>();
  const edgePaths = app.graph.edges.map(([from, label, to], i) => {
    const a = placed.get(from);
    const b = placed.get(to);
    if (!a || !b) return null;
    const tree = !drawn.has(to);
    drawn.add(to);
    const x1 = a.x + NODE_W;
    const y1 = a.y + NODE_H / 2;
    const x2 = b.x;
    const y2 = b.y + NODE_H / 2;
    const mx = (x1 + x2) / 2;
    const active = from === sel || to === sel;
    return (
      <path
        key={i}
        d={`M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`}
        fill="none"
        strokeWidth={active ? 2 : 1.2}
        strokeDasharray={tree ? undefined : '4 3'}
        className={active ? 'stroke-rose-400' : 'stroke-slate-600'}
      >
        <title>{`${placed.get(from)!.name} → ${label} → ${placed.get(to)!.name}`}</title>
      </path>
    );
  });

  const inScope: string[] = scopeReport.in_scope;
  const dropped: string[] = scopeReport.dropped;
  const detail = scopeReport.detail as Record<string, { verdict: string; count: number }>;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <h1 className="text-[28px] sm:text-[36px] leading-[1.1] font-medium text-white font-sans">
              Dynamic Recon
            </h1>
            <span className="px-2.5 py-0.5 rounded-full text-xs tabular-nums bg-slate-800 text-slate-200 border border-slate-700">
              Real emulator runs
            </span>
          </div>
          <p className="text-xs sm:text-sm text-slate-400 mt-1 max-w-2xl">
            Screens discovered by the ADB + UIAutomator driver on a clean Android emulator, and the target-scope
            filter applied to live proxy traffic. Module owner: Member 3 (Amna Malik).
          </p>
        </div>
        <div className="flex items-center gap-3">
          <label className="text-xs tabular-nums text-slate-400">Target App:</label>
          <select
            value={appId}
            onChange={(e) => { setAppId(e.target.value); setSelected(null); }}
            className="px-3 py-1.5 rounded-xl bg-slate-900 border border-slate-700 text-xs tabular-nums text-slate-200 focus:outline-none focus:border-slate-400"
          >
            {APPS.map((a) => (
              <option key={a.id} value={a.id}>{a.name}</option>
            ))}
          </select>
        </div>
      </div>

      {/* Stat cards */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: 'Screens found', value: Object.keys(app.graph.screens).length, icon: Smartphone },
          { label: 'Navigation edges', value: app.graph.edges.length, icon: Network },
          { label: 'Max depth', value: maxDepth, icon: Layers },
          { label: 'Hosts dropped in proxy test', value: dropped.length, icon: ShieldX },
        ].map((c) => (
          <div key={c.label} className="rounded-2xl bg-slate-900/60 border border-slate-800 p-4">
            <div className="flex items-center justify-between text-slate-400">
              <span className="text-[11px]">{c.label}</span>
              <c.icon className="w-4 h-4" />
            </div>
            <div className="mt-2 text-3xl font-medium text-white tabular-nums">{c.value}</div>
          </div>
        ))}
      </div>

      {/* Screen graph */}
      <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_320px] gap-4">
        <div className="min-w-0 rounded-2xl bg-slate-900/60 border border-slate-800 p-4">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h2 className="text-sm font-medium text-white">Screen graph — {app.name}</h2>
              <p className="text-[11px] text-slate-400">
                Each box is a screen, each line is the button that leads to it. Dashed = reached again from another screen. Click a screen for details.
              </p>
            </div>
            <span className="flex items-center gap-1.5 text-[11px] text-slate-300">
              <Repeat className="w-3.5 h-3.5" /> {app.runs}
            </span>
          </div>
          <div className="overflow-auto rounded-xl border border-slate-800 bg-slate-950 max-h-[640px]">
            <svg width={width} height={height} role="img" aria-label={`Screen graph of ${app.name}`}>
              {edgePaths}
              {Array.from(placed.values()).map((p) => {
                const active = p.id === sel;
                return (
                  <g key={p.id} onClick={() => setSelected(p.id)} className="cursor-pointer">
                    <rect
                      x={p.x}
                      y={p.y}
                      width={NODE_W}
                      height={NODE_H}
                      rx={8}
                      className={active ? 'fill-slate-100 stroke-rose-400' : 'fill-slate-800 stroke-slate-600'}
                      strokeWidth={active ? 2 : 1}
                    />
                    <text
                      x={p.x + 10}
                      y={p.y + NODE_H / 2 + 4}
                      fontSize={11}
                      className={active ? 'fill-slate-950' : 'fill-slate-200'}
                    >
                      {p.name.length > 27 ? p.name.slice(0, 26) + '…' : p.name}
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>
        </div>

        {/* Selected screen */}
        <div className="rounded-2xl bg-slate-900/60 border border-slate-800 p-4 space-y-4 h-fit">
          <div>
            <p className="text-[11px] text-slate-400">Selected screen</p>
            <h3 className="text-lg font-medium text-white">{selPlaced.name}</h3>
            <p className="text-[11px] text-slate-500 font-mono">id {sel.slice(0, 8)} · depth {selScreen.depth}</p>
          </div>
          <div>
            <p className="text-[11px] text-slate-400 mb-1.5">Tappable elements ({selScreen.labels.length})</p>
            <div className="flex flex-wrap gap-1.5">
              {selScreen.labels.map((l, i) => (
                <span key={i} className="px-2 py-0.5 rounded-md bg-slate-800 border border-slate-700 text-[11px] text-slate-200">{l}</span>
              ))}
              {selScreen.labels.length === 0 && <span className="text-[11px] text-slate-500">none found</span>}
            </div>
          </div>
          {selScreen.edit_fields.length > 0 && (
            <div>
              <p className="text-[11px] text-slate-400 mb-1.5">Input fields</p>
              <div className="flex flex-wrap gap-1.5">
                {selScreen.edit_fields.map((f, i) => (
                  <span key={i} className="px-2 py-0.5 rounded-md bg-slate-800 border border-slate-700 text-[11px] font-mono text-slate-200">{f.split('/').pop()}</span>
                ))}
              </div>
            </div>
          )}
          <div>
            <p className="text-[11px] text-slate-400 mb-1.5">Reached by</p>
            {incoming.length === 0 && <p className="text-[11px] text-slate-500">app launch (entry screen)</p>}
            {incoming.map((e, i) => (
              <p key={i} className="text-[11px] text-slate-300 flex items-center gap-1">
                {placed.get(e[0])?.name} <ArrowRight className="w-3 h-3" /> “{e[1]}”
              </p>
            ))}
          </div>
          <div>
            <p className="text-[11px] text-slate-400 mb-1.5">Leads to</p>
            {outgoing.length === 0 && <p className="text-[11px] text-slate-500">no further screens recorded</p>}
            {outgoing.map((e, i) => (
              <button key={i} onClick={() => setSelected(e[2])} className="block text-left text-[11px] text-slate-300 hover:text-white">
                “{e[1]}” <ArrowRight className="w-3 h-3 inline" /> {placed.get(e[2])?.name}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Scope filter */}
      <div className="rounded-2xl bg-slate-900/60 border border-slate-800 p-4">
        <div className="flex items-center gap-2 mb-1">
          <Cpu className="w-4 h-4 text-slate-300" />
          <h2 className="text-sm font-medium text-white">Target scope filter — live proxy test</h2>
        </div>
        <p className="text-[11px] text-slate-400 mb-4 max-w-3xl">
          A mitmproxy add-on judges every host from its CONNECT request, so out-of-scope third parties (analytics,
          payments, Firebase) are refused without any certificate on the device.
        </p>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="rounded-xl border border-slate-800 bg-slate-950 p-3">
            <p className="flex items-center gap-1.5 text-xs text-slate-200 mb-2"><ShieldCheck className="w-4 h-4" /> In scope ({inScope.length})</p>
            {inScope.map((h) => (
              <div key={h} className="flex justify-between text-[12px] font-mono text-slate-300 py-0.5">
                <span>{h}</span><span className="text-slate-500">{detail[h]?.count}×</span>
              </div>
            ))}
          </div>
          <div className="rounded-xl border border-rose-500/30 bg-slate-950 p-3">
            <p className="flex items-center gap-1.5 text-xs text-rose-300 mb-2"><ShieldX className="w-4 h-4" /> Dropped ({dropped.length})</p>
            {dropped.map((h) => (
              <div key={h} className="flex justify-between text-[12px] font-mono text-rose-200 py-0.5">
                <span>{h}</span><span className="text-slate-500">{detail[h]?.count}×</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
