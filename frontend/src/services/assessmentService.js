import { apiRequest } from './api.js';
import { getActiveUserId } from './jobDescriptionService.js';

export const ASSESSMENT_DIFFICULTIES = new Set(['beginner', 'intermediate', 'advanced']);
export const QUESTION_TYPES = new Set(['mcq', 'true_false', 'short_answer', 'coding']);

function buildHeaders(userId) {
  return {
    'X-User-Id': userId || getActiveUserId(),
  };
}

function buildQuery(params = {}) {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([key, val]) => {
    if (val !== undefined && val !== null && val !== '') {
      qs.set(key, String(val));
    }
  });
  const str = qs.toString();
  return str ? `?${str}` : '';
}

export async function getAssessmentContext(roadmapId = null, userId) {
  const query = buildQuery({ roadmap_id: roadmapId });
  return apiRequest(`/assessments/context${query}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function generateAssessment(
  {
    skillName,
    topic = null,
    difficulty = 'intermediate',
    questionCount = 5,
    durationMinutes = 15,
    careerRole = null,
    roadmapId = null,
    questionTypes = ['mcq', 'true_false', 'short_answer', 'coding'],
  },
  userId
) {
  const cleanedSkill = String(skillName ?? '').trim();
  if (!cleanedSkill) {
    throw new Error('skillName is required.');
  }
  if (!ASSESSMENT_DIFFICULTIES.has(difficulty)) {
    throw new Error('Invalid difficulty level.');
  }
  const qCount = Number(questionCount);
  if (!Number.isInteger(qCount) || qCount < 2 || qCount > 20) {
    throw new Error('questionCount must be between 2 and 20.');
  }
  const dur = Number(durationMinutes);
  if (!Number.isInteger(dur) || dur < 3 || dur > 120) {
    throw new Error('durationMinutes must be between 3 and 120.');
  }
  const validTypes = (questionTypes || []).filter((t) => QUESTION_TYPES.has(t));
  if (validTypes.length === 0) {
    throw new Error('At least one valid question type is required.');
  }

  const body = {
    skill_name: cleanedSkill,
    difficulty,
    question_count: qCount,
    duration_minutes: dur,
    question_types: validTypes,
  };
  if (topic && String(topic).trim()) body.topic = String(topic).trim();
  if (careerRole && String(careerRole).trim()) body.career_role = String(careerRole).trim();
  if (roadmapId) body.roadmap_id = roadmapId;

  return apiRequest('/assessments/generate', {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify(body),
  });
}

export async function listAssessments(userId) {
  return apiRequest('/assessments', {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function getAssessment(assessmentId, userId) {
  if (!assessmentId) throw new Error('assessmentId is required.');
  return apiRequest(`/assessments/${encodeURIComponent(assessmentId)}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function startAssessmentAttempt(assessmentId, resume = true, userId) {
  if (!assessmentId) throw new Error('assessmentId is required.');
  const query = buildQuery({ resume: resume ? 'true' : 'false' });
  return apiRequest(`/assessments/${encodeURIComponent(assessmentId)}/start${query}`, {
    method: 'POST',
    headers: buildHeaders(userId),
  });
}

export async function getAssessmentAttempt(attemptId, userId) {
  if (!attemptId) throw new Error('attemptId is required.');
  return apiRequest(`/assessments/attempts/${encodeURIComponent(attemptId)}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function saveAttemptProgress(attemptId, { answers = {}, timeTakenSeconds = null } = {}, userId) {
  if (!attemptId) throw new Error('attemptId is required.');
  const body = { answers };
  if (timeTakenSeconds !== null && timeTakenSeconds !== undefined) {
    body.time_taken_seconds = Number(timeTakenSeconds);
  }
  return apiRequest(`/assessments/attempts/${encodeURIComponent(attemptId)}/progress`, {
    method: 'PATCH',
    headers: buildHeaders(userId),
    body: JSON.stringify(body),
  });
}

export async function submitAssessmentAttempt(attemptId, { answers = {}, timeTakenSeconds = 0 } = {}, userId) {
  if (!attemptId) throw new Error('attemptId is required.');
  return apiRequest(`/assessments/attempts/${encodeURIComponent(attemptId)}/submit`, {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify({
      answers,
      time_taken_seconds: Math.max(0, Number(timeTakenSeconds) || 0),
    }),
  });
}

export async function getAssessmentHistory(assessmentId = null, userId) {
  const query = buildQuery({ assessment_id: assessmentId });
  return apiRequest(`/assessments/history${query}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}
