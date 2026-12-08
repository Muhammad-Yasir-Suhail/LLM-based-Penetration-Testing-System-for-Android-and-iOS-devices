import assert from 'node:assert/strict';
import { runInNewContext } from 'node:vm';
import { renderEvidence, generateCopilotResponse } from '../src/lib/aiCopilotEngine';

const findings = [
  {title:'allowBackup enabled.',technicalEvidence:'apktool/AndroidManifest.xml',owaspCategory:'MASVS-PLATFORM-1'},
  {title:'getSharedPreferences storage API reference. Data sensitivity and protection are unresolved.',technicalEvidence:'AppLaunchChecker.java:20'},
  {title:'Credential-like string initializer in TOKENIZER_SIMPLE [REDACTED].',technicalEvidence:'jadx/sources/androidx/room/FtsOptions.java:7',cwe:'CWE-798'},
  {title:'getWritableDatabase storage API reference.',technicalEvidence:'RoomDatabase.java:154'}
].map(f=>({...f,severity:'Info'}));
const reporting = renderEvidence(findings,'What did the system report?');
const fixes = renderEvidence(findings,'Give the remediation patch');
assert.ok(fixes.startsWith(reporting));
for (const term of ['android:allowBackup="false"','Context.MODE_PRIVATE','SQLCipher','library constant','unresolved']) assert.ok(fixes.includes(term));
assert.doesNotMatch(reporting,/Developer fix|Java.perform|SQLCipher/);
assert.doesNotMatch(fixes,/CWE-252|confirmed sensitive/i);
const hooks = renderEvidence(findings,'fix this\nCurrent question:\nGenerate a Frida verification hook');
assert.ok(hooks.startsWith(reporting));
assert.doesNotMatch(hooks,/Developer fix|execSQL|rawQuery/);
const snippets = Array.from(hooks.matchAll(/```javascript\n([\s\S]*?)\n```/g), m=>m[1]);
assert.equal(snippets.length,2);
for (const code of snippets) {
  const calls:string[] = [];
  const original = { implementation: undefined as undefined | ((...args:unknown[])=>unknown),
    call(receiver:unknown,...args:unknown[]) { assert.equal(receiver,original); assert.deepEqual(args,['private-value',0]); return 42; } };
  const method = {overload:()=>original};
  runInNewContext(code,{Java:{perform:(cb:()=>void)=>cb(),use:()=>({getSharedPreferences:method,getWritableDatabase:method})},console:{log:(s:string)=>calls.push(s)}});
  assert.equal(original.implementation?.('private-value',0),42);
  assert.equal(calls.length,1);
  assert.doesNotMatch(calls[0],/private-value/);
}
assert.match(generateCopilotResponse('How do I fix these findings?',findings).message,/SQLCipher/);
assert.doesNotMatch(renderEvidence([findings[0]],'Frida hook'),/Java.perform/);

for (const method of ['getPreferences','openFileOutput','openOrCreateDatabase','addJavascriptInterface']) {
  const title = method + (method === 'addJavascriptInterface' ? ' reference with resolved WebView receiver.' : ' storage API reference.');
  const result = renderEvidence([{title, technicalEvidence:'example.java:7'}], 'Frida hook');
  assert.ok(result.includes('api.' + method + '.overload('));
  assert.ok(result.includes('return original.call(this, ...args)'));
  assert.doesNotMatch(result,/console\.log\(args/);
}
assert.doesNotMatch(renderEvidence([{title:'Method is exposed through a JavascriptInterface annotation.'}], 'Frida hook'), /Java.perform/);
