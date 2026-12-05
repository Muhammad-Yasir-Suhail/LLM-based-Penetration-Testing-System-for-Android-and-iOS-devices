export interface CodeClass {
 id:string; name:string; package:string; kind:string; source:string; line:number|null;
 provenance:string; extraction_complete:boolean; origin:string; origin_reason:string;
 imports:string[]; parents:string[]; superclasses:string[]; interfaces:string[]; annotations:string[]; modifiers:string[];
 fields:string[]; field_declarations:{name:string;type:string|null;line:number|null}[];
}
export interface CodeMethod {
 id:string; class_id:string; owner:string; name:string; signature:string; kind:string;
 source:string; line:number|null; provenance:string; extraction_complete:boolean;
 parameters:(string|null)[]; parameter_declarations:{name:string;type:string|null}[];
 return_type:string|null; modifiers:string[]; annotations:string[];
 body_reconstruction?:string; invocations:{name:string;qualifier:string;line:number|null}[];
}
export interface Evidence {
 id:string; source:string; line:number|null; context:string; owner?:string|null; detail?:Record<string,unknown>;
}
export interface Indicator {
 id:string;type:string;description:string;severity:string;confidence:string;category:string;owner:string|null;
 origin:string; evidence_refs:string[];standards:string[];remediation:string;
}
export interface Component {
 id:string;type:string;name:string;effective_exported:boolean|null;reasoning_rule:string;
 permission?:string|null;read_permission?:string|null;write_permission?:string|null;
 raw:Record<string,string>;evidence:string;
}
export interface AppSchema {
 schema_version:string;analysis_status:string;
 application:{package_name:string;version_name:string|null;version_code:number|null};
 sdk:{minSdkVersion:number|null;targetSdkVersion:number|null};
 artifact_hashes:{apk_sha256:string};
 artifacts:{java:number;smali:number;xml:number};
 parsing_statistics:{total:number;primary:number;fallback:number;incomplete:number;failed:number;skipped:number};
 classes:CodeClass[];methods:CodeMethod[];security_indicators:Indicator[];evidence:Evidence[];
 components:Component[];
 permissions:{kind:string;category:string;name:string|null;runtime_grant:string;raw:Record<string,string>}[];
 intent_filters:{component:string;actions:string[];categories:string[];data:Record<string,string>[]}[];
 deep_links:{component:string;schemes:string[];data:Record<string,string>[]}[];
 manifest:{application:Record<string,string>;interpretations:Record<string,{raw:string|null;value:boolean|null;reasoning_rule:string;evidence:string}>;
 metadata_provenance:Record<string,unknown>};
 code_classification:{counts:Record<string,number>;rule:string};
 toolchain:Record<string,{status:string;version:string|null;exit_code:number|null}>;
 decompilation_statistics?:{stub_methods:number};
 source_files:{source:string;parser:string;status:string;reason:string|null}[];
 warnings:string[];limitations:string[];
}
export interface Presentation {
 schema_bytes:number|null;
 telemetry:Record<string,{seconds?:number;peak_rss_bytes?:number;exit_code?:number|null;diagnostic_codes?:string[]}>|null;
}
export const number=(value:number)=>value.toLocaleString();
export const percent=(value:number,total:number)=>total ? (100*value/total).toFixed(1)+'%' : 'â€”';
export const size=(bytes:number)=>bytes>=1048576 ? (bytes/1048576).toFixed(1)+' MB' : (bytes/1024).toFixed(1)+' KB';
export const title=(value:string)=>value.replace(/_/g,' ').split(' ').map(word=>({api:'API',ast:'AST',sdk:'SDK',tls:'TLS',xml:'XML',webview:'WebView',jadx:'JADX',apktool:'Apktool'} as Record<string,string>)[word.toLowerCase()] || word.charAt(0).toUpperCase()+word.slice(1)).join(' ');
export function coverage(report:AppSchema) {
 const s=report.parsing_statistics;
 return {parsed:s.primary+s.fallback,complete:s.primary+s.fallback-s.incomplete,total:s.total};
}


export function completedStageState(
 report:Pick<AppSchema,'toolchain'|'artifacts'|'parsing_statistics'|'application'|'sdk'>,
 stage:string
):'completed'|'warning'|'failed' {
 if(stage==='jadx'||stage==='apktool') {
  const output=stage==='jadx' ? report.artifacts.java>0 : report.artifacts.smali>0||report.artifacts.xml>0;
  if(report.toolchain[stage]?.status!=='ok')return output?'warning':'failed';
  return output?'completed':'warning';
 }
 if(stage==='ast') {
  const stats=report.parsing_statistics;
  return !stats.total||stats.incomplete||stats.failed||stats.skipped ? 'warning':'completed';
 }
 if(stage==='manifest'&&(!report.application.package_name||report.sdk.targetSdkVersion===null))return 'warning';
 return 'completed';
}


export function invocationLabel(call:Pick<CodeMethod['invocations'][number],'name'|'qualifier'>) {
 const identifier=/^[A-Za-z_$][A-Za-z0-9_$]*(?:[.][A-Za-z_$][A-Za-z0-9_$]*)*$/;
 const receiver=identifier.test(call.qualifier)?call.qualifier+'.':'';
 return receiver+call.name+'()';
}
