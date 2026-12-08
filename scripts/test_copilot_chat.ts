import assert from 'node:assert/strict';
import { NextRequest } from 'next/server';
import { POST } from '../src/app/api/copilot/route';
import { GET } from '../src/app/api/copilot/health/route';
import { generateCopilotResponse } from '../src/lib/aiCopilotEngine';

async function check() {
  const original = fetch;
  const query = 'How do I fix an empty checkServerTrusted that accepts all certificates?';
  const findings = Array.from({length:15}, (_,i)=>({ title:i===14?'checkServerTrusted':'Unrelated '+i, severity:'Low' }));
  const request = () => new NextRequest('http://localhost/api/copilot', { method:'POST', body:JSON.stringify({query,findings}) });
  try {
    process.env.OLLAMA_MODEL='pentest-qwen';
    process.env.OLLAMA_HOST='http://127.0.0.1:11434';
    global.fetch = async (_, init) => {
      const body = JSON.parse(String(init?.body));
      assert.equal(body.model,'pentest-qwen');
      assert.equal(body.options.temperature,0.2);
      assert.equal(body.stream,false);
      const evidence = JSON.parse(body.messages[1].content).evidence;
      assert.equal(evidence.length,12);
      assert.equal(evidence[0].title,'checkServerTrusted');
      return Response.json({done:true,message:{content:'Fixture answer'}});
    };
    assert.deepEqual(await (await POST(request())).json(), {source:'model',provider:'Fine-tuned model (pentest-qwen)',message:'Fixture answer'});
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
