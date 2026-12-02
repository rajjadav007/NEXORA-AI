import { apiRequest } from './api.js';
import { getActiveUserId } from './jobDescriptionService.js';

function buildHeaders(userId) {
  return {
    'X-User-Id': userId || getActiveUserId(),
  };
}

export async function getCareerContext(resumeId, userId) {
  const query = resumeId ? `?resume_id=${encodeURIComponent(resumeId)}` : '';
  return apiRequest(`/career-insights/context${query}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function listCareerInsightHistory(userId) {
  return apiRequest('/career-insights', {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function getLatestCareerInsight(userId) {
  return apiRequest('/career-insights/latest', {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function getCareerInsightById(analysisId, userId) {
  if (!analysisId) throw new Error('analysisId is required.');
  return apiRequest(`/career-insights/${encodeURIComponent(analysisId)}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function analyzeCareerInsights(payload = {}, userId) {
  return apiRequest('/career-insights/analyze', {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify(payload),
  });
}

export async function regenerateCareerInsight(analysisId, userId) {
  if (!analysisId) throw new Error('analysisId is required.');
  return apiRequest(`/career-insights/${encodeURIComponent(analysisId)}/regenerate`, {
    method: 'POST',
    headers: buildHeaders(userId),
  });
}

export async function compareCareerPaths(roles, resumeId, userId) {
  if (!Array.isArray(roles) || roles.length < 2) {
    throw new Error('Select at least 2 career roles to compare.');
  }
  return apiRequest('/career-insights/compare', {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify({ roles, resume_id: resumeId || null }),
  });
}

export async function deleteCareerInsight(analysisId, userId) {
  if (!analysisId) throw new Error('analysisId is required.');
  return apiRequest(`/career-insights/${encodeURIComponent(analysisId)}`, {
    method: 'DELETE',
    headers: buildHeaders(userId),
  });
}
