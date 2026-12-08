import './test_report_guidance';
import { mkdtemp, mkdir, writeFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import assert from 'node:assert/strict';
import { NextRequest } from 'next/server';
import { POST } from '../src/app/api/copilot/route';
import { GET } from '../src/app/api/copilot/health/route';
import { generateCopilotResponse } from '../src/lib/aiCopilotEngine';

async function check() {
  const original = fetch;
  const query = 'How do I fix an empty checkServerTrusted that accepts all certificates?';
  const findings = Array.from({length:15}, (_,i)=>({ title:i===14?'checkServerTrusted':'Unrelated '+i, severity:'Low',remediation:'Prior answer repeated '.repeat(100) }));
  const request = () => new NextRequest('http://localhost/api/copilot', { method:'POST', body:JSON.stringify({query,findings}) });
  try {
    const jobs = await mkdtemp(path.join(tmpdir(), 'copilot-identity-'));
    const savedJobs = process.env.VULNSCOPE_JOBS;
    const reportId = 'b'.repeat(32);
    try {
      process.env.VULNSCOPE_JOBS = jobs;
      const dir = path.join(jobs, reportId);
      await mkdir(dir);
      await writeFile(path.join(dir,'app_schema.json'), JSON.stringify({application:{package_name:'test.identity'},artifact_hashes:{apk_sha256:'a'.repeat(64)}}));
      const identity = () => POST(new NextRequest('http://localhost/api/copilot',{method:'POST',body:JSON.stringify({query:'Which APK did I upload?',reportId,findings:[]})})).then(r=>r.json());
      assert.match((await identity()).message,/filename was not recorded/);
      await writeFile(path.join(dir,'input-label.json'),JSON.stringify({filename:'my file.apk'}));
      const answer = await identity();
      assert.equal(answer.source,'metadata');
      assert.match(answer.message,/my file.apk/);
      assert.match(answer.message,/test.identity/);
    } finally {
      if (savedJobs === undefined) delete process.env.VULNSCOPE_JOBS; else process.env.VULNSCOPE_JOBS=savedJobs;
      await rm(jobs,{recursive:true,force:true});
    }
    process.env.OLLAMA_MODEL='pentest-qwen';
    process.env.OLLAMA_HOST='http://127.0.0.1:11434';
    global.fetch = async (_, init) => {
      const body = JSON.parse(String(init?.body));
      assert.equal(body.model,'pentest-qwen');
      assert.equal(body.options.temperature,0.2);
      assert.equal(body.stream,false);
      const evidence = JSON.parse(body.messages[1].content).evidence;
      assert.equal(evidence.length,12);
      assert.ok(!body.messages[1].content.includes('Prior answer repeated'));
      assert.equal(body.options.num_predict,128);
      assert.equal(evidence[0].title,'checkServerTrusted');
      return Response.json({done:true,message:{content:JSON.stringify({order:[0]})}});
    };
    const ranked = await (await POST(request())).json();
    assert.equal(ranked.source,'model');
    assert.equal(ranked.provider,'Fine-tuned model (pentest-qwen)');
    assert.match(ranked.message,/checkServerTrusted/);
    const paths = ['AppLaunchChecker.java','MultiDexExtractor.java','zzbfw.java','AndroidManifest.xml','FtsOptions.java'];
    const records = paths.map((name,i) => ({title:'API reference. Data sensitivity and protection are unresolved.',
      severity:'Info', technicalEvidence:name + ':' + (i+1), applicationName:'example.fixture',
      cwe:i===4?'CWE-798':'', owaspCategory:i===3?'MASVS-PLATFORM-1':'MASVS-STORAGE-1'}));
    const reportRequest = () => new NextRequest('http://localhost/api/copilot',{method:'POST',body:JSON.stringify({query:'Summarize',findings:records})});
    global.fetch=async()=>Response.json({message:{content:JSON.stringify({order:[1],comment:'Confirmed sensitive data at rest. CWE-252.'})}});
    const reportAnswer = await (await POST(reportRequest())).json();
    assert.equal(reportAnswer.source,'model');
    for (const f of records) assert.ok(reportAnswer.message.includes(f.technicalEvidence));
    assert.match(reportAnswer.message,/CWE-798/);
    assert.match(reportAnswer.message,/MASVS-PLATFORM-1/);
    assert.match(reportAnswer.message,/Data sensitivity and protection are unresolved/);
    assert.doesNotMatch(reportAnswer.message,/CWE-252|confirmed sensitive/i);
    global.fetch=async()=>Response.json({message:{content:'Confirmed sensitive data at rest. CWE-252.'}});
    assert.equal((await (await POST(reportRequest())).json()).source,'unavailable');
    assert.match(generateCopilotResponse('summarize',records).message,/FtsOptions.java:5/);
    for (const simulate of [
      async()=>new Response(null,{status:404}), async()=>Response.json({message:{content:' '}}),
      async()=>{throw new TypeError('Network failure')}, async()=>{throw new DOMException('Timeout','TimeoutError')}
    ]) {
      global.fetch=simulate;
      const res=await POST(request()); assert.equal(res.status,200); assert.equal((await res.json()).source,'unavailable');
    }
    for (const online of [false,true]) {
      global.fetch=async()=>Response.json({models:online?[{name:'pentest-qwen:latest'}]:[]});
      assert.deepEqual(await (await GET()).json(),{online,model:'pentest-qwen'});
    }
    assert.match(generateCopilotResponse(query,[]).message,/platform certificate/);
    console.log('Chat route, evidence ranking, fallback and health checks passed (mock Ollama).');
  } finally { global.fetch=original; }
}
check().catch(e=>{console.error(e);process.exitCode=1;});
