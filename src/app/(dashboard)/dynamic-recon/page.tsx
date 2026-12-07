'use client';

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Smartphone,
  Network,
  ShieldCheck,
  ShieldX,
  Layers,
  ArrowRight,
  Repeat,
  Cpu,
  Play,
  Square,
  Radio,
  Plus,
  Trash2,
  X,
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
  const root = ids.find((id) => graph.screens[id].depth === 0) ?? ids[0] ?? '';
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
  const maxDepth = Math.max(0, ...Array.from(placed.values()).map((p) => p.depth));
  return {
    placed,
    root,
    width: PAD * 2 + maxDepth * COL_W + NODE_W,
    height: PAD * 2 + Math.max(0, order.length - 1) * ROW_H + NODE_H,
  };
}

type Layout = ReturnType<typeof layout>;

/** SVG tree of screens; shared by the saved-run view and the live view. */
function GraphSvg({ graph, lay, sel, onSelect, label }: {
  graph: Graph; lay: Layout; sel: string; onSelect: (id: string) => void; label: string;
}) {
  const { placed, width, height } = lay;
  const drawn = new Set<string>();
  const edgePaths = graph.edges.map(([from, lbl, to], i) => {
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
        <title>{`${a.name} → ${lbl} → ${b.name}`}</title>
      </path>
    );
  });
  return (
    <svg width={width} height={height} role="img" aria-label={label}>
      {edgePaths}
      {Array.from(placed.values()).map((p) => {
        const active = p.id === sel;
        return (
          <g key={p.id} onClick={() => onSelect(p.id)} className="cursor-pointer">
            <rect
              x={p.x}
              y={p.y}
              width={NODE_W}
              height={NODE_H}
              rx={8}
              className={active ? 'fill-slate-100 stroke-rose-400' : 'fill-slate-800 stroke-slate-600'}
              strokeWidth={active ? 2 : 1}
            />
            <text x={p.x + 10} y={p.y + NODE_H / 2 + 4} fontSize={11} className={active ? 'fill-slate-950' : 'fill-slate-200'}>
              {p.name.length > 27 ? p.name.slice(0, 26) + '…' : p.name}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

// ---------------------------------------------------------------------------
// Live run: talks to `python live_server.py` on THIS computer (localhost only).
// ---------------------------------------------------------------------------
const configuredPort = Number(process.env.NEXT_PUBLIC_DYNAMIC_RECON_PORT || '8766');
const livePort = Number.isInteger(configuredPort) && configuredPort >= 1 && configuredPort <= 65535
  ? configuredPort
  : 8766;
const LIVE_URL = `http://127.0.0.1:${livePort}`;

type LiveEvent =
  | { type: 'status'; state: string; msg?: string }
  | { type: 'screen'; id: string; depth: number; package: string; labels: string[]; edit_fields: string[] }
  | { type: 'tap'; from: string; label: string }
  | { type: 'edge'; from: string; label: string; to: string }
  | { type: 'entry'; label: string; result: string }
  | { type: 'done'; screens: number; edges: number }
  | { type: 'error'; msg: string };

// What happened when the driver opened a screen straight from the shell (exported activity / deep link).
const ENTRY_RESULT: Record<string, { text: string; tone: string }> = {
  new_screen: { text: 'new screen', tone: 'text-emerald-300 border-emerald-500/40' },
  known_screen: { text: 'already seen', tone: 'text-slate-300 border-slate-600' },
  no_screen: { text: 'no screen (acts on data, then closes)', tone: 'text-amber-300 border-amber-500/40' },
  outside_app: { text: 'left the app', tone: 'text-slate-400 border-slate-700' },
  failed: { text: 'could not open', tone: 'text-rose-300 border-rose-500/40' },
};

type LiveApp = { id: string; name: string; package: string; has_login: boolean; builtin: boolean };

function LivePanel() {
  const [online, setOnline] = useState<boolean | null>(null);
  const [apps, setApps] = useState<LiveApp[]>([]);
  const [appId, setAppId] = useState<string | null>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [adding, setAdding] = useState(false);
  const [addError, setAddError] = useState<string | null>(null);
  const [apkFile, setApkFile] = useState<File | null>(null);
  const [form, setForm] = useState({ name: '', pkg: '', user: '', pass: '' });
  const [info, setInfo] = useState<{ avd?: string; package?: string }>({});
  const [running, setRunning] = useState(false);
  const [state, setState] = useState('idle');
  const [log, setLog] = useState<string[]>([]);
  const [graph, setGraph] = useState<Graph>({ screens: {}, edges: [] });
  const [entries, setEntries] = useState<{ label: string; result: string }[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const es = useRef<EventSource | null>(null);
  const box = useRef<HTMLDivElement | null>(null);

  // Is the local server up? Poll quietly.
  useEffect(() => {
    let alive = true;
    const ping = async () => {
      try {
        const r = await fetch(`${LIVE_URL}/health`, { cache: 'no-store', signal: AbortSignal.timeout(2500) });
        if (!r.ok) throw new Error('Live server unavailable');
        const j = await r.json();
        if (j?.ok !== true || typeof j.avd !== 'string' || typeof j.running !== 'boolean') {
          throw new Error('Not a Dynamic Recon server');
        }
        if (!alive) return;
        setOnline(true);
        setInfo({ avd: j.avd, package: j.package });
        await loadApps();
        if (alive && j.running && !es.current) attach();   // page reloaded during a run
      } catch {
        if (alive) setOnline(false);
      }
    };
    ping();
    const t = setInterval(ping, 3000);
    return () => { alive = false; clearInterval(t); es.current?.close(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const addLog = (line: string) => setLog((l) => [...l.slice(-7), line]);

  async function loadApps(pick?: string) {
    try {
      const r = await fetch(`${LIVE_URL}/apps`, { cache: 'no-store', signal: AbortSignal.timeout(2500) });
      if (!r.ok) return;
      const list: LiveApp[] = (await r.json()).apps ?? [];
      setApps(list);
      setAppId((cur) => {
        if (pick && list.some((a) => a.id === pick)) return pick;
        if (cur && list.some((a) => a.id === cur)) return cur;
        return list.length ? list[0].id : null;
      });
    } catch { /* the health check already shows the server as offline */ }
  }

  function chooseFile(f: File | null) {
    setApkFile(f);
    if (f && !form.name) setForm((x) => ({ ...x, name: f.name.replace(/\.apk$/i, '') }));
  }

  async function addApp() {
    if (!apkFile) { setAddError('Choose an .apk file first.'); return; }
    if (!form.name.trim()) { setAddError('Give the app a name.'); return; }
    setAdding(true);
    setAddError(null);
    try {
      const r = await fetch(`${LIVE_URL}/apps`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/vnd.android.package-archive',
          'X-App-Name': encodeURIComponent(form.name.trim()),
          'X-App-Package': encodeURIComponent(form.pkg.trim()),
          'X-App-User': encodeURIComponent(form.user),
          'X-App-Pass': encodeURIComponent(form.pass),
        },
        body: apkFile,
      });
      const j = await r.json();
      if (!r.ok) { setAddError(j.error ?? 'could not add the app'); return; }
      await loadApps(j.id);
      setShowAdd(false);
      setApkFile(null);
      setForm({ name: '', pkg: '', user: '', pass: '' });
    } catch {
      setAddError('Could not reach the local server.');
    } finally {
      setAdding(false);
    }
  }

  async function removeApp() {
    const a = apps.find((x) => x.id === appId);
    if (!a || a.builtin) return;
    if (!window.confirm(`Remove “${a.name}” from this list?`)) return;
    try {
      const r = await fetch(`${LIVE_URL}/apps/${a.id}`, { method: 'DELETE' });
      if (!r.ok) setError((await r.json()).error ?? 'could not remove the app');
      else { setError(null); await loadApps(); }
    } catch { setError('Could not reach the local server.'); }
  }

  const handle = useCallback((e: LiveEvent) => {
    if (e.type === 'status') { setState(e.state); addLog(e.msg ?? e.state); }
    else if (e.type === 'screen') {
      const { id, ...rest } = e;
      setGraph((g) => ({ ...g, screens: { ...g.screens, [id]: { package: rest.package, depth: rest.depth, labels: rest.labels, edit_fields: rest.edit_fields } } }));
      setSelected(id);
    } else if (e.type === 'tap') addLog(`tap “${e.label}”`);
    else if (e.type === 'edge') setGraph((g) => ({ ...g, edges: [...g.edges, [e.from, e.label, e.to]] }));
    else if (e.type === 'entry') { setEntries((l) => [...l, { label: e.label, result: e.result }]); addLog(`${e.label} → ${ENTRY_RESULT[e.result]?.text ?? e.result}`); }
    else if (e.type === 'done') { setState('done'); addLog(`finished: ${e.screens} screens, ${e.edges} edges`); }
    else if (e.type === 'error') { setState('error'); setError(e.msg); }
  }, []);

  function attach() {
    es.current?.close();
    const src = new EventSource(`${LIVE_URL}/events`);
    es.current = src;
    setRunning(true);
    src.onmessage = (m) => handle(JSON.parse(m.data) as LiveEvent);
    src.addEventListener('end', () => { src.close(); es.current = null; setRunning(false); });
    src.onerror = () => { src.close(); es.current = null; setRunning(false); };
  }

  async function start() {
    setError(null);
    setGraph({ screens: {}, edges: [] });
    setEntries([]);
    setLog([]);
    setSelected(null);
    setState('starting');
    try {
      const r = await fetch(`${LIVE_URL}/run`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(appId ? { app_id: appId } : {}),
      });
      if (!r.ok) { setError((await r.json()).error ?? 'could not start'); return; }
      attach();
    } catch {
      setError('Could not reach the local server.');
    }
  }

  async function stop() {
    try { await fetch(`${LIVE_URL}/stop`, { method: 'POST' }); addLog('stop requested…'); } catch { /* ignore */ }
  }

  const lay = useMemo(() => layout(graph), [graph]);
  const count = Object.keys(graph.screens).length;
  const sel = selected && graph.screens[selected] ? selected : lay.root;
  const selScreen = graph.screens[sel];

  // Follow the newest screen while a run is in progress.
  useEffect(() => {
    if (running && selected && box.current) {
      const p = lay.placed.get(selected);
      if (p) box.current.scrollTo({ top: Math.max(0, p.y - 200), behavior: 'smooth' });
    }
  }, [running, selected, lay]);

  return (
    <div className="rounded-2xl bg-slate-900/60 border border-slate-800 p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Radio className={`w-4 h-4 ${running ? 'text-rose-400 animate-pulse' : 'text-slate-400'}`} />
          <h2 className="text-sm font-medium text-white">Live run on this computer</h2>
          <span className="px-2 py-0.5 rounded-full text-[11px] bg-slate-800 border border-slate-700 text-slate-300">
            {online === null ? 'checking…' : online ? `server connected · ${info.avd}` : 'server offline'}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={start}
            disabled={!online || running || (apps.length > 0 && !appId)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs bg-slate-100 text-slate-950 disabled:opacity-40 disabled:cursor-not-allowed hover:bg-white"
          >
            <Play className="w-3.5 h-3.5" /> Run on emulator
          </button>
          <button
            onClick={stop}
            disabled={!running}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs border border-slate-600 text-slate-200 disabled:opacity-40 disabled:cursor-not-allowed hover:border-slate-400"
          >
            <Square className="w-3.5 h-3.5" /> Stop
          </button>
        </div>
      </div>

      {online && (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="live-app" className="text-[11px] text-slate-400">App to test</label>
            <select
              id="live-app"
              value={appId ?? ''}
              onChange={(e) => setAppId(e.target.value || null)}
              disabled={running || apps.length === 0}
              className="bg-slate-950 border border-slate-700 rounded-lg px-2 py-1 text-xs text-slate-100 max-w-[260px] disabled:opacity-50"
            >
              {apps.length === 0 && <option value="">No app yet, add one</option>}
              {apps.map((a) => (
                <option key={a.id} value={a.id}>{a.name} · {a.package}</option>
              ))}
            </select>
            <button
              onClick={() => { setShowAdd((v) => !v); setAddError(null); }}
              disabled={running}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs border border-slate-600 text-slate-200 hover:border-slate-400 disabled:opacity-40"
            >
              {showAdd ? <X className="w-3.5 h-3.5" /> : <Plus className="w-3.5 h-3.5" />} {showAdd ? 'Close' : 'Add app'}
            </button>
            {appId && !apps.find((a) => a.id === appId)?.builtin && (
              <button
                onClick={removeApp}
                disabled={running}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs border border-slate-700 text-slate-300 hover:border-rose-400 hover:text-rose-300 disabled:opacity-40"
              >
                <Trash2 className="w-3.5 h-3.5" /> Remove
              </button>
            )}
            {appId && apps.find((a) => a.id === appId)?.has_login && (
              <span className="text-[10px] text-slate-500">login filled automatically</span>
            )}
          </div>

          {showAdd && (
            <div className="rounded-xl border border-slate-800 bg-slate-950 p-3 space-y-2">
              <p className="text-[12px] text-slate-300">
                Add an app you are allowed to test. The file stays on this computer (it is saved next to the live server, never uploaded to the website).
              </p>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                <label className="text-[11px] text-slate-400 space-y-1 md:col-span-2">
                  APK file
                  <input
                    type="file"
                    accept=".apk,application/vnd.android.package-archive"
                    onChange={(e) => chooseFile(e.target.files?.[0] ?? null)}
                    className="block w-full text-xs text-slate-300 file:mr-3 file:px-3 file:py-1 file:rounded-lg file:border-0 file:bg-slate-800 file:text-slate-100"
                  />
                </label>
                <label className="text-[11px] text-slate-400 space-y-1">
                  Name
                  <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} maxLength={64}
                    className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2 py-1 text-xs text-slate-100" />
                </label>
                <label className="text-[11px] text-slate-400 space-y-1">
                  Package (optional, read from the APK if empty)
                  <input value={form.pkg} onChange={(e) => setForm({ ...form, pkg: e.target.value })} placeholder="com.example.app" maxLength={64}
                    className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2 py-1 text-xs text-slate-100 font-mono" />
                </label>
                <label className="text-[11px] text-slate-400 space-y-1">
                  Username (optional)
                  <input value={form.user} onChange={(e) => setForm({ ...form, user: e.target.value })} maxLength={64} autoComplete="off"
                    className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2 py-1 text-xs text-slate-100" />
                </label>
                <label className="text-[11px] text-slate-400 space-y-1">
                  Password (optional)
                  <input type="password" value={form.pass} onChange={(e) => setForm({ ...form, pass: e.target.value })} maxLength={64} autoComplete="new-password"
                    className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2 py-1 text-xs text-slate-100" />
                </label>
              </div>
              {addError && <p className="text-[12px] text-rose-300">{addError}</p>}
              <button
                onClick={addApp}
                disabled={adding}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs bg-slate-100 text-slate-950 disabled:opacity-40 hover:bg-white"
              >
                <Plus className="w-3.5 h-3.5" /> {adding ? 'Adding…' : 'Add to list'}
              </button>
            </div>
          )}
        </div>
      )}

      {online === false && (
        <div className="rounded-xl border border-slate-800 bg-slate-950 p-3 text-[12px] text-slate-300 space-y-1.5">
          <p>Live mode needs the small local server (it drives your emulator). Start it in a terminal, then this page connects by itself. You add the apps to test from this page:</p>
          <pre className="font-mono text-[11px] text-slate-200 overflow-x-auto">{`python member3/live_server.py --avd YOUR_AVD_NAME --port ${livePort} --apps-dir .vulnscope/member3/apps --out .vulnscope/member3/screen_graph_live.json`}</pre>
          <p className="text-slate-500">This panel connects to {LIVE_URL} on the browser’s computer. The saved runs below remain available when the server is offline.</p>
        </div>
      )}

      {error && <p className="rounded-xl border border-rose-500/40 bg-slate-950 p-3 text-[12px] text-rose-300 font-mono">{error}</p>}

      {(running || count > 0) && (
        <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,1fr)_300px] gap-4">
          <div ref={box} className="min-w-0 overflow-auto rounded-xl border border-slate-800 bg-slate-950 max-h-[520px] min-h-[120px]">
            {count > 0 ? (
              <GraphSvg graph={graph} lay={lay} sel={sel} onSelect={setSelected} label="Live screen graph" />
            ) : (
              <p className="p-4 text-[12px] text-slate-500">Waiting for the first screen… (the emulator is booting)</p>
            )}
          </div>
          <div className="space-y-3">
            <div className="grid grid-cols-3 gap-2 text-center">
              {[['Status', state], ['Screens', count], ['Edges', graph.edges.length]].map(([k, v]) => (
                <div key={String(k)} className="rounded-lg border border-slate-800 bg-slate-950 py-2">
                  <p className="text-[10px] text-slate-500">{k}</p>
                  <p className="text-sm text-white tabular-nums">{v}</p>
                </div>
              ))}
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950 p-2 font-mono text-[11px] text-slate-300 space-y-0.5">
              {log.map((l, i) => <p key={i} className={i === log.length - 1 ? 'text-white' : undefined}>{l}</p>)}
              {log.length === 0 && <p className="text-slate-500">no activity yet</p>}
            </div>
            {selScreen && (
              <div className="rounded-lg border border-slate-800 bg-slate-950 p-2">
                <p className="text-[11px] text-slate-400 mb-1">{lay.placed.get(sel)?.name} · tappable ({selScreen.labels.length})</p>
                <div className="flex flex-wrap gap-1">
                  {selScreen.labels.map((l, i) => (
                    <span key={i} className="px-1.5 py-0.5 rounded bg-slate-800 border border-slate-700 text-[10px] text-slate-200">{l}</span>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {entries.length > 0 && (
        <div className="rounded-xl border border-slate-800 bg-slate-950 p-3 space-y-2">
          <p className="text-[12px] text-white">
            Opened from outside the app <span className="text-slate-500">({entries.length} exported activities / deep links)</span>
          </p>
          <div className="flex flex-wrap gap-1.5">
            {entries.map((en, i) => {
              const r = ENTRY_RESULT[en.result] ?? { text: en.result, tone: 'text-slate-300 border-slate-700' };
              return (
                <span key={i} className={`px-2 py-0.5 rounded border bg-slate-900 text-[10px] ${r.tone}`}>
                  {en.label.replace(/^(intent|deeplink): /, '')} · {r.text}
                </span>
              );
            })}
          </div>
          <p className="text-[11px] text-slate-500">
            Taps cannot reach these. “No screen” entries still count: another app can start them, they just show nothing.
          </p>
        </div>
      )}
    </div>
  );
}

export default function DynamicReconPage() {
  const [appId, setAppId] = useState('androgoat');
  const app = APPS.find((a) => a.id === appId)!;
  const lay = useMemo(() => layout(app.graph), [app]);
  const { placed, root } = lay;
  const [selected, setSelected] = useState<string | null>(null);
  const sel = (selected && app.graph.screens[selected] ? selected : root);
  const selScreen = app.graph.screens[sel];
  const selPlaced = placed.get(sel)!;

  const maxDepth = Math.max(...Object.values(app.graph.screens).map((s) => s.depth));
  const incoming = app.graph.edges.filter((e) => e[2] === sel);
  const outgoing = app.graph.edges.filter((e) => e[0] === sel);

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

      <LivePanel />

      {/* Saved results (the live run above is not stored here) */}
      <div className="pt-2 border-t border-slate-800">
        <h2 className="text-lg font-medium text-white">Previous runs</h2>
        <p className="text-xs text-slate-400 mt-1">
          Saved results of earlier real emulator runs. Pick the app with “Target App” at the top; the live run above is separate.
        </p>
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
            <GraphSvg graph={app.graph} lay={lay} sel={sel} onSelect={setSelected} label={`Screen graph of ${app.name}`} />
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
          <h2 className="text-sm font-medium text-white">Target scope filter — recorded proxy results</h2>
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
