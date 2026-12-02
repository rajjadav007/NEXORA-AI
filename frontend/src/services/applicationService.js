import { apiRequest } from './api.js';
import { getActiveUserId } from './jobDescriptionService.js';

export const APPLICATION_STATUSES = [
  'interested',
  'preparing',
  'applied',
  'under_review',
  'shortlisted',
  'assessment',
  'interview_scheduled',
  'interview_completed',
  'offer_received',
  'rejected',
  'withdrawn',
];

const STATUS_SET = new Set(APPLICATION_STATUSES);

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

export async function getApplicationContext(userId) {
  return apiRequest('/applications/context', {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function listApplications(filters = {}, userId) {
  const query = buildQuery({
    search: filters.search,
    company: filters.company,
    role: filters.role,
    status: filters.status,
    date_from: filters.dateFrom,
    date_to: filters.dateTo,
    sort_by: filters.sortBy || 'created_at',
    sort_order: filters.sortOrder || 'desc',
  });
  return apiRequest(`/applications${query}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function createApplication(payload, userId) {
  if (!payload?.job_description_id) {
    if (!String(payload?.job_title ?? '').trim() || !String(payload?.company_name ?? '').trim()) {
      throw new Error('job_title and company_name are required for manual applications.');
    }
  }
  if (payload?.status && !STATUS_SET.has(payload.status)) {
    throw new Error('Invalid application status.');
  }
  return apiRequest('/applications', {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify(payload),
  });
}

export async function getApplicationDetail(applicationId, userId) {
  if (!applicationId) throw new Error('applicationId is required.');
  return apiRequest(`/applications/${encodeURIComponent(applicationId)}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function updateApplication(applicationId, payload, userId) {
  if (!applicationId) throw new Error('applicationId is required.');
  return apiRequest(`/applications/${encodeURIComponent(applicationId)}`, {
    method: 'PATCH',
    headers: buildHeaders(userId),
    body: JSON.stringify(payload),
  });
}

export async function updateApplicationStatus(applicationId, { status, note = null, appliedAt = null }, userId) {
  if (!applicationId) throw new Error('applicationId is required.');
  if (!STATUS_SET.has(status)) throw new Error('Invalid application status.');
  const body = { status };
  if (note) body.note = note;
  if (appliedAt) body.applied_at = appliedAt;
  return apiRequest(`/applications/${encodeURIComponent(applicationId)}/status`, {
    method: 'PATCH',
    headers: buildHeaders(userId),
    body: JSON.stringify(body),
  });
}

export async function deleteApplication(applicationId, userId) {
  if (!applicationId) throw new Error('applicationId is required.');
  return apiRequest(`/applications/${encodeURIComponent(applicationId)}`, {
    method: 'DELETE',
    headers: buildHeaders(userId),
  });
}

export async function addApplicationInterview(applicationId, payload, userId) {
  if (!applicationId) throw new Error('applicationId is required.');
  if (!String(payload?.interview_date ?? '').trim()) {
    throw new Error('interview_date is required.');
  }
  return apiRequest(`/applications/${encodeURIComponent(applicationId)}/interviews`, {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify(payload),
  });
}

export async function updateApplicationInterview(applicationId, interviewId, payload, userId) {
  if (!applicationId || !interviewId) throw new Error('applicationId and interviewId are required.');
  return apiRequest(
    `/applications/${encodeURIComponent(applicationId)}/interviews/${encodeURIComponent(interviewId)}`,
    {
      method: 'PATCH',
      headers: buildHeaders(userId),
      body: JSON.stringify(payload),
    }
  );
}

export async function deleteApplicationInterview(applicationId, interviewId, userId) {
  if (!applicationId || !interviewId) throw new Error('applicationId and interviewId are required.');
  return apiRequest(
    `/applications/${encodeURIComponent(applicationId)}/interviews/${encodeURIComponent(interviewId)}`,
    {
      method: 'DELETE',
      headers: buildHeaders(userId),
    }
  );
}

export async function listAllReminders(pendingOnly = false, userId) {
  const query = buildQuery({ pending_only: pendingOnly ? 'true' : '' });
  return apiRequest(`/applications/reminders${query}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function addApplicationReminder(applicationId, payload, userId) {
  if (!applicationId) throw new Error('applicationId is required.');
  if (!String(payload?.title ?? '').trim() || !payload?.due_at) {
    throw new Error('Reminder title and due_at are required.');
  }
  return apiRequest(`/applications/${encodeURIComponent(applicationId)}/reminders`, {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify(payload),
  });
}

export async function updateReminder(reminderId, payload, userId) {
  if (!reminderId) throw new Error('reminderId is required.');
  return apiRequest(`/applications/reminders/${encodeURIComponent(reminderId)}`, {
    method: 'PATCH',
    headers: buildHeaders(userId),
    body: JSON.stringify(payload),
  });
}

export async function deleteReminder(reminderId, userId) {
  if (!reminderId) throw new Error('reminderId is required.');
  return apiRequest(`/applications/reminders/${encodeURIComponent(reminderId)}`, {
    method: 'DELETE',
    headers: buildHeaders(userId),
  });
}

export async function getApplicationAnalytics(userId) {
  return apiRequest('/applications/analytics', {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function generateApplicationInsights(userId) {
  return apiRequest('/applications/insights', {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify({}),
  });
}
