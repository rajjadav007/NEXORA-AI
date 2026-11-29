import { apiRequest } from './api.js';
import { getActiveUserId } from './jobDescriptionService.js';

function buildHeaders(userId) {
  return {
    'X-User-Id': userId || getActiveUserId(),
  };
}

/**
 * Run or retrieve cached detailed skill gap analysis for a resume & job description.
 */
export async function analyzeSkillGaps(
  { resumeId, jobDescriptionId, matchResultId = null, regenerate = false, useAi = true },
  userId
) {
  if (!resumeId || !jobDescriptionId) {
    throw new Error('Both resumeId and jobDescriptionId are required.');
  }
  const body = {
    resume_id: resumeId,
    job_description_id: jobDescriptionId,
    regenerate,
    use_ai: useAi,
  };
  if (matchResultId) {
    body.match_result_id = matchResultId;
  }
  return apiRequest('/skill-gaps/analyze', {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify(body),
  });
}

/**
 * List saved skill gap analyses for the active user.
 */
export async function listSkillGapAnalyses(params = {}, userId) {
  const qs = new URLSearchParams();
  if (params.resumeId) qs.set('resume_id', params.resumeId);
  if (params.jobDescriptionId) qs.set('job_description_id', params.jobDescriptionId);
  const query = qs.toString() ? `?${qs.toString()}` : '';
  return apiRequest(`/skill-gaps${query}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

/**
 * Retrieve a persisted skill gap analysis by ID.
 */
export async function getSkillGapById(analysisId, userId) {
  if (!analysisId) {
    throw new Error('analysisId is required.');
  }
  return apiRequest(`/skill-gaps/${encodeURIComponent(analysisId)}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

/**
 * Retrieve the latest skill gap analysis for a job description.
 */
export async function getSkillGapByJob(jobId, resumeId = null, userId) {
  if (!jobId) {
    throw new Error('jobId is required.');
  }
  const query = resumeId ? `?resume_id=${encodeURIComponent(resumeId)}` : '';
  return apiRequest(`/skill-gaps/job/${encodeURIComponent(jobId)}${query}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

/**
 * Regenerate an existing skill gap analysis by ID.
 */
export async function regenerateSkillGap(analysisId, useAi = true, userId) {
  if (!analysisId) {
    throw new Error('analysisId is required.');
  }
  return apiRequest(`/skill-gaps/${encodeURIComponent(analysisId)}/regenerate?use_ai=${Boolean(useAi)}`, {
    method: 'POST',
    headers: buildHeaders(userId),
  });
}
