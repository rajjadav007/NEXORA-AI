import test from 'node:test';
import assert from 'node:assert/strict';
import {
  createScheduledReminder,
  dispatchNotification,
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  subscribeBrowserPush,
  updateNotificationPreferences,
  urlBase64ToUint8Array,
} from '../src/services/notificationService.js';

test('urlBase64ToUint8Array decodes base64url VAPID key', () => {
  const arr = urlBase64ToUint8Array('SGVsbG8');
  assert.equal(arr.length, 5);
  assert.equal(arr[0], 72);
});

test('notificationService validates required fields and browser push fallback', async () => {
  await assert.rejects(
    () => dispatchNotification({ title: '', message: 'msg' }),
    /title and message are required/
  );
  await assert.rejects(
    () => createScheduledReminder({ title: 'Rem', scheduled_for: '' }),
    /Reminder title and scheduled_for are required/
  );
  await assert.rejects(
    () => subscribeBrowserPush('user-1'),
    /not supported in this browser/
  );
});

test('notificationService sends expected endpoints and X-User-Id headers', async () => {
  const calls = [];
  const originalFetch = globalThis.fetch;
  globalThis.fetch = async (url, options) => {
    calls.push({ url, options });
    return new Response(JSON.stringify({ success: true, data: [], unread_count: 0 }), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    });
  };

  try {
    await listNotifications({ category: 'interview', unreadOnly: true }, 'u-1');
    await markNotificationRead('n-1', 'u-1');
    await markAllNotificationsRead('u-1');
    await updateNotificationPreferences({ email_enabled: false, timezone: 'UTC' }, 'u-1');

    assert.equal(calls.length, 4);
    assert.ok(calls[0].url.includes('/notifications?category=interview&unread_only=true'));
    assert.equal(calls[0].options.headers['X-User-Id'], 'u-1');
    assert.ok(calls[1].url.endsWith('/notifications/n-1/read'));
    assert.ok(calls[2].url.endsWith('/notifications/read-all'));
    assert.equal(calls[3].options.method, 'PUT');
  } finally {
    globalThis.fetch = originalFetch;
  }
});
