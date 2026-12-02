import { apiRequest } from './api.js';
import { getActiveUserId } from './jobDescriptionService.js';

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

export function urlBase64ToUint8Array(base64String) {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/');
  const rawData = atob(base64);
  const outputArray = new Uint8Array(rawData.length);
  for (let i = 0; i < rawData.length; i += 1) {
    outputArray[i] = rawData.charCodeAt(i);
  }
  return outputArray;
}

export async function listNotifications({ category = null, unreadOnly = false } = {}, userId) {
  const query = buildQuery({
    category,
    unread_only: unreadOnly ? 'true' : '',
  });
  return apiRequest(`/notifications${query}`, {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function markNotificationRead(notificationId, userId) {
  if (!notificationId) throw new Error('notificationId is required.');
  return apiRequest(`/notifications/${encodeURIComponent(notificationId)}/read`, {
    method: 'PATCH',
    headers: buildHeaders(userId),
  });
}

export async function markAllNotificationsRead(userId) {
  return apiRequest('/notifications/read-all', {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify({}),
  });
}

export async function deleteNotification(notificationId, userId) {
  if (!notificationId) throw new Error('notificationId is required.');
  return apiRequest(`/notifications/${encodeURIComponent(notificationId)}`, {
    method: 'DELETE',
    headers: buildHeaders(userId),
  });
}

export async function dispatchNotification(payload, userId) {
  if (!String(payload?.title ?? '').trim() || !String(payload?.message ?? '').trim()) {
    throw new Error('title and message are required.');
  }
  return apiRequest('/notifications/dispatch', {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify(payload),
  });
}

export async function getNotificationPreferences(userId) {
  return apiRequest('/notifications/preferences', {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function updateNotificationPreferences(payload, userId) {
  return apiRequest('/notifications/preferences', {
    method: 'PUT',
    headers: buildHeaders(userId),
    body: JSON.stringify(payload),
  });
}

export async function getVapidPublicKey() {
  return apiRequest('/notifications/push/vapid-public-key', { method: 'GET' });
}

export async function listPushSubscriptions(userId) {
  return apiRequest('/notifications/push/subscriptions', {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function registerPushSubscription(subscriptionPayload, userId) {
  if (!subscriptionPayload?.endpoint || !subscriptionPayload?.keys?.p256dh || !subscriptionPayload?.keys?.auth) {
    throw new Error('Valid push subscription endpoint and keys are required.');
  }
  return apiRequest('/notifications/push/subscribe', {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify(subscriptionPayload),
  });
}

export async function deletePushSubscription(subId, userId) {
  if (!subId) throw new Error('subId is required.');
  return apiRequest(`/notifications/push/subscriptions/${encodeURIComponent(subId)}`, {
    method: 'DELETE',
    headers: buildHeaders(userId),
  });
}

export async function listScheduledReminders(userId) {
  return apiRequest('/notifications/reminders', {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function createScheduledReminder(payload, userId) {
  if (!String(payload?.title ?? '').trim() || !payload?.scheduled_for) {
    throw new Error('Reminder title and scheduled_for are required.');
  }
  return apiRequest('/notifications/reminders', {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify(payload),
  });
}

export async function cancelScheduledReminder(reminderId, userId) {
  if (!reminderId) throw new Error('reminderId is required.');
  return apiRequest(`/notifications/reminders/${encodeURIComponent(reminderId)}`, {
    method: 'DELETE',
    headers: buildHeaders(userId),
  });
}

export async function processDueReminders(userId) {
  return apiRequest('/notifications/reminders/process-due', {
    method: 'POST',
    headers: buildHeaders(userId),
    body: JSON.stringify({}),
  });
}

export async function listDeliveryLogs(userId) {
  return apiRequest('/notifications/delivery-logs', {
    method: 'GET',
    headers: buildHeaders(userId),
  });
}

export async function subscribeBrowserPush(userId) {
  if (
    typeof window === 'undefined' ||
    !('Notification' in window) ||
    !('serviceWorker' in navigator) ||
    !('PushManager' in window)
  ) {
    throw new Error('Browser push notifications are not supported in this browser.');
  }

  const permission = await window.Notification.requestPermission();
  if (permission !== 'granted') {
    throw new Error(`Browser notification permission is '${permission}'.`);
  }

  const vapidRes = await getVapidPublicKey();
  if (!vapidRes?.configured || !vapidRes?.vapid_public_key) {
    throw new Error('VAPID public key is not configured on the server.');
  }

  const reg = await navigator.serviceWorker.register('/sw.js');
  await navigator.serviceWorker.ready;
  const sub = await reg.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: urlBase64ToUint8Array(vapidRes.vapid_public_key),
  });
  const json = sub.toJSON();
  return registerPushSubscription(
    {
      endpoint: json.endpoint,
      keys: {
        p256dh: json.keys.p256dh,
        auth: json.keys.auth,
      },
      user_agent: navigator.userAgent,
    },
    userId
  );
}
