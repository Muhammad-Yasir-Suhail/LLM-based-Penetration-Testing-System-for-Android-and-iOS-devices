import { execFile } from 'node:child_process';
import path from 'node:path';
import { promisify } from 'node:util';

export interface Knowledge {
  control: string;
  title: string;
  summary: string;
  remediation: string;
}

const indicatorTypes = new Set(['tls_validation', 'secret_literal', 'storage_reference', 'webview_interface', 'webview_configuration']);
const controls = new Set(['MASVS-NETWORK-1', 'MASVS-STORAGE-1', 'MASVS-PLATFORM-2']);

export function knowledgeKey(type: string, description: string) {
  if (indicatorTypes.has(type)) return type;
  if (type === 'manifest_configuration' && description.startsWith('usesCleartextTraffic enabled.')) return 'usesCleartextTraffic';
  return undefined;
}

export async function retrieveKnowledge(keys: string[]): Promise<Record<string, Knowledge>> {
  const allowed = Array.from(new Set(keys)).filter(key => indicatorTypes.has(key) || key === 'usesCleartextTraffic');
  if (!allowed.length) return {};
  const python = process.env.VULNSCOPE_PYTHON || path.join(process.cwd(), '.venv',
    ...(process.platform === 'win32' ? ['Scripts', 'python.exe'] : ['bin', 'python']));
  const { stdout } = await promisify(execFile)(python, [
    '-I', path.join(process.cwd(), 'scripts/retrieve_copilot_knowledge.py'), ...allowed,
  ], { timeout: 5000, maxBuffer: 16384, windowsHide: true });
  const response = JSON.parse(stdout);
  return Object.fromEntries(allowed.flatMap(key => {
    const item = response[key];
    if (!controls.has(item?.control) || ![item.title, item.summary, item.remediation].every(field => typeof field === 'string' && field.length <= 400)) return [];
    return [[key, { control: item.control, title: item.title, summary: item.summary, remediation: item.remediation }]];
  }));
}
