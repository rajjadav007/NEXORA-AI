import { describe, it } from 'node:test';
import assert from 'node:assert';
import {
  getLearningDashboard,
  listTrackedTasks,
  updateTaskProgress,
  logStudySession,
  getLearningAnalytics,
  getLearningCalendar,
  getLearningInsights,
  getLearningGoals,
  upsertLearningGoals,
} from '../src/services/learningProgressService.js';

describe('learningProgressService - Feature 42 Learning Progress & Analytics', () => {
  it('validates task progress, study session, and goal inputs before calling fetch', async () => {
    await assert.rejects(() => updateTaskProgress('', { status: 'completed' }), /required/i);
    await assert.rejects(() => updateTaskProgress('t1', {}), /at least one/i);
    await assert.rejects(() => updateTaskProgress('t1', { status: 'invalid' }), /invalid/i);
    await assert.rejects(() => updateTaskProgress('t1', { progressPercentage: 120 }), /between 0 and 100/i);
    await assert.rejects(() => updateTaskProgress('t1', { actualHours: -1 }), /negative/i);
    await assert.rejects(() => logStudySession({ roadmapItemId: '', studyHours: 1 }), /required/i);
    await assert.rejects(() => logStudySession({ roadmapItemId: 't1', studyHours: 0 }), /between 0\.1 and 24/i);
    await assert.rejects(
      () =>
        upsertLearningGoals({
          dailyStudyTargetHours: 0.1,
          weeklyStudyTargetHours: 10,
          weeklyTasksTarget: 5,
        }),
      /daily study target/i
    );
  });

  it('constructs expected endpoints, methods, headers, and payloads', async () => {
    const originalFetch = global.fetch;
    const calls = [];
    global.fetch = async (url, init) => {
      calls.push({ url, method: init.method, headers: init.headers, body: init.body });
      return { ok: true, json: async () => ({ success: true, data: {} }) };
    };

    try {
      await getLearningDashboard({ roadmapId: 'rm1', year: 2026, month: 12, useAi: false }, 'u1');
      await listTrackedTasks({ roadmapId: 'rm1', status: 'in_progress', weekNumber: 2 }, 'u1');
      await updateTaskProgress(
        'it1',
        { status: 'completed', actualHours: 3.5, notes: 'Done!', progressPercentage: 100 },
        'u1'
      );
      await logStudySession({ roadmapItemId: 'it1', studyDate: '2026-12-01', studyHours: 1.5 }, 'u1');
      await getLearningAnalytics('rm1', 'u1');
      await getLearningCalendar({ roadmapId: 'rm1', year: 2026, month: 12 }, 'u1');
      await getLearningInsights({ roadmapId: 'rm1', useAi: true }, 'u1');
      await getLearningGoals('rm1', 'u1');
      await upsertLearningGoals(
        {
          roadmapId: 'rm1',
          dailyStudyTargetHours: 2.5,
          weeklyStudyTargetHours: 12,
          weeklyTasksTarget: 6,
          activeDaysPerWeekTarget: 5,
        },
        'u1'
      );

      assert.ok(calls[0].url.includes('/learning-progress/dashboard?roadmap_id=rm1&year=2026&month=12&use_ai=false'));
      assert.strictEqual(calls[0].headers['X-User-Id'], 'u1');

      assert.ok(calls[1].url.includes('/learning-progress/tasks?roadmap_id=rm1&status=in_progress&week_number=2'));

      assert.ok(calls[2].url.endsWith('/learning-progress/tasks/it1'));
      assert.strictEqual(calls[2].method, 'PATCH');
      const patchBody = JSON.parse(calls[2].body);
      assert.strictEqual(patchBody.actual_hours, 3.5);
      assert.strictEqual(patchBody.progress_percentage, 100);
      assert.strictEqual(patchBody.notes, 'Done!');

      assert.ok(calls[3].url.endsWith('/learning-progress/study-logs'));
      assert.strictEqual(calls[3].method, 'POST');
      assert.strictEqual(JSON.parse(calls[3].body).study_hours, 1.5);

      assert.ok(calls[4].url.includes('/learning-progress/analytics?roadmap_id=rm1'));
      assert.ok(calls[5].url.includes('/learning-progress/calendar?roadmap_id=rm1&year=2026&month=12'));
      assert.ok(calls[6].url.includes('/learning-progress/insights?roadmap_id=rm1&use_ai=true'));
      assert.ok(calls[7].url.includes('/learning-progress/goals?roadmap_id=rm1'));

      assert.ok(calls[8].url.endsWith('/learning-progress/goals'));
      assert.strictEqual(calls[8].method, 'PUT');
      assert.strictEqual(JSON.parse(calls[8].body).weekly_tasks_target, 6);
    } finally {
      global.fetch = originalFetch;
    }
  });
});
