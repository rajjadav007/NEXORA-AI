import test from 'node:test';
import assert from 'node:assert/strict';
import {
  addApplicationInterview,
  addApplicationReminder,
  createApplication,
  deleteApplication,
  generateApplicationInsights,
  getApplicationAnalytics,
  listApplications,
  updateApplicationStatus,
} from '../src/services/applicationService.js';

test('applicationService validates required fields before fetch', async () => {
  await assert.rejects(
    () => createApplication({ job_title: '', company_name: '' }),
    /required for manual applications/
  );
  await assert.rejects(
    () => updateApplicationStatus('app-1', { status: 'not_a_status' }),
    /Invalid application status/
  );
  await assert.rejects(
    () => addApplicationInterview('app-1', { interview_date: '' }),
    /interview_date is required/
  );
  await assert.rejects(
    () => addApplicationReminder('app-1', { title: '', due_at: '' }),
    /Reminder title and due_at are required/
  );
});

test('applicationService sends expected endpoints and X-User-Id headers', async () => {
  const calls = [];
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return new Response(JSON.stringify({ success: true, data: {} }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    });
  };

  try {
    await listApplications({ company: 'DeepMind', status: 'applied' }, 'user-1');
    await createApplication({ job_title: 'ML Eng', company_name: 'Acme', status: 'applied' }, 'user-1');
    await updateApplicationStatus('app-1', { status: 'shortlisted', note: 'Moved' }, 'user-1');
    await getApplicationAnalytics('user-1');
    await generateApplicationInsights('user-1');
    await deleteApplication('app-1', 'user-1');

    assert.equal(calls.length, 6);
    assert.ok(calls[0].url.includes('/applications?company=DeepMind&status=applied'));
    assert.equal(calls[0].options.headers['X-User-Id'], 'user-1');
    assert.equal(calls[1].options.method, 'POST');
    assert.ok(calls[2].url.endsWith('/applications/app-1/status'));
    assert.ok(calls[3].url.endsWith('/applications/analytics'));
    assert.ok(calls[4].url.endsWith('/applications/insights'));
    assert.equal(calls[5].options.method, 'DELETE');
  } finally {
    globalThis.fetch = originalFetch;
  }
});
