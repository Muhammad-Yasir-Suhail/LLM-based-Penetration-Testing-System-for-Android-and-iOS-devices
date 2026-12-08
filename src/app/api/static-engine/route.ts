import { NextRequest, NextResponse } from 'next/server';
import fs from 'node:fs/promises';
import path from 'node:path';
export const runtime = 'nodejs';
async function bridge(req: NextRequest) {
  if (process.env.VERCEL) return NextResponse.json({error:'Local AST engine requires the local dashboard.'},{status:503});
  const origin = req.headers.get('origin');
  if (origin) {
    let parsedOrigin: URL;
    try { parsedOrigin = new URL(origin); }
    catch { return NextResponse.json({error:'Invalid origin.'},{status:403}); }
    const host = req.headers.get('host') || '';
    if (parsedOrigin.host !== host && !(['127.0.0.1','localhost'].includes(parsedOrigin.hostname) &&
      ['127.0.0.1','localhost'].includes(req.nextUrl.hostname) && parsedOrigin.port === req.nextUrl.port)) {
      return NextResponse.json({error:'Origin does not match the local dashboard.'},{status:403});
    }
  }
  const id = req.nextUrl.searchParams.get('id');
  if (req.method === 'GET' && !req.nextUrl.searchParams.has('health') && !req.nextUrl.searchParams.has('benchmarks') && !/^[a-f0-9]{32}$/.test(id || '')) return NextResponse.json({error:'Invalid job'},{status:400});
  try {
    const token = (await fs.readFile(path.join(process.cwd(),'.vulnscope/service-token'),'utf8')).trim();
    const query = req.nextUrl.searchParams;
    if (req.method==='GET' && query.has('presentation')) {
      const jobs=process.env.VULNSCOPE_JOBS || path.join(process.cwd(),'.vulnscope/jobs');
      const directory=path.join(jobs,id!);
      const [stat,telemetry]=await Promise.all([
        fs.stat(path.join(directory,'app_schema.json')).catch(()=>null),
        fs.readFile(path.join(directory,'telemetry.json'),'utf8').then(JSON.parse).catch(()=>null)
      ]);
      return NextResponse.json({schema_bytes:stat?.size ?? null,telemetry},{headers:{'Cache-Control':'no-store'}});
    }
    let body: Buffer | undefined;
    const localBenchmark=query.get('benchmark')==='androgoat';
    if (req.method==='POST' && localBenchmark) {
      const file=path.join(process.cwd(),'.vulnscope/benchmarks/androgoat.apk');
      const stat=await fs.stat(file).catch(()=>null);
      if(!stat) return NextResponse.json({error:'AndroGoat is unavailable in the local benchmark library.'},{status:404});
      if(stat.size>64*1024*1024) return NextResponse.json({error:'Benchmark exceeds the bridge upload limit.'},{status:413});
      body=await fs.readFile(file);
    }
    if(req.method === 'POST' && !req.nextUrl.searchParams.has('benchmark')) {
      if(!req.body) return NextResponse.json({error:'APK required'},{status:400});
      const chunks: Uint8Array[] = [];
      let size = 0;
      const reader = req.body.getReader();
      while(true) {
        const chunk = await reader.read();
        if(chunk.done) break;
        size += chunk.value.byteLength;
        if(size > 64*1024*1024) { await reader.cancel(); return NextResponse.json({error:'64 MB upload limit'},{status:413}); }
        chunks.push(chunk.value);
      }
      body = Buffer.concat(chunks);
    }
    const endpoint = query.has('health') ? '/health' : query.has('benchmarks') ? '/benchmarks' :
      '/jobs' + (req.method==='GET' ? '/' + id + (query.has('schema') ? '/schema' : '') :
      query.has('benchmark') && !localBenchmark ? '?benchmark='+encodeURIComponent(query.get('benchmark') || '') : '');
    const response = await fetch('http://127.0.0.1:8765'+endpoint,{
      method:req.method,headers:{...(req.method === 'POST' && { 'X-Apk-Name': localBenchmark ? 'androgoat.apk' : (req.headers.get('X-Apk-Name') || '').slice(0, 2048) }),Authorization:'Bearer '+token,...(body ? {'Content-Length':String(body.length)} : {})},
      body:body ? new Uint8Array(body).buffer : undefined,cache:'no-store',signal:AbortSignal.timeout(45000)});
    if (req.method==='GET' && query.has('benchmarks') && response.ok) {
      const benchmarks=await response.json();
      const stat=await fs.stat(path.join(process.cwd(),'.vulnscope/benchmarks/androgoat.apk')).catch(()=>null);
      if(stat && stat.size<=64*1024*1024) benchmarks.push({id:'androgoat',name:'AndroGoat'});
      return NextResponse.json(benchmarks,{headers:{'Cache-Control':'no-store'}});
    }
    return new Response(response.body,{status:response.status,headers:{
      'Content-Type':'application/json','Cache-Control':'no-store',
      ...(query.has('download') ? {'Content-Disposition':'attachment; filename="app_schema.json"'} : {})
    }});
  } catch { return NextResponse.json({error:'Local AST service unavailable. Start python -m backend.static_engine.api.'},{status:503}); }
}
export const GET=bridge;
export const POST=bridge;
