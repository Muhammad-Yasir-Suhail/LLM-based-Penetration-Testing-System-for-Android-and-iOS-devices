import type { ChatFinding } from './aiCopilotEngine';

function storageMethod(finding: ChatFinding) {
  return /\b(getSharedPreferences|getWritableDatabase|getReadableDatabase)\b/.exec(finding.title)?.[1];
}

export function patchAdvice(f: ChatFinding) {
  if (/\ballowBackup\b/i.test(f.title)) {
    return 'If product policy excludes app data from backup, set this attribute on the existing application element in the source manifest:\n\n```xml\nandroid:allowBackup="false"\n```\nInspect the merged release manifest. Test cloud restore and device-to-device transfer separately on supported Android versions.';
  }
  if (/\bCWE-798\b/.test(f.cwe || '')) {
    const library = /(?:^|[\\/])(?:androidx[\\/]room|com[\\/]google[\\/]android[\\/]gms)[\\/]/i.test(f.technicalEvidence || '');
    return (library ? 'The recorded path suggests a dependency. Check the field declaration and its callers in the corresponding dependency version. A tokenizer label, Bundle key or window-token field can be a library constant; its name alone does not establish a credential. ' : 'Check how the recorded field is used before classifying it as a credential. ') +
      'If it is a label, document the reviewed false positive. If it authenticates a request, revoke it, remove it from the APK and move the privileged operation to a server that issues short-lived credentials.';
  }
  const method = storageMethod(f);
  if (method === 'getSharedPreferences') return 'Inspect the writes and classify the values. For ordinary settings, use private preferences; private mode restricts access but does not encrypt values. Generic Kotlin example (placeholder name):\n\n```kotlin\nval prefs = context.getSharedPreferences("settings", Context.MODE_PRIVATE)\n```\nIf confidential values must persist, encrypt them with an Android Keystore-backed key. Migrate existing plaintext entries and remove them after verifying migration.';
  if (method) return 'Inspect the columns written by callers. If confidential data must persist, use a maintained SQLCipher integration, protect the database key with Android Keystore, and migrate the existing database before opening it with the encrypted driver. Test upgrade and restore using synthetic records; an open call alone does not establish plaintext storage.';
  return '';
}

// Only observe invocation of fixed platform APIs. Never interpolate report strings into executable JS.
const probes: Record<string, { owner: string; signature: string }> = {
  getPreferences: { owner: 'android.app.Activity', signature: "'int'" },
  openFileOutput: { owner: 'android.content.ContextWrapper', signature: "'java.lang.String', 'int'" },
  openOrCreateDatabase: { owner: 'android.content.ContextWrapper', signature: "'java.lang.String', 'int', 'android.database.sqlite.SQLiteDatabase$CursorFactory'" },
  addJavascriptInterface: { owner: 'android.webkit.WebView', signature: "'java.lang.Object', 'java.lang.String'" },
  getSharedPreferences: { owner: 'android.content.ContextWrapper', signature: "'java.lang.String', 'int'" },
  getWritableDatabase: { owner: 'android.database.sqlite.SQLiteOpenHelper', signature: '' },
  getReadableDatabase: { owner: 'android.database.sqlite.SQLiteOpenHelper', signature: '' }
};

/** Observation-only Frida templates for recorded API calls that have a fixed framework probe. */
export function verificationTemplates(findings: ChatFinding[]) {
  return Object.keys(probes).map(method => ({
    method, findings: findings.filter(f => f.title.startsWith(method + ' storage API reference.') ||
      (method === 'addJavascriptInterface' && f.title.startsWith(method + ' reference with ')))
  })).filter(match => match.findings.length).map(({ method, findings: matched }) => {
    const { owner, signature } = probes[method];
    return { method, findings: matched, code: 'Java.perform(function () {\n  const api = Java.use("' + owner + '");\n  const original = api.' + method + '.overload(' + signature + ');\n' +
      '  original.implementation = function (...args) {\n    console.log("' + method + ' called");\n    return original.call(this, ...args);\n  };\n});' };
  });
}

export function reportGuidance(query: string, findings: ChatFinding[]) {
  const question = query.split('\nCurrent question:\n').pop() || '';
  const sections: string[] = [];
  if (/\b(fix(?:es)?|remediat\w*|patch(?:es)?|harden\w*)\b/i.test(question)) {
    const groups = new Map<string, string[]>();
    for (const f of findings) {
      const advice = patchAdvice(f);
      if (!advice) continue;
      const refs = groups.get(advice) || [];
      refs.push(f.technicalEvidence || f.title);
      groups.set(advice, refs);
    }
    groups.forEach((refs, advice) => sections.push('### Developer fix\n' + Array.from(new Set(refs)).join(', ') + '\n\n' + advice));
  }
  if (/\bfrida\b|\bdynamic verification\b|\bverification hook\b/i.test(question)) {
    const matches = Object.keys(probes).map(method => ({
      method, refs: findings.filter(f => f.title.startsWith(method + ' storage API reference.') ||
        (method === 'addJavascriptInterface' && f.title.startsWith(method + ' reference with ')))
        .map(f => f.technicalEvidence || f.title)
    })).filter(match => match.refs.length);
    if (!matches.length) sections.push('No observed API in the supplied findings matches a supported invocation probe.');
    for (const { method, refs } of matches) {
      const { owner, signature } = probes[method];
      sections.push('### Frida verification template\n' + refs.join(', ') +
        '\n\nGeneric Android framework observation point for an owned debug build. A hit records only that this API ran somewhere in the process. A missed hit is inconclusive.\n\n```javascript\n' +
        'Java.perform(function () {\n  const api = Java.use("' + owner + '");\n  const original = api.' + method + '.overload(' + signature + ');\n' +
        '  original.implementation = function (...args) {\n    console.log("' + method + ' called");\n    return original.call(this, ...args);\n  };\n});\n```');
    }
  }
  return sections.join('\n\n');
}
