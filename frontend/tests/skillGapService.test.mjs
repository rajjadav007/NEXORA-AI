import { describe, it } from 'node:test';
import assert from 'node:assert';
import {
  analyzeSkillGaps,
  listSkillGapAnalyses,
  getSkillGapById,
  getSkillGapByJob,
  regenerateSkillGap,
} from '../src/services/skillGapService.js';

describe('skillGapService - Feature 40 Detailed Skill Gap Identification', () => {
  it('validates required IDs before calling fetch', async () => {
    await assert.rejects(() => analyzeSkillGaps({ resumeId: '', jobDescriptionId: 'j1' }), /required/i);
    await assert.rejects(() => getSkillGapById(''), /required/i);
    await assert.rejects(() => getSkillGapByJob(''), /required/i);
    await assert.rejects(() => regenerateSkillGap(''), /required/i);
  });

  it('analyzeSkillGaps posts payload with X-User-Id header', async () => {
    const originalFetch = global.fetch;
    let capturedUrl = '';
    let capturedInit = null;
    global.fetch = async (url, init) => {
      capturedUrl = url;
      capturedInit = init;
      return {
        ok: true,
        json: async () => ({ success: true, data: { id: 'gap-1' } }),
      };
    };

    try {
      const res = await analyzeSkillGaps(
        { resumeId: 'r1', jobDescriptionId: 'j1', matchResultId: 'm1', regenerate: true, useAi: false },
        'user-123'
      );
      assert.strictEqual(res.data.id, 'gap-1');
      assert.ok(capturedUrl.endsWith('/skill-gaps/analyze'));
      assert.strictEqual(capturedInit.method, 'POST');
      assert.strictEqual(capturedInit.headers['X-User-Id'], 'user-123');
      const parsedBody = JSON.parse(capturedInit.body);
      assert.strictEqual(parsedBody.resume_id, 'r1');
      assert.strictEqual(parsedBody.job_description_id, 'j1');
      assert.strictEqual(parsedBody.match_result_id, 'm1');
      assert.strictEqual(parsedBody.regenerate, true);
      assert.strictEqual(parsedBody.use_ai, false);
    } finally {
      global.fetch = originalFetch;
    }
  });

  it('getSkillGapByJob and regenerateSkillGap construct expected endpoints', async () => {
    const originalFetch = global.fetch;
    const calls = [];
    global.fetch = async (url, init) => {
      calls.push({ url, method: init.method });
      return { ok: true, json: async () => ({ success: true, data: {} }) };
    };

    try {
      await listSkillGapAnalyses({ jobDescriptionId: 'j1' }, 'u1');
      await getSkillGapById('a1', 'u1');
      await getSkillGapByJob('j1', 'r1', 'u1');
      await regenerateSkillGap('a1', false, 'u1');

      assert.ok(calls[0].url.includes('/skill-gaps?job_description_id=j1'));
      assert.ok(calls[1].url.endsWith('/skill-gaps/a1'));
      assert.ok(calls[2].url.includes('/skill-gaps/job/j1?resume_id=r1'));
      assert.ok(calls[3].url.includes('/skill-gaps/a1/regenerate?use_ai=false'));
      assert.strictEqual(calls[3].method, 'POST');
    } finally {
      global.fetch = originalFetch;
    }
  });
});
