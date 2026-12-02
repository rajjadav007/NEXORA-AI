import { apiRequest } from './api.js';
import { getActiveUserId } from './jobDescriptionService.js';

export const LEARNING_MODES = new Set(['explain', 'code', 'practice', 'interview']);
export const DIFFICULTY_LEVELS = new Set(['beginner', 'intermediate', 'advanced']);
export const CHAT_ACTIONS = new Set(['chat', 'debug', 'quiz_from_message', 'evaluate_answer']);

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

export async function getLearningAssistantContext(
  { roadmapId = null, resumeId = null, mode = 'explain' } = {},
  userId
) {
  if (mode && !LEARNING_MODES.has(mode)) {
    throw new Error('Invalid learning mode.');
  }
  const query = buildQuery({
    roadmap_id: roadmapId,
    resume_id: resumeId,
    mode,
  });
  return apiRequest(`/learning-assistant/context${query}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function listConversations(userId) {
  return apiRequest('/learning-assistant/conversations', {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function createConversation(
  { title = null, mode = 'explain', difficulty = 'intermediate', roadmapId = null, currentTopic = null } = {},
  userId
) {
  if (!LEARNING_MODES.has(mode)) {
    throw new Error('Invalid learning mode.');
  }
  if (!DIFFICULTY_LEVELS.has(difficulty)) {
    throw new Error('Invalid difficulty level.');
  }
  const body = { mode, difficulty };
  if (title && String(title).trim()) body.title = String(title).trim();
  if (roadmapId) body.roadmap_id = roadmapId;
  if (currentTopic && String(currentTopic).trim()) body.current_topic = String(currentTopic).trim();

  return apiRequest('/learning-assistant/conversations', {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify(body),
  });
}

export async function getConversation(conversationId, userId) {
  if (!conversationId) {
    throw new Error('conversationId is required.');
  }
  return apiRequest(`/learning-assistant/conversations/${encodeURIComponent(conversationId)}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function updateConversation(conversationId, payload = {}, userId) {
  if (!conversationId) {
    throw new Error('conversationId is required.');
  }
  if (payload.mode && !LEARNING_MODES.has(payload.mode)) {
    throw new Error('Invalid learning mode.');
  }
  if (payload.difficulty && !DIFFICULTY_LEVELS.has(payload.difficulty)) {
    throw new Error('Invalid difficulty level.');
  }
  const body = {};
  if (payload.title !== undefined) body.title = String(payload.title).trim();
  if (payload.mode !== undefined) body.mode = payload.mode;
  if (payload.difficulty !== undefined) body.difficulty = payload.difficulty;
  if (payload.roadmapId !== undefined) body.roadmap_id = payload.roadmapId;
  if (payload.currentTopic !== undefined) body.current_topic = payload.currentTopic;

  return apiRequest(`/learning-assistant/conversations/${encodeURIComponent(conversationId)}`, {
    method: 'PATCH',
    headers: buildHeaders(userId),
    body: JSON.stringify(body),
  });
}

export async function clearConversation(conversationId, userId) {
  if (!conversationId) {
    throw new Error('conversationId is required.');
  }
  return apiRequest(`/learning-assistant/conversations/${encodeURIComponent(conversationId)}/clear`, {
    method: 'POST',
    headers: buildHeaders(userId),
  });
}

export async function deleteConversation(conversationId, userId) {
  if (!conversationId) {
    throw new Error('conversationId is required.');
  }
  return apiRequest(`/learning-assistant/conversations/${encodeURIComponent(conversationId)}`, {
    method: 'DELETE',
    headers: buildHeaders(userId),
  });
}

export async function sendLearningMessage(
  {
    conversationId = null,
    message,
    mode = null,
    difficulty = null,
    action = 'chat',
    codeSnippet = null,
    codeLanguage = null,
    roadmapId = null,
    sourceMessageId = null,
  },
  userId
) {
  const cleaned = String(message ?? '').trim();
  if (!cleaned) {
    throw new Error('Message cannot be empty.');
  }
  if (mode && !LEARNING_MODES.has(mode)) {
    throw new Error('Invalid learning mode.');
  }
  if (difficulty && !DIFFICULTY_LEVELS.has(difficulty)) {
    throw new Error('Invalid difficulty level.');
  }
  if (action && !CHAT_ACTIONS.has(action)) {
    throw new Error('Invalid chat action.');
  }

  const body = {
    message: cleaned,
    action: action || 'chat',
  };
  if (mode) body.mode = mode;
  if (difficulty) body.difficulty = difficulty;
  if (codeSnippet && String(codeSnippet).trim()) body.code_snippet = String(codeSnippet).trim();
  if (codeLanguage && String(codeLanguage).trim()) body.code_language = String(codeLanguage).trim();
  if (roadmapId) body.roadmap_id = roadmapId;
  if (sourceMessageId) body.source_message_id = sourceMessageId;

  const endpoint = conversationId
    ? `/learning-assistant/conversations/${encodeURIComponent(conversationId)}/chat`
    : '/learning-assistant/chat';

  return apiRequest(endpoint, {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify(body),
  });
}

export async function toggleMessageBookmark(
  messageId,
  { isBookmarked = undefined, isSavedExplanation = undefined, savedTitle = undefined } = {},
  userId
) {
  if (!messageId) {
    throw new Error('messageId is required.');
  }
  const body = {};
  if (isBookmarked !== undefined) body.is_bookmarked = Boolean(isBookmarked);
  if (isSavedExplanation !== undefined) body.is_saved_explanation = Boolean(isSavedExplanation);
  if (savedTitle !== undefined) body.saved_title = savedTitle;

  if (Object.keys(body).length === 0) {
    throw new Error('At least one bookmark/save field must be provided.');
  }

  return apiRequest(`/learning-assistant/messages/${encodeURIComponent(messageId)}/bookmark`, {
    method: 'PATCH',
    headers: buildHeaders(userId),
    body: JSON.stringify(body),
  });
}

export async function listSavedLearningItems(kind = 'all', userId) {
  const query = buildQuery({ kind });
  return apiRequest(`/learning-assistant/saved${query}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}
