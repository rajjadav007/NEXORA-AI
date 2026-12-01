import { apiRequest } from './api.js';
import { getActiveUserId } from './jobDescriptionService.js';

const VALID_STATUSES = new Set(['pending', 'in_progress', 'completed']);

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

export async function getLearningDashboard(
  { roadmapId = null, year = null, month = null, useAi = false } = {},
  userId
) {
  const query = buildQuery({
    roadmap_id: roadmapId,
    year,
    month,
    use_ai: useAi ? 'true' : 'false',
  });
  return apiRequest(`/learning-progress/dashboard${query}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function listTrackedTasks(
  { roadmapId = null, status = null, weekNumber = null } = {},
  userId
) {
  if (status && !VALID_STATUSES.has(status)) {
    throw new Error('Invalid task status filter.');
  }
  const query = buildQuery({
    roadmap_id: roadmapId,
    status,
    week_number: weekNumber,
  });
  return apiRequest(`/learning-progress/tasks${query}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function updateTaskProgress(itemId, payload = {}, userId) {
  if (!itemId) {
    throw new Error('itemId is required.');
  }
  if (payload.status !== undefined && !VALID_STATUSES.has(payload.status)) {
    throw new Error('Invalid task status.');
  }
  if (
    payload.progressPercentage !== undefined &&
    (Number(payload.progressPercentage) < 0 || Number(payload.progressPercentage) > 100)
  ) {
    throw new Error('progressPercentage must be between 0 and 100.');
  }
  if (payload.actualHours !== undefined && Number(payload.actualHours) < 0) {
    throw new Error('actualHours cannot be negative.');
  }
  if (payload.addStudyHours !== undefined && Number(payload.addStudyHours) <= 0) {
    throw new Error('addStudyHours must be greater than 0.');
  }

  const body = {};
  if (payload.status !== undefined) body.status = payload.status;
  if (payload.progressPercentage !== undefined) {
    body.progress_percentage = Number(payload.progressPercentage);
  }
  if (payload.actualHours !== undefined) body.actual_hours = Number(payload.actualHours);
  if (payload.addStudyHours !== undefined) body.add_study_hours = Number(payload.addStudyHours);
  if (payload.studyDate) body.study_date = payload.studyDate;
  if (payload.notes !== undefined) body.notes = payload.notes;
  if (payload.completedAt !== undefined) body.completed_at = payload.completedAt;

  if (Object.keys(body).length === 0) {
    throw new Error('At least one progress field must be provided.');
  }

  return apiRequest(`/learning-progress/tasks/${encodeURIComponent(itemId)}`, {
    method: 'PATCH',
    headers: buildHeaders(userId),
    body: JSON.stringify(body),
  });
}

export async function logStudySession(
  { roadmapItemId, studyDate = null, studyHours, notes = null },
  userId
) {
  if (!roadmapItemId) {
    throw new Error('roadmapItemId is required.');
  }
  const hrs = Number(studyHours);
  if (!Number.isFinite(hrs) || hrs <= 0 || hrs > 24) {
    throw new Error('studyHours must be between 0.1 and 24.');
  }
  const body = {
    roadmap_item_id: roadmapItemId,
    study_hours: hrs,
  };
  if (studyDate) body.study_date = studyDate;
  if (notes !== null && notes !== undefined && String(notes).trim()) {
    body.notes = String(notes).trim();
  }
  return apiRequest('/learning-progress/study-logs', {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify(body),
  });
}

export async function getLearningAnalytics(roadmapId = null, userId) {
  const query = buildQuery({ roadmap_id: roadmapId });
  return apiRequest(`/learning-progress/analytics${query}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function getLearningCalendar({ roadmapId = null, year = null, month = null } = {}, userId) {
  const query = buildQuery({ roadmap_id: roadmapId, year, month });
  return apiRequest(`/learning-progress/calendar${query}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function getLearningInsights({ roadmapId = null, useAi = false } = {}, userId) {
  const query = buildQuery({
    roadmap_id: roadmapId,
    use_ai: useAi ? 'true' : 'false',
  });
  return apiRequest(`/learning-progress/insights${query}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function getLearningGoals(roadmapId = null, userId) {
  const query = buildQuery({ roadmap_id: roadmapId });
  return apiRequest(`/learning-progress/goals${query}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function upsertLearningGoals(
  {
    roadmapId = null,
    dailyStudyTargetHours,
    weeklyStudyTargetHours,
    weeklyTasksTarget,
    activeDaysPerWeekTarget = 5,
    targetCompletionDate = null,
  },
  userId
) {
  const daily = Number(dailyStudyTargetHours);
  const weeklyHours = Number(weeklyStudyTargetHours);
  const weeklyTasks = Number(weeklyTasksTarget);
  const activeDays = Number(activeDaysPerWeekTarget);

  if (!Number.isFinite(daily) || daily < 0.25 || daily > 16) {
    throw new Error('Daily study target must be between 0.25 and 16 hours.');
  }
  if (!Number.isFinite(weeklyHours) || weeklyHours < 0.5 || weeklyHours > 100) {
    throw new Error('Weekly study target must be between 0.5 and 100 hours.');
  }
  if (!Number.isInteger(weeklyTasks) || weeklyTasks < 1 || weeklyTasks > 100) {
    throw new Error('Weekly tasks target must be a whole number between 1 and 100.');
  }
  if (!Number.isInteger(activeDays) || activeDays < 1 || activeDays > 7) {
    throw new Error('Active days per week target must be between 1 and 7.');
  }

  const body = {
    daily_study_target_hours: daily,
    weekly_study_target_hours: weeklyHours,
    weekly_tasks_target: weeklyTasks,
    active_days_per_week_target: activeDays,
  };
  if (roadmapId) body.roadmap_id = roadmapId;
  if (targetCompletionDate) body.target_completion_date = targetCompletionDate;

  return apiRequest('/learning-progress/goals', {
    method: 'PUT',
    headers: buildHeaders(userId),
    body: JSON.stringify(body),
  });
}
