'use client';
import { useMemo, useState } from 'react';
import { Braces, ChevronRight, FileCode2, Folder, Layers } from 'lucide-react';
import { AppSchema, CodeMethod, invocationLabel, number, title } from './model';
import { Badge, Empty, Info, Location, Pager, SearchBox } from './ui';

function Method({method}:{method:CodeMethod}) {
 const [open,setOpen]=useState(false);
 return <div className="sa-method">
  <button className="sa-method-title" aria-expanded={open} onClick={()=>setOpen(!open)}>
   <ChevronRight size={15} className={open?'sa-rotate':''}/><code>{method.signature}</code>
   <Badge>{method.kind==='constructor'?'Constructor':method.return_type || 'Unresolved'}</Badge>
  </button>
  {open&&<div className="sa-method-body">
   <Location source={method.source} line={method.line}/>
   <div className="sa-inline"><Badge>{method.provenance}</Badge><Badge tone={method.extraction_complete?'neutral':'warning'}>{method.extraction_complete?'Declaration extracted':'Incomplete extraction'}</Badge>
   {method.body_reconstruction==='stub'&&<Badge tone="warning">Reconstruction stub</Badge>}</div>
   <dl className="sa-info-grid"><Info label="Modifiers">{method.modifiers.join(' ')||'None'}</Info>
    <Info label="Annotations">{method.annotations.map(a=>'@'+a).join(', ')||'None'}</Info>
    <Info label="Parameters">{method.parameter_declarations.map(p=>(p.type||'Unknown')+' '+p.name).join(', ')||'None'}</Info></dl>
   <h4>Invocations <span>{number(method.invocations.length)}</span></h4>
   {method.invocations.length ? <ul className="sa-call-list">{method.invocations.slice(0,25).map((call,i)=><li key={i}><code>{invocationLabel(call)}</code><span>{call.line?'L'+call.line:'Line unavailable'}</span></li>)}</ul> : <p className="sa-muted">No invocation metadata extracted.</p>}
   {method.invocations.length>25&&<p className="sa-muted">Showing the first 25 invocations. The full inventory is available in the schema export.</p>}
  </div>}
 </div>;
}
export default function AstExplorer({report}:{report:AppSchema}) {
 const [query,setQuery]=useState(''),[origin,setOrigin]=useState('application');
 const [pkg,setPkg]=useState(''),[selected,setSelected]=useState(''),[packagePage,setPackagePage]=useState(0),[classPage,setClassPage]=useState(0),[methodPage,setMethodPage]=useState(0),[fieldPage,setFieldPage]=useState(0);
 const index=useMemo(()=>{
  const methods=new Map<string,CodeMethod[]>();
  report.methods.forEach(m=>{const list=methods.get(m.class_id)||[];list.push(m);methods.set(m.class_id,list);});
  return {methods,names:new Set(report.classes.map(c=>c.name))};
 },[report]);
 const filtered=useMemo(()=>report.classes.filter(c=>(origin==='all'||c.origin===origin)&&
  (c.name+' '+c.source).toLowerCase().includes(query.toLowerCase())),[report,origin,query]);
 const groups=useMemo(()=>{
  const map=new Map<string,typeof report.classes>();
  filtered.forEach(c=>{const key=c.package||'(default package)';const items=map.get(key)||[];items.push(c);map.set(key,items);});
  return Array.from(map.entries()).sort(([a],[b])=>a.localeCompare(b));
 },[filtered]);
 const activePackage=groups.find(([name])=>name===pkg)||groups[0];
 const classes=activePackage?.[1]||[];
 const chosen=filtered.find(c=>c.id===selected);
 const methods=chosen ? index.methods.get(chosen.id)||[] : [];
 function reset(){setSelected('');setPkg('');setPackagePage(0);setClassPage(0);setMethodPage(0);setFieldPage(0);}
 return <div className="sa-explorer">
  <aside className="sa-explorer-nav">
   <div className="sa-explorer-tools"><h3><Folder size={16}/> Code inventory</h3>
    <SearchBox label="Search classes or source paths" value={query} onChange={v=>{setQuery(v);reset();}}/>
    <label className="sa-control-label">Code origin<select value={origin} onChange={e=>{setOrigin(e.target.value);reset();}}>
     <option value="application">Application package</option><option value="dependency">Recognized dependencies</option><option value="unknown">Unknown origin</option><option value="all">All code</option>
    </select></label><p className="sa-muted">{number(filtered.length)} matching declarations</p>
   </div>
   <div className="sa-package-list" aria-label="Package hierarchy">
    {groups.slice(packagePage*15,(packagePage+1)*15).map(([name,items])=><div key={name}>
     <button className={'sa-package '+(activePackage?.[0]===name?'sa-selected':'')} aria-expanded={activePackage?.[0]===name} onClick={()=>{setPkg(name);setClassPage(0);}}>
      <ChevronRight size={13} className={activePackage?.[0]===name?'sa-rotate':''}/><Folder size={14}/><span>{name}</span><small>{items.length}</small>
     </button>
     {activePackage?.[0]===name&&<div className="sa-class-list">
      {classes.slice(classPage*40,(classPage+1)*40).map(c=>{
       const parent=c.name.slice(0,c.name.lastIndexOf('.'));
       const nested=index.names.has(parent);
       return <button className={'sa-class '+(chosen?.id===c.id?'sa-selected':'')} key={c.id} onClick={()=>{setSelected(c.id);setMethodPage(0);setFieldPage(0);}} aria-pressed={chosen?.id===c.id} style={{paddingLeft:nested?30:16}}>
        {nested?<Layers size={13}/>:<FileCode2 size={13}/>}<span>{c.name.startsWith(c.package+'.')?c.name.slice(c.package.length+1):c.name}</span>
        {!c.extraction_complete&&<span className="sa-warning-dot" title="Incomplete extraction"/>}
       </button>;
      })}
      <Pager page={classPage} total={classes.length} pageSize={40} onChange={setClassPage}/>
     </div>}
    </div>)}
    {!groups.length&&<Empty>No declarations match these filters.</Empty>}
   </div>
   <Pager page={packagePage} total={groups.length} pageSize={15} onChange={p=>{setPackagePage(p);setPkg(groups[p*15]?.[0]||'');setClassPage(0);}}/>
  </aside>
  <div className="sa-explorer-main">
   {chosen ? <>
    <div className="sa-detail-heading"><div><div className="sa-inline"><Badge>{title(chosen.kind)}</Badge><Badge>{title(chosen.origin)}</Badge><Badge tone={chosen.provenance==='tree-sitter'?'warning':'neutral'}>{chosen.provenance==='tree-sitter'?'Tree-sitter recovery':'javalang'}</Badge>
     {!chosen.extraction_complete&&<Badge tone="warning">Incomplete</Badge>}</div><h3>{chosen.name}</h3><Location source={chosen.source} line={chosen.line}/></div><Braces size={24}/></div>
    <dl className="sa-info-grid"><Info label="Package">{chosen.package||'Default package'}</Info><Info label="Modifiers">{chosen.modifiers.join(' ')||'None'}</Info>
     <Info label="Parent types">{chosen.parents.join(', ')||'None declared'}</Info><Info label="Implemented interfaces">{chosen.interfaces.join(', ')||'None extracted'}</Info>
     <Info label="Annotations">{chosen.annotations.map(a=>'@'+a).join(', ')||'None'}</Info><Info label="Origin evidence">{chosen.origin_reason}</Info></dl>
    {chosen.kind==='anonymous'&&<p className="sa-note">Anonymous class names are lexical labels. Their binary identity remains unresolved.</p>}
    <details className="sa-disclosure"><summary>Imports ({chosen.imports.length})</summary><ul className="sa-token-list">{chosen.imports.slice(0,80).map(i=><li key={i}><code>{i}</code></li>)}</ul>{chosen.imports.length>80&&<p>Full imports are available in the export.</p>}</details>
    <h3 className="sa-section-title">Fields <span>{number(chosen.field_declarations.length)}</span></h3>
    {chosen.field_declarations.length ? <><div className="sa-table-wrap"><table><thead><tr><th>Declaration</th><th>Type</th><th>Line</th></tr></thead><tbody>{chosen.field_declarations.slice(fieldPage*30,(fieldPage+1)*30).map((f,i)=><tr key={i}><td><code>{f.name}</code></td><td><code>{f.type||'Unresolved'}</code></td><td>{f.line||'—'}</td></tr>)}</tbody></table></div><Pager page={fieldPage} total={chosen.field_declarations.length} pageSize={30} onChange={setFieldPage}/></>:<p className="sa-muted">No fields extracted for this declaration.</p>}
    <h3 className="sa-section-title">Constructors & methods <span>{number(methods.length)}</span></h3>
    {methods.length ? <>{methods.slice(methodPage*20,(methodPage+1)*20).map(m=><Method key={m.id} method={m}/>)}<Pager page={methodPage} total={methods.length} pageSize={20} onChange={setMethodPage}/></>:<Empty>No method declarations extracted for this class.</Empty>}
   </> : <Empty>Select a declaration to inspect its fields, signatures and source evidence.</Empty>}
   <p className="sa-note">Declaration metadata and lexical relationships are shown. Whole-program call resolution and method bodies are outside this view.</p>
  </div>
 </div>;
}
