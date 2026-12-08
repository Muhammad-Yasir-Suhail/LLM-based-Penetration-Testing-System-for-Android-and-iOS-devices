'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Activity, AlertCircle, ArrowUpRight, Check, CheckCircle2, ChevronRight, Copy, Download, FileArchive, FileCode2, FileJson2, GitBranch, Loader2, RefreshCw, ShieldCheck, UploadCloud, X } from 'lucide-react';
import { ViewTabs } from '@/components/ui/ViewTabs';
import { AppSchema, Presentation, completedStageState, coverage, number, percent, size, title } from './static-analysis/model';
import { Badge, Info } from './static-analysis/ui';
import AstExplorer from './static-analysis/AstExplorer';
import { Diagnostics, ManifestView, Overview, SecurityView } from './static-analysis/ResultViews';
import './static-analysis/static-analysis.css';

const endpoint='/api/static-engine';
const terminal=['completed','partial','failed'];
const stages=[
 {id:'validation',label:'APK validation',description:'Archive structure and SHA-256'},
 {id:'jadx',label:'Java decompilation',description:'JADX source reconstruction'},
 {id:'apktool',label:'Resource decoding',description:'Apktool, Smali and XML'},
 {id:'manifest',label:'Manifest extraction',description:'Application and component metadata'},
 {id:'ast',label:'AST & security review',description:'Java parsing and static indicators'},
 {id:'export',label:'Schema validation',description:'Validated JSON handoff'}
];
interface Health {available:boolean;tools:Record<string,boolean>;busy:boolean;max_apk_bytes:number}
interface Benchmark {id:string;name:string}
async function request<T>(url:string,options?:RequestInit):Promise<T> {
 const response=await fetch(url,{...options,cache:'no-store',signal:options?.signal ?
  AbortSignal.any([options.signal,AbortSignal.timeout(45000)]) : AbortSignal.timeout(45000)});
 const data=await response.json();
 if(!response.ok)throw new Error(data.error||'The request could not be completed.');
 return data as T;
}
function Pipeline({stage,report,lastStage,presentation}:{stage:string;report:AppSchema|null;lastStage:string;presentation:Presentation|null}) {
 const current=report ? stages.length : stages.findIndex(s=>s.id===stage);
 const failure=stage==='failed' ? stages.findIndex(s=>s.id===lastStage) : -1;
 function state(index:number) {
  const s=stages[index];
  if(report)return completedStageState(report,s.id);
  if(failure===index)return 'failed';
  if(index<(failure>=0?failure:current))return 'completed';
  if(index===current)return 'running';
  return 'pending';
 }
 return <section className="sa-surface sa-pipeline"><div className="sa-section-head"><h2>Analysis pipeline</h2><span>AST parsing and indicator analysis share one backend stage</span></div>
 <ol>{stages.map((s,i)=>{const status=state(i);const duration=presentation?.telemetry?.[s.id]?.seconds;return <li key={s.id} className={'sa-stage sa-stage-'+status}>
 <span className="sa-stage-marker">{status==='completed'?<Check size={14}/>:status==='running'?<Loader2 size={15} className="sa-spin"/>:status==='warning'?<AlertCircle size={14}/>:status==='failed'?<X size={14}/>:<span/>}</span>
 <div><strong>{s.label}</strong><p>{s.description}</p><small>{status==='warning'?'Review output':title(status)}{duration!==undefined?' · '+duration+' s':''}</small></div>
 </li>;})}</ol></section>;
}
function SchemaView({report,job,presentation,reachable}:{report:AppSchema;job:string;presentation:Presentation|null;reachable:boolean}) {
 const [preview,setPreview]=useState(false);
 return <section className="sa-surface"><div className="sa-schema-heading"><div className="sa-file-icon"><FileJson2 size={28}/></div><div><h3>app_schema.json</h3><p className="sa-muted">Versioned application metadata for downstream defensive review.</p></div><Badge tone="success"><CheckCircle2 size={12}/> Pipeline-validated</Badge></div>
 <dl className="sa-info-grid"><Info label="Schema version">{report.schema_version}</Info><Info label="Export size">{presentation?.schema_bytes ? size(presentation.schema_bytes):'Size unavailable'}</Info><Info label="Application">{report.application.package_name}</Info><Info label="Export status">{reachable ? "Available" : "Connection required"} · {title(report.analysis_status)} analysis</Info></dl>
 <div className="sa-actions"><a className="btn-app btn-app-primary" aria-disabled={!reachable} tabIndex={reachable?0:-1} onClick={e=>{if(!reachable)e.preventDefault();}} download="app_schema.json" href={endpoint+'?id='+job+'&schema=1&download=1'}><Download size={15}/>Download schema</a>
 <a className="btn-app btn-app-secondary" aria-disabled={!reachable} tabIndex={reachable?0:-1} onClick={e=>{if(!reachable)e.preventDefault();}} href={endpoint+'?id='+job+'&schema=1'} target="_blank" rel="noreferrer">Open full JSON<ArrowUpRight size={14}/></a></div>
 <div className="sa-disclosure"><button className="sa-text-button" aria-expanded={preview} onClick={()=>setPreview(!preview)}><ChevronRight size={14} className={preview?'sa-rotate':''}/>Preview export structure</button>
 {preview&&<pre className="sa-json-preview">{JSON.stringify({schema_version:report.schema_version,analysis_status:report.analysis_status,application:report.application,sdk:report.sdk,artifact_hashes:report.artifact_hashes,
   inventory:{classes:report.classes.length,methods:report.methods.length,components:report.components.length,security_indicators:report.security_indicators.length},parsing_statistics:report.parsing_statistics,
   sections:Object.keys(report)},null,2)}</pre>}</div><p className="sa-note">The preview contains metadata and section names. Full inventories are streamed through the export link.</p></section>;
}
export default function LocalStaticEngine() {
 const [job,setJob]=useState(''),[stage,setStage]=useState('Ready'),[lastStage,setLastStage]=useState('');
 const [report,setReport]=useState<AppSchema|null>(null),[presentation,setPresentation]=useState<Presentation|null>(null);
 const [connection,setConnection]=useState<'checking'|'online'|'offline'|'recovering'>('checking');
 const [toolsReady,setToolsReady]=useState<boolean|null>(null);
 const [serviceReachable,setServiceReachable]=useState(false);
 const [healthBusy,setHealthBusy]=useState(false),[benchmarks,setBenchmarks]=useState<Benchmark[]>([]);
 const [error,setError]=useState(''),[healthError,setHealthError]=useState('');
 const [limit,setLimit]=useState<number|null>(null),[file,setFile]=useState<File|null>(null),[benchmark,setBenchmark]=useState('');
 const [drag,setDrag]=useState(false),[loading,setLoading]=useState(false),[reconnect,setReconnect]=useState(0),[copied,setCopied]=useState(false);
 const [started,setStarted]=useState<number|null>(null),[elapsed,setElapsed]=useState(0);
 const input=useRef<HTMLInputElement>(null),submitting=useRef(false);
 const busy=loading||(!['Ready','Connection lost',...terminal].includes(stage)&&!!job)||stage==='Uploading';
 const health=useCallback(async()=>{
  setConnection('checking');
  try {
   const h=await request<Health>(endpoint+'?health=1');
   const ready=h.available&&h.tools.jadx&&h.tools.apktool;
   setServiceReachable(h.available);
   setToolsReady(ready);setConnection(ready?'online':'offline');setHealthBusy(h.busy);
   setLimit(Math.min(h.max_apk_bytes,64*1024*1024));
   setHealthError(ready?'':'Java, JADX or Apktool is unavailable. Check the local tool configuration.');
   setBenchmarks(await request<Benchmark[]>(endpoint+'?benchmarks=1'));
  } catch {
   setServiceReachable(false);setToolsReady(false);setConnection('offline');setHealthError('Start the local static analysis service, then check the connection again.');
  }
 },[]);
 useEffect(()=>{
  void health();
  const candidate=new URLSearchParams(window.location.search).get('analysis')||localStorage.getItem('vulnscope-static-job');
  if(candidate&&/^[a-f0-9]{32}$/.test(candidate)){
   setJob(candidate);setReconnect(n=>n+1);setStage('Reconnecting');localStorage.setItem('vulnscope-static-job',candidate);
  }
 },[health]);
 useEffect(()=>{
  if(!job)return;
  let active=true,retries=0,timer:ReturnType<typeof setTimeout>;
  const controller=new AbortController();
  async function poll(){
   try {
    const d=await request<{stage:string;reason?:string}>(endpoint+'?id='+job,{signal:controller.signal});
    if(!active)return;
    setStage(d.stage);setError('');setServiceReachable(true);
    if(stages.some(s=>s.id===d.stage))setLastStage(d.stage);
    if(terminal.includes(d.stage)){
     setHealthBusy(false);
     if(d.stage==='failed'){setLoading(false);setError(d.reason||'Analysis failed or was interrupted. Review the APK and local configuration.');return;}
     setLoading(true);
     const results=await Promise.allSettled([
      request<AppSchema>(endpoint+'?id='+job+'&schema=1',{signal:controller.signal}),
      request<Presentation>(endpoint+'?id='+job+'&presentation=1',{signal:controller.signal})
     ]);
     if(!active)return;
     if(results[0].status==='rejected')throw results[0].reason;
     const data=results[0].value;
     if(data.schema_version!=='1.1.0'||!data.code_classification)throw new Error('This historical report requires schema 1.1.0 re-extraction.');
     setReport(data);setPresentation(results[1].status==='fulfilled'?results[1].value:null);
     setLoading(false);setConnection('online');return;
    }
    retries=0;setConnection('online');
   } catch(e) {
    if(!active)return;
    setServiceReachable(false);setConnection('recovering');setError('Connection interrupted. '+(e instanceof Error?e.message:'Retrying the local service.'));
    if(++retries>=5){setStage('Connection lost');setLoading(false);setConnection('offline');return;}
   }
   if(active)timer=setTimeout(poll,Math.min(1500*2**retries,10000));
  }
  void poll();
  return ()=>{active=false;controller.abort();clearTimeout(timer);};
 },[job,reconnect]);
 useEffect(()=>{
  if(!busy||!started)return;
  const tick=()=>setElapsed(Math.floor((Date.now()-started)/1000));
  tick();const timer=setInterval(tick,1000);return ()=>clearInterval(timer);
 },[busy,started]);
 function selectFile(next:File){
  setError('');setBenchmark('');setFile(null);
  if(!next.name.toLowerCase().endsWith('.apk')){setError('Choose an Android APK file.');return;}
  if(limit!==null&&next.size>limit){setError('This file exceeds the '+size(limit)+' upload limit.');return;}
  if(!next.size){setError('The selected file is empty.');return;}
  setFile(next);
 }
 async function start(){
  if(submitting.current||busy||connection!=='online'||toolsReady!==true||(!file&&!benchmark))return;
  submitting.current=true;setStage('Uploading');setError('');setReport(null);setPresentation(null);setJob('');setLastStage('');
  localStorage.removeItem('vulnscope-static-job');setStarted(Date.now());setElapsed(0);
  try {
   const d=await request<{id:string}>(endpoint+(benchmark?'?benchmark='+benchmark:''),{method:'POST',headers:file && !benchmark ? {'X-Apk-Name':encodeURIComponent(file.name)} : undefined,body:benchmark?undefined:file});
   localStorage.setItem('vulnscope-static-job',d.id);
   const url=new URL(window.location.href);url.searchParams.set('analysis',d.id);window.history.replaceState(window.history.state,'',url);
   setJob(d.id);setStage('queued');setHealthBusy(false);
  }catch(e){setStage('Ready');setError(e instanceof Error?e.message:'Upload could not be completed.');}
  finally{submitting.current=false;}
 }
 const engineLabel=connection==='checking'||toolsReady===null?'Checking':connection==='recovering'||stage==='Reconnecting'?'Recovering connection':connection==='offline'||toolsReady===false?'Offline':stages.some(s=>s.id===stage)||stage==='queued'||healthBusy?'Analyzing':'Online';
 const engineTone=engineLabel==='Offline'?'offline':engineLabel==='Checking'?'checking':engineLabel==='Recovering connection'?'recovering':'online';
 const c=report?coverage(report):null;
 const metrics=report?[
  ['Java files',report.artifacts.java,FileCode2],['Smali files',report.artifacts.smali,FileArchive],['XML files',report.artifacts.xml,FileCode2],
  ['Classes',report.classes.length,GitBranch],['Methods',report.methods.length,GitBranch],['Components',report.components.length,Activity],
  ['Requested permissions',report.permissions.filter(p=>p.category==='requested').length,ShieldCheck],['Static indicators',report.security_indicators.length,ShieldCheck]
 ] as const:[];
 return <div className="sa-workspace">
  <div className="sa-page-heading"><div><div className="sa-eyebrow"><ShieldCheck size={14}/> Application security</div><h1>Static Analysis</h1><p>Inspect Android applications through decompilation, Manifest metadata and evidence-backed code analysis.</p></div>
   <div className="sa-engine-state" role="status"><span className={'sa-live-dot sa-live-'+engineTone}/><span>Static Analysis Engine<strong>{engineLabel}</strong></span><button aria-label="Check engine connection" onClick={health} disabled={connection==='checking'}><RefreshCw size={15} className={connection==='checking'?'sa-spin':''}/></button></div>
  </div>
  {(healthError||connection==='offline')&&<div className="sa-notice" role="alert"><AlertCircle size={18}/><div><strong>Local engine connection</strong><p>{healthError||"The local service connection is unavailable. Start the service and check again."}</p><code>.venv/Scripts/python -m backend.static_engine.api</code></div></div>}
  <section id="intake" className="sa-intake sa-surface"><div className="sa-section-head"><div><h2>Analyze an application</h2><p className="sa-muted">Upload an APK or choose an educational benchmark.</p></div>{job&&<Badge tone={stage==='partial'?'warning':stage==='failed'?'danger':'neutral'}>{loading?'Loading results':title(stage)}</Badge>}</div>
  <div className="sa-intake-grid"><div>
   <input ref={input} className="sa-file-input" tabIndex={-1} type="file" accept=".apk" aria-label="Select APK file" disabled={busy} onChange={e=>{if(e.target.files?.[0])selectFile(e.target.files[0]);e.target.value='';}}/>
   <div className={'sa-dropzone '+(drag?'sa-dragging':'')} onDragOver={e=>{e.preventDefault();if(!busy)setDrag(true);}} onDragLeave={()=>setDrag(false)} onDrop={e=>{e.preventDefault();setDrag(false);if(!busy&&e.dataTransfer.files[0])selectFile(e.dataTransfer.files[0]);}}>
    <div className="sa-upload-icon"><UploadCloud size={24}/></div><strong>{file?file.name:'Drop your APK here'}</strong><p>{file?size(file.size):'Android application package · .apk'}</p>
    <div className="sa-actions"><button className="btn-app btn-app-secondary" disabled={busy} onClick={()=>input.current?.click()}>{file?'Replace file':'Browse files'}</button>{file&&<button className="sa-text-button" disabled={busy} onClick={()=>setFile(null)}><X size={14}/>Remove</button>}</div>
    <small>{limit!==null?'Maximum upload '+size(limit):'Connect the engine to confirm the upload limit'}</small>
   </div><p className="sa-note"><ShieldCheck size={13}/> Analyze applications you own or are explicitly authorized to review.</p>
  </div><div className="sa-benchmarks"><h3>Educational benchmarks</h3><p className="sa-muted">Local APKs run through the same analysis pipeline.</p>
   {benchmarks.length?benchmarks.map(b=><button key={b.id} aria-pressed={benchmark===b.id} className={'sa-benchmark '+(benchmark===b.id?'sa-selected':'')} disabled={busy} onClick={()=>{setBenchmark(b.id);setFile(null);setError('');}}><FileArchive size={19}/><span><strong>{b.name}</strong><small>{b.id==='hello'?'Minimal Android application':'Educational security review fixture'}</small></span><span className="sa-radio">{benchmark===b.id&&<span/>}</span></button>):<p className="sa-note">Available benchmarks appear after the engine connects.</p>}
  </div></div>
  <div className="sa-intake-footer"><div>{error&&<p role="alert" className="sa-error"><AlertCircle size={15}/>{error}</p>}{stage==='Connection lost'&&<button className="sa-text-button" onClick={()=>{setStage('Reconnecting');setReconnect(n=>n+1);}}>Reconnect to analysis</button>}{busy&&started&&<span className="sa-muted">Elapsed in this browser · {Math.floor(elapsed/60)}m {elapsed%60}s</span>}</div>
   <button className="btn-app btn-app-primary" disabled={busy||healthBusy||connection!=='online'||toolsReady!==true||(!file&&!benchmark)} onClick={start}>{busy?<Loader2 size={15} className="sa-spin"/>:<Activity size={15}/>} {busy?'Analysis in progress':'Start Analysis'}</button></div>
  </section>
  {(job||report)&&<Pipeline stage={stage} report={report} lastStage={lastStage} presentation={presentation}/>}
  {loading&&!report&&<div className="sa-loading" role="status"><Loader2 size={22} className="sa-spin"/><div><strong>Loading the validated analysis</strong><p>Large source inventories may take a moment to open.</p></div></div>}
  {report&&<>
   <section className="sa-identity sa-surface"><div className="sa-app-symbol"><FileArchive size={26}/></div><div className="sa-identity-main"><div className="sa-inline"><Badge>Android</Badge><Badge tone={report.analysis_status==='partial'?'warning':'success'}>{title(report.analysis_status)} analysis</Badge></div><h2>{report.application.package_name}</h2><p>Version {report.application.version_name??'unknown'} ({report.application.version_code??'unknown'}) <span>·</span> Minimum SDK {report.sdk.minSdkVersion??'unknown'} <span>·</span> Target SDK {report.sdk.targetSdkVersion??'unknown'}</p>
   <button className="sa-hash" title={report.artifact_hashes.apk_sha256} aria-label="Copy APK SHA-256" onClick={async()=>{try{await navigator.clipboard.writeText(report.artifact_hashes.apk_sha256);setCopied(true);setTimeout(()=>setCopied(false),2000);}catch{setError('Clipboard unavailable. The full hash is included in the JSON schema.');}}}><span>SHA-256</span><code>{report.artifact_hashes.apk_sha256.slice(0,18)}…{report.artifact_hashes.apk_sha256.slice(-12)}</code>{copied?<Check size={13}/>:<Copy size={13}/>}<span>{copied?'Copied':'Copy'}</span></button></div>
   <a className="btn-app btn-app-secondary" aria-disabled={!serviceReachable} tabIndex={serviceReachable?0:-1} onClick={e=>{if(!serviceReachable)e.preventDefault();}} href={endpoint+'?id='+job+'&schema=1&download=1'} download="app_schema.json"><Download size={14}/>Export schema</a></section>
   <div className="sa-metrics">{metrics.map(([label,value,Icon])=><div className="sa-metric" key={label}><span><Icon size={14}/>{label}</span><strong>{number(value)}</strong></div>)}<div className="sa-metric sa-metric-coverage"><span><CheckCircle2 size={14}/>Complete syntax coverage</span><strong>{percent(c!.complete,c!.total)}</strong><small>{percent(c!.parsed,c!.total)} parsed, including recovery</small></div></div>
   <ViewTabs label="Static analysis results" param="section" keepMounted views={[
    {id:'overview',label:'Overview',content:<Overview report={report} presentation={presentation}/>},
    {id:'manifest',label:'Android Manifest',content:<ManifestView report={report}/>},
    {id:'ast',label:'AST Explorer',content:<AstExplorer report={report}/>},
    {id:'indicators',label:'Security Indicators',count:report.security_indicators.length,content:<><a className="btn-app btn-app-secondary" href={'/copilot?analysis='+job}>Review with Copilot</a><SecurityView report={report}/></>},
    {id:'diagnostics',label:'Diagnostics',count:report.warnings.length,content:<Diagnostics report={report} presentation={presentation}/>},
    {id:'schema',label:'JSON Schema',content:<SchemaView report={report} job={job} presentation={presentation} reachable={serviceReachable}/>}
   ]}/>
  </>}
 </div>;
}
