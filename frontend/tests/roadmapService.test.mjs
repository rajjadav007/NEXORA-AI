import { describe, it } from 'node:test';
import assert from 'node:assert';
import {
  generateRoadmap,
  listRoadmaps,
  getRoadmapById,
  getRoadmapProgress,
  updateRoadmapItemStatus,
  updateRoadmapPreferences,
  regenerateRoadmap,
  deleteRoadmap,
} from '../src/services/roadmapService.js';

describe('roadmapService - Feature 41 Personalized Skill Development Roadmap', () => {
  it('validates required IDs and status before calling fetch', async () => {
    await assert.rejects(() => generateRoadmap({ resumeId: '', jobDescriptionId: 'j1' }), /required/i);
    await assert.rejects(() => getRoadmapById(''), /required/i);
    await assert.rejects(() => getRoadmapProgress(''), /required/i);
    await assert.rejects(() => updateRoadmapItemStatus('rm1', '', 'completed'), /required/i);
    await assert.rejects(() => updateRoadmapItemStatus('rm1', 'it1', 'bad_status'), /invalid/i);
    await assert.rejects(() => updateRoadmapPreferences(''), /required/i);
    await assert.rejects(() => regenerateRoadmap(''), /required/i);
    await assert.rejects(() => deleteRoadmap(''), /required/i);
  });

  it('generateRoadmap sends customization payload with X-User-Id header', async () => {
    const originalFetch = global.fetch;
    let capturedUrl = '';
    let capturedInit = null;
    global.fetch = async (url, init) => {
      capturedUrl = url;
      capturedInit = init;
      return {
        ok: true,
        json: async () => ({ success: true, data: { id: 'rm-1' } }),
      };
    };

    try {
      const res = await generateRoadmap(
        {
          resumeId: 'r1',
          jobDescriptionId: 'j1',
          skillGapAnalysisId: 'g1',
          dailyHours: 2.5,
          totalDurationWeeks: 6,
          currentSkillLevel: 'beginner',
          preferredLearningMethod: 'project_based',
          careerGoal: 'ML Platform Engineer',
          regenerate: true,
          useAi: false,
        },
        'user-123'
      );
      assert.strictEqual(res.data.id, 'rm-1');
      assert.ok(capturedUrl.endsWith('/roadmaps/generate'));
      assert.strictEqual(capturedInit.method, 'POST');
      assert.strictEqual(capturedInit.headers['X-User-Id'], 'user-123');
      const body = JSON.parse(capturedInit.body);
      assert.strictEqual(body.daily_hours, 2.5);
      assert.strictEqual(body.total_duration_weeks, 6);
      assert.strictEqual(body.current_skill_level, 'beginner');
      assert.strictEqual(body.preferred_learning_method, 'project_based');
      assert.strictEqual(body.career_goal, 'ML Platform Engineer');
      assert.strictEqual(body.use_ai, false);
    } finally {
      global.fetch = originalFetch;
    }
  });

  it('constructs list, progress, item PATCH, preferences PATCH, regenerate, and delete URLs', async () => {
    const originalFetch = global.fetch;
    const calls = [];
    global.fetch = async (url, init) => {
      calls.push({ url, method: init.method, body: init.body });
      return { ok: true, json: async () => ({ success: true, data: {} }) };
    };

    try {
      await listRoadmaps({ resumeId: 'r1' }, 'u1');
      await getRoadmapById('rm1', 'u1');
      await getRoadmapProgress('rm1', 'u1');
      await updateRoadmapItemStatus('rm1', 'it1', 'completed', 'u1');
      await updateRoadmapPreferences('rm1', { dailyHours: 3, totalDurationWeeks: 8 }, 'u1');
      await regenerateRoadmap('rm1', false, 'u1');
      await deleteRoadmap('rm1', 'u1');

      assert.ok(calls[0].url.includes('/roadmaps?resume_id=r1'));
      assert.ok(calls[1].url.endsWith('/roadmaps/rm1'));
      assert.ok(calls[2].url.endsWith('/roadmaps/rm1/progress'));
      assert.ok(calls[3].url.endsWith('/roadmaps/rm1/items/it1'));
      assert.strictEqual(calls[3].method, 'PATCH');
      assert.ok(calls[4].url.endsWith('/roadmaps/rm1/preferences'));
      assert.strictEqual(calls[4].method, 'PATCH');
      assert.ok(calls[5].url.includes('/roadmaps/rm1/regenerate?use_ai=false'));
      assert.strictEqual(calls[5].method, 'POST');
      assert.ok(calls[6].url.endsWith('/roadmaps/rm1'));
      assert.strictEqual(calls[6].method, 'DELETE');
    } finally {
      global.fetch = originalFetch;
    }
  });
});
