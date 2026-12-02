import { describe, it } from 'node:test';
import assert from 'node:assert';
import {
  getAssessmentContext,
  generateAssessment,
  listAssessments,
  getAssessment,
  startAssessmentAttempt,
  getAssessmentAttempt,
  saveAttemptProgress,
  submitAssessmentAttempt,
  getAssessmentHistory,
} from '../src/services/assessmentService.js';

describe('assessmentService - Feature 44 Skill Assessment', () => {
  it('validates inputs and required identifiers before calling fetch', async () => {
    await assert.rejects(() => generateAssessment({ skillName: '  ' }), /required/i);
    await assert.rejects(() => generateAssessment({ skillName: 'Python', difficulty: 'godmode' }), /difficulty/i);
    await assert.rejects(() => generateAssessment({ skillName: 'Python', questionCount: 1 }), /between 2 and 20/i);
    await assert.rejects(() => generateAssessment({ skillName: 'Python', durationMinutes: 1 }), /between 3 and 120/i);
    await assert.rejects(() => generateAssessment({ skillName: 'Python', questionTypes: [] }), /at least one/i);
    await assert.rejects(() => getAssessment(''), /required/i);
    await assert.rejects(() => startAssessmentAttempt(''), /required/i);
    await assert.rejects(() => getAssessmentAttempt(''), /required/i);
    await assert.rejects(() => saveAttemptProgress('', {}), /required/i);
    await assert.rejects(() => submitAssessmentAttempt('', {}), /required/i);
  });

  it('constructs expected endpoints, methods, X-User-Id headers, and payloads', async () => {
    const originalFetch = global.fetch;
    const calls = [];
    global.fetch = async (url, init) => {
      calls.push({ url, method: init.method, headers: init.headers, body: init.body });
      return { ok: true, json: async () => ({ success: true, data: {} }) };
    };

    try {
      await getAssessmentContext('rm1', 'u1');
      await generateAssessment(
        {
          skillName: 'Kubernetes',
          topic: 'Pods',
          difficulty: 'advanced',
          questionCount: 6,
          durationMinutes: 20,
          careerRole: 'Platform Engineer',
          roadmapId: 'rm1',
          questionTypes: ['mcq', 'coding'],
        },
        'u1'
      );
      await listAssessments('u1');
      await getAssessment('a1', 'u1');
      await startAssessmentAttempt('a1', false, 'u1');
      await getAssessmentAttempt('att1', 'u1');
      await saveAttemptProgress('att1', { answers: { q1: 'A' }, timeTakenSeconds: 30 }, 'u1');
      await submitAssessmentAttempt('att1', { answers: { q1: 'A' }, timeTakenSeconds: 95 }, 'u1');
      await getAssessmentHistory('a1', 'u1');

      assert.ok(calls[0].url.includes('/assessments/context?roadmap_id=rm1'));
      assert.strictEqual(calls[0].headers['X-User-Id'], 'u1');

      assert.ok(calls[1].url.endsWith('/assessments/generate'));
      assert.strictEqual(calls[1].method, 'POST');
      assert.strictEqual(JSON.parse(calls[1].body).question_count, 6);

      assert.ok(calls[2].url.endsWith('/assessments'));
      assert.ok(calls[3].url.endsWith('/assessments/a1'));
      assert.ok(calls[4].url.includes('/assessments/a1/start?resume=false'));
      assert.ok(calls[5].url.endsWith('/assessments/attempts/att1'));

      assert.ok(calls[6].url.endsWith('/assessments/attempts/att1/progress'));
      assert.strictEqual(calls[6].method, 'PATCH');

      assert.ok(calls[7].url.endsWith('/assessments/attempts/att1/submit'));
      assert.strictEqual(calls[7].method, 'POST');
      assert.strictEqual(JSON.parse(calls[7].body).time_taken_seconds, 95);

      assert.ok(calls[8].url.includes('/assessments/history?assessment_id=a1'));
    } finally {
      global.fetch = originalFetch;
    }
  });
});
