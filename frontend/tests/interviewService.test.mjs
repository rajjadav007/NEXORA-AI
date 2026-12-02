import test from 'node:test';
import assert from 'node:assert/strict';
import {
  completeInterview,
  deleteInterview,
  getInterviewContext,
  getInterviewHistory,
  startInterview,
  submitInterviewAnswer,
} from '../src/services/interviewService.js';

test('startInterview validates inputs before network call', async () => {
  await assert.rejects(
    () => startInterview({ interviewType: 'invalid_type' }),
    /Invalid interview type/
  );
  await assert.rejects(
    () => startInterview({ interviewType: 'technical', difficulty: 'expert' }),
    /Invalid difficulty level/
  );
  await assert.rejects(
    () => startInterview({ interviewType: 'technical', durationMinutes: 2 }),
    /durationMinutes must be between 5 and 90/
  );
});

test('submitInterviewAnswer requires non-empty answer unless skipped', async () => {
  await assert.rejects(
    () => submitInterviewAnswer('sess-1', { turnId: 'turn-1', answerText: '   ', skipped: false }),
    /Please enter an answer or click Skip Question/
  );
});

test('interviewService sends expected endpoints and X-User-Id headers', async () => {
  const calls = [];
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return new Response(JSON.stringify({ success: true, data: { id: 'sess-1' } }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    });
  };

  try {
    await getInterviewContext({ roadmapId: 'rm-1' }, 'user-123');
    await startInterview({ interviewType: 'job_specific', difficulty: 'advanced', durationMinutes: 20 }, 'user-123');
    await submitInterviewAnswer(
      'sess-1',
      { turnId: 'turn-1', answerText: 'My answer', answerMode: 'voice', transcriptionEdited: true },
      'user-123'
    );
    await completeInterview('sess-1', 180, 'user-123');
    await getInterviewHistory('user-123');
    await deleteInterview('sess-1', 'user-123');

    assert.equal(calls.length, 6);
    assert.ok(calls[0].url.includes('/interviews/context?roadmap_id=rm-1'));
    assert.equal(calls[0].options.headers['X-User-Id'], 'user-123');
    assert.ok(calls[1].url.endsWith('/interviews/start'));
    assert.ok(calls[2].url.endsWith('/interviews/sess-1/answer'));
    assert.ok(calls[3].url.endsWith('/interviews/sess-1/complete'));
    assert.ok(calls[4].url.endsWith('/interviews/history'));
    assert.equal(calls[5].options.method, 'DELETE');
  } finally {
    globalThis.fetch = originalFetch;
  }
});
