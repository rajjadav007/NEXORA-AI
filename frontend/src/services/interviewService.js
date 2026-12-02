import { apiRequest } from './api.js';
import { getActiveUserId } from './jobDescriptionService.js';

export const INTERVIEW_TYPES = new Set(['technical', 'hr', 'job_specific', 'project']);
export const INTERVIEW_DIFFICULTIES = new Set(['beginner', 'intermediate', 'advanced']);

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

export async function getInterviewContext(
  { roadmapId = null, jobDescriptionId = null, resumeId = null } = {},
  userId
) {
  const query = buildQuery({
    roadmap_id: roadmapId,
    job_description_id: jobDescriptionId,
    resume_id: resumeId,
  });
  return apiRequest(`/interviews/context${query}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function getInterviewHistory(userId) {
  return apiRequest('/interviews/history', {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function startInterview(
  {
    interviewType = 'technical',
    difficulty = 'intermediate',
    durationMinutes = 15,
    jobDescriptionId = null,
    roadmapId = null,
    resumeId = null,
    projectId = null,
    focusTopic = null,
  },
  userId
) {
  if (!INTERVIEW_TYPES.has(interviewType)) {
    throw new Error('Invalid interview type.');
  }
  if (!INTERVIEW_DIFFICULTIES.has(difficulty)) {
    throw new Error('Invalid difficulty level.');
  }
  const dur = Number(durationMinutes);
  if (!Number.isInteger(dur) || dur < 5 || dur > 90) {
    throw new Error('durationMinutes must be between 5 and 90.');
  }

  const body = {
    interview_type: interviewType,
    difficulty,
    duration_minutes: dur,
  };
  if (jobDescriptionId) body.job_description_id = jobDescriptionId;
  if (roadmapId) body.roadmap_id = roadmapId;
  if (resumeId) body.resume_id = resumeId;
  if (projectId) body.project_id = projectId;
  if (focusTopic && String(focusTopic).trim()) body.focus_topic = String(focusTopic).trim();

  return apiRequest('/interviews/start', {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify(body),
  });
}

export async function getInterviewSession(sessionId, userId) {
  if (!sessionId) throw new Error('sessionId is required.');
  return apiRequest(`/interviews/${encodeURIComponent(sessionId)}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function submitInterviewAnswer(
  sessionId,
  {
    turnId,
    answerText = '',
    answerMode = 'text',
    transcriptionEdited = false,
    skipped = false,
    timeSpentSeconds = 0,
    elapsedSeconds = null,
  },
  userId
) {
  if (!sessionId) throw new Error('sessionId is required.');
  if (!turnId) throw new Error('turnId is required.');
  if (!skipped && !String(answerText ?? '').trim()) {
    throw new Error('Please enter an answer or click Skip Question.');
  }

  const body = {
    turn_id: turnId,
    answer_text: skipped ? null : String(answerText).trim(),
    answer_mode: answerMode === 'voice' ? 'voice' : 'text',
    transcription_edited: Boolean(transcriptionEdited),
    skipped: Boolean(skipped),
    time_spent_seconds: Math.max(0, Math.round(Number(timeSpentSeconds) || 0)),
  };
  if (elapsedSeconds !== null && elapsedSeconds !== undefined) {
    body.elapsed_seconds = Math.max(0, Math.round(Number(elapsedSeconds) || 0));
  }

  return apiRequest(`/interviews/${encodeURIComponent(sessionId)}/answer`, {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify(body),
  });
}

export async function completeInterview(sessionId, elapsedSeconds = null, userId) {
  if (!sessionId) throw new Error('sessionId is required.');
  const body =
    elapsedSeconds !== null && elapsedSeconds !== undefined
      ? { elapsed_seconds: Math.max(0, Math.round(Number(elapsedSeconds) || 0)) }
      : {};
  return apiRequest(`/interviews/${encodeURIComponent(sessionId)}/complete`, {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify(body),
  });
}

export async function restartInterview(sessionId, userId) {
  if (!sessionId) throw new Error('sessionId is required.');
  return apiRequest(`/interviews/${encodeURIComponent(sessionId)}/restart`, {
    method: 'POST',
    headers: buildHeaders(userId),
  });
}

export async function deleteInterview(sessionId, userId) {
  if (!sessionId) throw new Error('sessionId is required.');
  return apiRequest(`/interviews/${encodeURIComponent(sessionId)}`, {
    method: 'DELETE',
    headers: buildHeaders(userId),
  });
}
