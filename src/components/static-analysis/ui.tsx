import { ChevronLeft, ChevronRight, Search, Inbox } from 'lucide-react';
import { number } from './model';
export function Badge({children,tone='neutral'}:{children:React.ReactNode;tone?:string}) {
 return <span className={'sa-badge sa-'+tone}>{children}</span>;
}
export function Empty({children}:{children:React.ReactNode}) {
 return <div className="sa-empty"><Inbox size={22} aria-hidden="true"/><p>{children}</p></div>;
}
export function SearchBox({value,onChange,label}:{value:string;onChange:(v:string)=>void;label:string}) {
 return <div className="sa-search"><Search size={15} aria-hidden="true"/><input aria-label={label} placeholder={label} value={value} onChange={e=>onChange(e.target.value)}/></div>;
}
export function Pager({page,total,pageSize,onChange}:{page:number;total:number;pageSize:number;onChange:(p:number)=>void}) {
 const pages=Math.max(1,Math.ceil(total/pageSize));
 return <div className="sa-pager"><span>{total ? number(page*pageSize+1)+'–'+number(Math.min(total,(page+1)*pageSize)) : '0'} of {number(total)}</span><div>
 <button aria-label="Previous page" disabled={page===0} onClick={()=>onChange(page-1)}><ChevronLeft size={15}/></button>
 <span>{page+1} / {pages}</span><button aria-label="Next page" disabled={page+1>=pages} onClick={()=>onChange(page+1)}><ChevronRight size={15}/></button></div></div>;
}
export function Location({source,line}:{source:string;line?:number|null}) {
 return <span className="sa-location">{source}{line ? ' · L'+line : ''}</span>;
}
export function Info({label,children}:{label:string;children:React.ReactNode}) {
 return <div className="sa-info"><dt>{label}</dt><dd>{children}</dd></div>;
}
