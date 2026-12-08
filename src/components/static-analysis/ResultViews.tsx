'use client';
import { useMemo, useState } from 'react';
import { AlertTriangle, CheckCircle2, ExternalLink, FileWarning, ShieldCheck } from 'lucide-react';
import { AppSchema, Presentation, coverage, number, percent, size, title } from './model';
import { Badge, Empty, Info, Location, Pager, SearchBox } from './ui';

export function OriginDistribution({report}:{report:AppSchema}) {
 const counts=report.code_classification.counts;
 const total=report.classes.length;
 const items=[['application','Application package'],['dependency','Recognized dependencies'],['unknown','Unknown origin']];
 return <section className="sa-surface"><div className="sa-section-head"><h3>Code composition</h3><span>{number(total)} classes</span></div>
 <div className="sa-distribution" role="img" aria-label={items.map(([key,label])=>label+' '+number(counts[key]||0)).join(', ')}>
  {items.map(([key])=><div key={key} className={'sa-origin-'+key} style={{width:total ? ((counts[key]||0)/total*100)+'%':'0%'}}/>)}
 </div><div className="sa-origin-legend">{items.map(([key,label])=><div key={key}><span className={'sa-dot sa-origin-'+key}/><span>{label}</span><strong>{number(counts[key]||0)}</strong><small>{percent(counts[key]||0,total)}</small></div>)}</div>
 <p className="sa-note">{report.code_classification.rule}</p></section>;
}
export function Overview({report,presentation}:{report:AppSchema;presentation:Presentation|null}) {
 const c=coverage(report);
 return <div className="sa-overview-grid"><OriginDistribution report={report}/>
 <section className="sa-surface"><div className="sa-section-head"><h3>Extraction coverage</h3><Badge>Source files</Badge></div>
 <div className="sa-coverage-number">{percent(c.complete,c.total)}<span>complete syntax coverage</span></div>
 <div className="sa-track"><div style={{width:c.total ? c.complete/c.total*100+'%':'0%'}}/></div>
 <dl className="sa-info-grid"><Info label="Parsed, including recovery">{number(c.parsed)} / {number(c.total)} · {percent(c.parsed,c.total)}</Info>
 <Info label="Recovered with syntax errors">{number(report.parsing_statistics.incomplete)}</Info>
 <Info label="Skipped by limits">{number(report.parsing_statistics.skipped)}</Info><Info label="Parsing failures">{number(report.parsing_statistics.failed)}</Info></dl>
 <p className="sa-note">Coverage measures generated Java files. Reconstructed method stubs can remain inside successfully parsed files.</p></section>
 <section className="sa-surface"><div className="sa-section-head"><h3>Decoder execution</h3><ShieldCheck size={17}/></div>
 <div className="sa-table-wrap"><table><thead><tr><th>Tool</th><th>Version</th><th>Outcome</th><th>Duration</th><th>Peak RSS</th></tr></thead><tbody>{Object.entries(report.toolchain).map(([name,t])=><tr key={name}><td>{name==='jadx'?'JADX':'Apktool'}</td><td>{t.version||'Unknown'}</td><td><Badge tone={t.status==='ok'?'success':'warning'}>{t.status==='ok'?'Completed':t.status==='failed'&&report.artifacts.java>0&&name==='jadx'?'Partial Java reconstruction':title(t.status)}</Badge></td><td>{presentation?.telemetry?.[name]?.seconds!==undefined ? presentation.telemetry[name].seconds+' s':'Unavailable'}</td><td>{presentation?.telemetry?.[name]?.peak_rss_bytes!==undefined ? size(presentation.telemetry[name].peak_rss_bytes!):'Unavailable'}</td></tr>)}</tbody></table></div>
 <p className="sa-note">Execution telemetry is shown when present in the local workspace. RSS samples cover the direct decoder process.</p></section></div>;
}
export function ManifestView({report}:{report:AppSchema}) {
 const [view,setView]=useState('components'),[query,setQuery]=useState(''),[type,setType]=useState('all'),[page,setPage]=useState(0);
 const match=(value:unknown)=>JSON.stringify(value).toLowerCase().includes(query.toLowerCase());
 const components=report.components.filter(c=>(type==='all'||c.type===type)&&match([c.name,c.permission,c.type]));
 const permissions=report.permissions.filter(p=>(type==='all'||p.category===type)&&match(p.name));
 const intents=report.intent_filters.filter(match),links=report.deep_links.filter(match);
 function change(value:string){setView(value);setType('all');setPage(0);setQuery('');}
 return <section className="sa-surface"><div className="sa-toolbar"><div><h3>Android Manifest</h3><p className="sa-muted">Component exposure, permission declarations and application configuration.</p></div>
 <label className="sa-control-label">Manifest section<select value={view} onChange={e=>change(e.target.value)}><option value="components">Components</option><option value="permissions">Permissions</option><option value="intents">Intent filters</option><option value="links">Deep links</option><option value="configuration">Security configuration</option></select></label></div>
 <div className="sa-filter-row"><SearchBox label="Search Manifest metadata" value={query} onChange={v=>{setQuery(v);setPage(0);}}/>
 {(view==='components'||view==='permissions')&&<select aria-label="Manifest type" value={type} onChange={e=>{setType(e.target.value);setPage(0);}}>
 <option value="all">All {view}</option>{(view==='components'?['activity','activity-alias','service','receiver','provider']:['requested','declared']).map(t=><option key={t} value={t}>{title(t)}</option>)}</select>}</div>
 {view==='components'&&<><div className="sa-table-wrap"><table><thead><tr><th>Component</th><th>Export status</th><th>Protection</th></tr></thead><tbody>{components.slice(page*20,(page+1)*20).map(c=><tr key={c.id}><td><Badge>{title(c.type)}</Badge><strong className="sa-cell-name">{c.name}</strong><details className="sa-inline-details"><summary>Interpretation & evidence</summary><p>{c.reasoning_rule}</p><Location source={c.evidence}/>{c.raw.targetActivity&&<p>Target activity · {c.raw.targetActivity}</p>}</details></td>
 <td><Badge tone={c.effective_exported===true?'warning':'neutral'}>{c.effective_exported===null?'Unknown':c.effective_exported?'Exported':'Internal'}</Badge><small className="sa-block">{c.raw.exported!==undefined?'Explicit attribute · '+c.raw.exported:'Default / inferred'}</small></td>
 <td>{c.permission||'No component permission extracted'}{c.read_permission&&<small className="sa-block">Read · {c.read_permission}</small>}{c.write_permission&&<small className="sa-block">Write · {c.write_permission}</small>}</td></tr>)}</tbody></table></div>
 {!components.length&&<Empty>No matching components.</Empty>}<Pager page={page} total={components.length} pageSize={20} onChange={setPage}/><p className="sa-note">Exported components describe application entry points. Their presence alone does not establish exploitability.</p></>}
 {view==='permissions'&&<><p className="sa-note">Requested permissions and custom declarations are extracted from the Manifest. Runtime grants remain unknown.</p><div className="sa-table-wrap"><table><thead><tr><th>Permission</th><th>Declaration</th><th>Runtime grant</th></tr></thead><tbody>{permissions.slice(page*25,(page+1)*25).map((p,i)=><tr key={i}><td><code>{p.name||'Unresolved name'}</code>{p.raw.protectionLevel&&<small className="sa-block">Protection · {p.raw.protectionLevel}</small>}</td><td><Badge>{p.category==='declared'?'Custom permission':title(p.category)}</Badge></td><td>{title(p.runtime_grant)}</td></tr>)}</tbody></table></div>{!permissions.length&&<Empty>No matching permission declarations.</Empty>}<Pager page={page} total={permissions.length} pageSize={25} onChange={setPage}/></>}
 {view==='intents'&&<>{intents.slice(page*20,(page+1)*20).map((f,i)=><article className="sa-record" key={i}><h4>{f.component}</h4><dl className="sa-info-grid"><Info label="Actions">{f.actions.join(', ')||'None'}</Info><Info label="Categories">{f.categories.join(', ')||'None'}</Info></dl>{f.data.slice(0,30).map((d,j)=><p className="sa-data-attributes" key={j}>{Object.entries(d).map(([k,v])=><span key={k}><b>{k}</b> {v}</span>)}</p>)}</article>)}{!intents.length&&<Empty>No matching intent filters.</Empty>}<Pager page={page} total={intents.length} pageSize={20} onChange={setPage}/></>}
 {view==='links'&&<>{links.slice(page*20,(page+1)*20).map((f,i)=><article className="sa-record" key={i}><h4>{f.component}</h4><div className="sa-inline">{f.schemes.map(s=><Badge key={s}>{s}</Badge>)}</div>{f.data.slice(0,30).map((d,j)=><p className="sa-data-attributes" key={j}>{Object.entries(d).map(([k,v])=><span key={k}><b>{k}</b> {v}</span>)}</p>)}</article>)}{!links.length&&<Empty>No deep-link declarations match.</Empty>}<Pager page={page} total={links.length} pageSize={20} onChange={setPage}/><p className="sa-note">Data attributes are preserved as declared alternatives.</p></>}
 {view==='configuration'&&<div className="sa-config-grid">{Object.entries(report.manifest.interpretations||{}).filter(match).map(([name,c])=><article className="sa-record" key={name}><div className="sa-section-head"><h4>{name}</h4><Badge tone={c.value===true?'warning':'neutral'}>{c.value===null?'Unresolved':c.value?'Enabled':'Disabled'}</Badge></div><p className="sa-muted">{c.reasoning_rule}</p><p className="sa-muted">Raw attribute · {c.raw??'Omitted'}</p><Location source={c.evidence}/></article>)}
 {report.manifest.application.networkSecurityConfig&&<article className="sa-record"><h4>Network security configuration</h4><code>{report.manifest.application.networkSecurityConfig}</code><p className="sa-muted">Resource reference retained for review.</p></article>}</div>}
 </section>;
}
function standardUrl(id:string) {
 if(id.startsWith('CWE-'))return 'https://cwe.mitre.org/data/definitions/'+id.slice(4)+'.html';
 if(id.startsWith('MASVS-'))return 'https://mas.owasp.org/MASVS/';
 return undefined;
}
export function SecurityView({report}:{report:AppSchema}) {
 const [query,setQuery]=useState(''),[category,setCategory]=useState('all'),[confidence,setConfidence]=useState('all'),[origin,setOrigin]=useState('application'),[page,setPage]=useState(0);
 const evidence=useMemo(()=>new Map(report.evidence.map(e=>[e.id,e])),[report]);
 const items=useMemo(()=>report.security_indicators.filter(i=>(category==='all'||i.type===category)&&(confidence==='all'||i.confidence===confidence)&&
  (origin==='all'||i.origin===origin||i.type==='manifest_configuration')&&(i.description+' '+i.owner+' '+i.type).toLowerCase().includes(query.toLowerCase())),[report,query,category,confidence,origin]);
 return <section className="sa-surface"><div className="sa-toolbar"><div><h3>Security review indicators</h3><p className="sa-muted">Static evidence for defensive review. Confidence describes the match.</p></div><Badge>{number(items.length)} matches</Badge></div>
 <div className="sa-filter-row"><SearchBox label="Search security indicators" value={query} onChange={v=>{setQuery(v);setPage(0);}}/>
 <select aria-label="Indicator category" value={category} onChange={e=>{setCategory(e.target.value);setPage(0);}}><option value="all">All categories</option>{Array.from(new Set(report.security_indicators.map(i=>i.type))).sort().map(t=><option key={t} value={t}>{title(t)}</option>)}</select>
 <select aria-label="Indicator confidence" value={confidence} onChange={e=>{setConfidence(e.target.value);setPage(0);}}><option value="all">All confidence levels</option>{['high','medium','low'].map(c=><option key={c} value={c}>{title(c)}</option>)}</select>
 <select aria-label="Indicator code origin" value={origin} onChange={e=>{setOrigin(e.target.value);setPage(0);}}><option value="application">Application package</option><option value="dependency">Dependencies</option><option value="unknown">Unknown origin</option><option value="all">All code</option></select></div>
 {items.slice(page*15,(page+1)*15).map(i=><article className="sa-indicator" key={i.id}><div className="sa-indicator-heading"><div className="sa-indicator-icon"><ShieldCheck size={18}/></div><div><h4>{title(i.type)}</h4><div className="sa-inline"><Badge tone={i.confidence==='high'?'warning':'neutral'}>{title(i.confidence)} confidence</Badge><Badge>{title(i.category)}</Badge><Badge>{title(i.origin)}</Badge></div></div></div>
 <p>{i.description}</p>{i.owner&&<code className="sa-owner">{i.owner}</code>}
 <div className="sa-evidence">{i.evidence_refs.slice(0,10).map(id=>{const e=evidence.get(id);return e ? <div key={id}><Location source={e.source} line={e.line}/>{e.context!==i.description&&<p>{e.context}</p>}{e.detail&&Object.keys(e.detail).length>0&&<details><summary>Redacted evidence details</summary><pre>{JSON.stringify(e.detail,null,2).slice(0,2400)}</pre></details>}</div>:null;})}</div>
 <div className="sa-remediation"><strong>Defensive guidance</strong><p>{i.remediation}</p></div>
 <div className="sa-inline">{i.standards.map(s=>standardUrl(s)?<a className="sa-standard" key={s} href={standardUrl(s)} target="_blank" rel="noreferrer">{s}<ExternalLink size={11}/></a>:<Badge key={s}>{s}</Badge>)}</div>
 </article>)}{!items.length&&<Empty>No static indicators match these filters.</Empty>}<Pager page={page} total={items.length} pageSize={15} onChange={setPage}/></section>;
}
export function Diagnostics({report,presentation}:{report:AppSchema;presentation:Presentation|null}) {
 const [query,setQuery]=useState(''),[filter,setFilter]=useState('affected'),[page,setPage]=useState(0);
 const files=report.source_files.filter(f=>(filter==='all'||(filter==='affected'?f.status!=='complete':f.status===filter))&&f.source.toLowerCase().includes(query.toLowerCase()));
 const stats=report.parsing_statistics;
 const stubs=useMemo(()=>report.methods.filter(m=>m.body_reconstruction==='stub'),[report.methods]);
 const unresolved=[
  ...Object.entries(report.sdk).filter(([,v])=>v===null).map(([k])=>k),
  ...Object.entries(report.application).filter(([,v])=>v===null||v==='').map(([k])=>k),
  ...Object.entries(report.manifest.interpretations||{}).filter(([,v])=>v.value===null).map(([k])=>k),
  ...report.components.filter(c=>c.effective_exported===null).map(c=>'Export status · '+c.name)
 ];
 return <section className="sa-surface"><div className="sa-toolbar"><div><h3>Diagnostics & limitations</h3><p className="sa-muted">Source fidelity, parser recovery and resource boundaries.</p></div><Badge tone={report.analysis_status==='partial'?'warning':'neutral'}>{title(report.analysis_status)}</Badge></div>
 <div className="sa-diagnostic-grid">
 {Object.entries(report.toolchain).map(([name,t])=><article className="sa-record" key={name}><h4>{name==='jadx'?'JADX decompilation':'Apktool decoding'}</h4><p>{t.status==='ok'?'Decoder completed with exit code 0.':name==='jadx'&&t.status==='failed'&&report.artifacts.java>0?'JADX produced usable output with reconstruction errors.':'Decoder outcome · '+t.status}</p><Badge tone={t.status==='ok'?'success':'warning'}>Exit {t.exit_code??'unavailable'}</Badge>
 {presentation?.telemetry?.[name]?.diagnostic_codes?.length ? <details><summary>Technical diagnostics</summary><ul>{presentation.telemetry[name].diagnostic_codes!.map(code=><li key={code}><code>{code}</code></li>)}</ul></details>:null}</article>)}
 <article className="sa-record"><h4>Reconstruction stubs</h4><strong className="sa-diagnostic-count">{number(report.decompilation_statistics?.stub_methods||0)}</strong><p className="sa-muted">JADX emitted declarations for these methods but could not reconstruct their bodies. Their files can still pass syntax parsing.</p>{stubs.length>0&&<details><summary>Inspect affected methods</summary><ul>{stubs.slice(0,20).map(m=><li key={m.id}><code>{m.signature}</code><Location source={m.source} line={m.line}/></li>)}</ul>{stubs.length>20&&<small>Showing the first 20 of {number(stubs.length)} methods.</small>}</details>}</article>
 <article className="sa-record"><h4>Syntax recovery</h4><strong className="sa-diagnostic-count">{number(stats.fallback)}</strong><p className="sa-muted">{number(stats.incomplete)} retain syntax errors. {number(stats.failed)} failed parsing.</p></article>
 <article className="sa-record"><h4>Resource limits</h4><strong className="sa-diagnostic-count">{number(stats.skipped)}</strong><p className="sa-muted">Source files skipped by configured limits. Individual reasons appear below.</p></article>
 <article className="sa-record"><h4>Unresolved metadata</h4><strong className="sa-diagnostic-count">{number(unresolved.length)}</strong><p className="sa-muted">Uncertain SDK, application configuration or component export interpretations.</p>{unresolved.length>0&&<details><summary>Fields requiring review</summary><ul>{unresolved.slice(0,30).map(k=><li key={k}>{k}</li>)}</ul></details>}</article></div>
 {report.warnings.length>0&&<div className="sa-notice"><AlertTriangle size={17}/><div><h4>Analysis warnings</h4><ul>{report.warnings.map(w=><li key={w}>{w==='jadx failed'&&report.artifacts.java>0?'JADX returned a nonzero exit code with usable Java output.':w}</li>)}</ul></div></div>}
 <h3 className="sa-section-title">Source diagnostics</h3>
 <p className="sa-muted">Of {number(stats.total)} Java files, {number(stats.primary + stats.fallback - stats.incomplete)} parsed completely, {number(stats.incomplete)} parsed partially, {number(stats.skipped)} were skipped and {number(stats.failed)} failed. The default view shows only files requiring review.</p>
 <div className="sa-filter-row"><SearchBox label="Search source diagnostics" value={query} onChange={v=>{setQuery(v);setPage(0);}}/><select aria-label="Source diagnostic status" value={filter} onChange={e=>{setFilter(e.target.value);setPage(0);}}><option value="affected">Files requiring review</option><option value="all">All source files</option><option value="complete">Complete</option>{['incomplete','failed','skipped'].map(s=><option key={s} value={s}>{title(s)}</option>)}</select></div>
 <div className="sa-table-wrap"><table><thead><tr><th>Source</th><th>State</th><th>Reason</th></tr></thead><tbody>{files.slice(page*20,(page+1)*20).map(f=><tr key={f.source}><td><Location source={f.source}/></td><td><Badge tone={f.status==='complete'?'success':'warning'}>{title(f.status)}</Badge></td><td>{f.reason||(f.status==='complete'?f.parser:'No additional diagnostic')}</td></tr>)}</tbody></table></div>{!files.length&&<Empty>No source diagnostics match.</Empty>}<Pager page={page} total={files.length} pageSize={20} onChange={setPage}/>
 <h3 className="sa-section-title">Static analysis boundaries</h3><ul className="sa-limitations">{report.limitations.map(l=><li key={l}><FileWarning size={15}/><span>{l}</span></li>)}</ul>
 </section>;
}
