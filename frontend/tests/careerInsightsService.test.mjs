import test from 'node:test';
import assert from 'node:assert/strict';
import {
  analyzeCareerInsights,
  compareCareerPaths,
  deleteCareerInsight,
  getCareerContext,
  getCareerInsightById,
  getLatestCareerInsight,
  listCareerInsightHistory,
  regenerateCareerInsight,
} from '../src/services/careerInsightsService.js';

test('careerInsightsService validates required arguments', async () => {
  await assert.rejects(() => getCareerInsightById(''), /analysisId is required/);
  await assert.rejects(() => regenerateCareerInsight(''), /analysisId is required/);
  await assert.rejects(() => deleteCareerInsight(''), /analysisId is required/);
  await assert.rejects(() => compareCareerPaths(['AI Engineer']), /Select at least 2 career roles/);
});

test('careerInsightsService calls expected endpoints and X-User-Id headers', async () => {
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
    await getCareerContext('r-1', 'u-1');
    await listCareerInsightHistory('u-1');
    await getLatestCareerInsight('u-1');
    await analyzeCareerInsights({ target_role: 'AI Engineer' }, 'u-1');
    await regenerateCareerInsight('a-1', 'u-1');
    await compareCareerPaths(['AI Engineer', 'Data Scientist'], 'r-1', 'u-1');

    assert.equal(calls.length, 6);
    assert.ok(calls[0].url.includes('/career-insights/context?resume_id=r-1'));
    assert.equal(calls[0].options.headers['X-User-Id'], 'u-1');
    assert.ok(calls[1].url.endsWith('/career-insights'));
    assert.ok(calls[2].url.endsWith('/career-insights/latest'));
    assert.ok(calls[3].url.endsWith('/career-insights/analyze'));
    assert.equal(calls[3].options.method, 'POST');
    assert.ok(calls[4].url.endsWith('/career-insights/a-1/regenerate'));
    assert.ok(calls[5].url.endsWith('/career-insights/compare'));
  } finally {
    globalThis.fetch = originalFetch;
  }
});
