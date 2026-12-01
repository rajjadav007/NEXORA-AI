import { apiRequest } from './api.js';
import { getActiveUserId } from './jobDescriptionService.js';

function buildHeaders(userId) {
  return {
    'X-User-Id': userId || getActiveUserId(),
  };
}

export async function generateRoadmap(
  {
    resumeId,
    jobDescriptionId,
    skillGapAnalysisId = null,
    dailyHours = 2.0,
    totalDurationWeeks = 4,
    currentSkillLevel = 'intermediate',
    preferredLearningMethod = 'hands_on',
    careerGoal = null,
    regenerate = false,
    useAi = true,
  },
  userId
) {
  if (!resumeId || !jobDescriptionId) {
    throw new Error('Both resumeId and jobDescriptionId are required.');
  }
  const body = {
    resume_id: resumeId,
    job_description_id: jobDescriptionId,
    daily_hours: Number(dailyHours),
    total_duration_weeks: Number(totalDurationWeeks),
    current_skill_level: currentSkillLevel,
    preferred_learning_method: preferredLearningMethod,
    regenerate,
    use_ai: useAi,
  };
  if (skillGapAnalysisId) {
    body.skill_gap_analysis_id = skillGapAnalysisId;
  }
  if (careerGoal && String(careerGoal).trim()) {
    body.career_goal = String(careerGoal).trim();
  }
  return apiRequest('/roadmaps/generate', {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify(body),
  });
}

export async function listRoadmaps(params = {}, userId) {
  const qs = new URLSearchParams();
  if (params.resumeId) qs.set('resume_id', params.resumeId);
  if (params.jobDescriptionId) qs.set('job_description_id', params.jobDescriptionId);
  const query = qs.toString() ? `?${qs.toString()}` : '';
  return apiRequest(`/roadmaps${query}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function getRoadmapById(roadmapId, userId) {
  if (!roadmapId) {
    throw new Error('roadmapId is required.');
  }
  return apiRequest(`/roadmaps/${encodeURIComponent(roadmapId)}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function getRoadmapProgress(roadmapId, userId) {
  if (!roadmapId) {
    throw new Error('roadmapId is required.');
  }
  return apiRequest(`/roadmaps/${encodeURIComponent(roadmapId)}/progress`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function updateRoadmapItemStatus(roadmapId, itemId, status, userId) {
  if (!roadmapId || !itemId) {
    throw new Error('Both roadmapId and itemId are required.');
  }
  if (!['pending', 'in_progress', 'completed'].includes(status)) {
    throw new Error('Invalid task status.');
  }
  return apiRequest(
    `/roadmaps/${encodeURIComponent(roadmapId)}/items/${encodeURIComponent(itemId)}`,
    {
      method: 'PATCH',
      headers: buildHeaders(userId),
      body: JSON.stringify({ status }),
    }
  );
}

export async function updateRoadmapPreferences(roadmapId, preferences = {}, userId) {
  if (!roadmapId) {
    throw new Error('roadmapId is required.');
  }
  const body = { regenerate: preferences.regenerate ?? true, use_ai: preferences.useAi ?? true };
  if (preferences.dailyHours !== undefined) body.daily_hours = Number(preferences.dailyHours);
  if (preferences.totalDurationWeeks !== undefined) {
    body.total_duration_weeks = Number(preferences.totalDurationWeeks);
  }
  if (preferences.currentSkillLevel) body.current_skill_level = preferences.currentSkillLevel;
  if (preferences.preferredLearningMethod) {
    body.preferred_learning_method = preferences.preferredLearningMethod;
  }
  if (preferences.careerGoal !== undefined && String(preferences.careerGoal).trim()) {
    body.career_goal = String(preferences.careerGoal).trim();
  }
  return apiRequest(`/roadmaps/${encodeURIComponent(roadmapId)}/preferences`, {
    method: 'PATCH',
    headers: buildHeaders(userId),
    body: JSON.stringify(body),
  });
}

export async function regenerateRoadmap(roadmapId, useAi = true, userId) {
  if (!roadmapId) {
    throw new Error('roadmapId is required.');
  }
  return apiRequest(
    `/roadmaps/${encodeURIComponent(roadmapId)}/regenerate?use_ai=${Boolean(useAi)}`,
    {
      method: 'POST',
      headers: buildHeaders(userId),
    }
  );
}

export async function deleteRoadmap(roadmapId, userId) {
  if (!roadmapId) {
    throw new Error('roadmapId is required.');
  }
  return apiRequest(`/roadmaps/${encodeURIComponent(roadmapId)}`, {
    method: 'DELETE',
    headers: buildHeaders(userId),
  });
}
