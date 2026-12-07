import assert from 'node:assert/strict';
import { modelConfig, validateReview } from '../src/lib/security/copilotModel';

const candidates = [
  { id: 'first', type: 'manifest_configuration', confidence: 'high', category: 'suspicious_configuration' },
  { id: 'second', type: 'storage_reference', confidence: 'medium', category: 'api_reference' },
];
assert.deepEqual(validateReview({ ids: ['second', 'first'] }, candidates), ['second', 'first']);
assert.throws(() => validateReview({ ids: ['invented'] }, candidates));
assert.throws(() => validateReview({ ids: ['first', 'first'] }, candidates));
assert.throws(() => validateReview({ ids: [] }, candidates));
assert.throws(() => validateReview({ ids: 'first' }, candidates));
process.env.OLLAMA_HOST = 'https://outside.example';
assert.throws(() => modelConfig());
process.env.OLLAMA_HOST = 'http://127.0.0.1:11434';
assert.equal(modelConfig().endpoint, 'http://127.0.0.1:11434');
console.log('7 Copilot review checks passed');
