import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  Bell,
  BellOff,
  CalendarClock,
  Check,
  CheckCheck,
  History,
  Mail,
  Send,
  Settings,
  Smartphone,
  Trash2,
} from 'lucide-react';
import { PageHeader } from '../components/layout/PageHeader';
import { EmptyState } from '../components/layout/EmptyState';
import {
  Alert,
  AlertDescription,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Input,
  Label,
  LoadingIndicator,
  Select,
  Textarea,
} from '../components/ui';
import {
  cancelScheduledReminder,
  createScheduledReminder,
  deleteNotification,
  deletePushSubscription,
  dispatchNotification,
  getNotificationPreferences,
  listDeliveryLogs,
  listNotifications,
  listPushSubscriptions,
  listScheduledReminders,
  markAllNotificationsRead,
  markNotificationRead,
  processDueReminders,
  subscribeBrowserPush,
  updateNotificationPreferences,
} from '../services/notificationService';
import { cn } from '../utils/cn';

const CATEGORY_LABELS = {
  interview: 'Interview',
  application: 'Application',
  learning: 'Learning',
  assessment: 'Assessment',
  career_update: 'Career Update',
  system: 'System',
};

const DELIVERY_BADGE = {
  sent: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  failed: 'border-red-200 bg-red-50 text-red-700',
  skipped: 'border-slate-200 bg-slate-100 text-slate-600',
  pending: 'border-amber-200 bg-amber-50 text-amber-800',
};

export function NotificationsPage() {
  const [tab, setTab] = useState('inbox'); // inbox | reminders | logs | settings
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [categoryFilter, setCategoryFilter] = useState('');
  const [unreadOnly, setUnreadOnly] = useState(false);

  const [reminders, setReminders] = useState([]);
  const [logs, setLogs] = useState([]);
  const [prefs, setPrefs] = useState(null);
  const [pushSubs, setPushSubs] = useState([]);

  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');

  // New Reminder Form
  const [remCategory, setRemCategory] = useState('learning');
  const [remType, setRemType] = useState('learning_reminder');
  const [remTitle, setRemTitle] = useState('');
  const [remMessage, setRemMessage] = useState('');
  const [remScheduledFor, setRemScheduledFor] = useState('');
  const [remRecurrence, setRemRecurrence] = useState('none');

  const pushSupported =
    typeof window !== 'undefined' &&
    'Notification' in window &&
    'serviceWorker' in navigator &&
    'PushManager' in window;
  const [permissionState, setPermissionState] = useState(
    typeof window !== 'undefined' && 'Notification' in window
      ? window.Notification.permission
      : 'unsupported'
  );

  const loadAll = useCallback(async () => {
    const [notifRes, remRes, logRes, prefRes, subRes] = await Promise.all([
      listNotifications({ category: categoryFilter || null, unreadOnly }),
      listScheduledReminders().catch(() => ({ data: [] })),
      listDeliveryLogs().catch(() => ({ data: [] })),
      getNotificationPreferences().catch(() => null),
      listPushSubscriptions().catch(() => ({ data: [] })),
    ]);
    setNotifications(notifRes?.data || []);
    setUnreadCount(notifRes?.unread_count || 0);
    setReminders(remRes?.data || []);
    setLogs(logRes?.data || []);
    setPrefs(prefRes);
    setPushSubs(subRes?.data || []);
  }, [categoryFilter, unreadOnly]);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        setIsLoading(true);
        await loadAll();
      } catch (err) {
        if (active) setError(err.message || 'Failed to load notifications.');
      } finally {
        if (active) setIsLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [loadAll]);

  const handleMarkRead = async (id) => {
    setError('');
    try {
      await markNotificationRead(id);
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleMarkAllRead = async () => {
    setError('');
    try {
      await markAllNotificationsRead();
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleDeleteNotification = async (id) => {
    setError('');
    try {
      await deleteNotification(id);
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCreateReminder = async (e) => {
    e.preventDefault();
    setError('');
    setSuccessMsg('');
    try {
      await createScheduledReminder({
        category: remCategory,
        reminder_type: remType,
        title: remTitle.trim(),
        message: remMessage.trim(),
        scheduled_for: new Date(remScheduledFor).toISOString(),
        timezone: prefs?.timezone || 'UTC',
        recurrence_rule: remRecurrence,
        channels: ['in_app', 'email', 'push'],
      });
      setRemTitle('');
      setRemMessage('');
      setRemScheduledFor('');
      setSuccessMsg('Reminder scheduled.');
      await loadAll();
    } catch (err) {
      setError(err.message || 'Failed to schedule reminder.');
    }
  };

  const handleProcessDue = async () => {
    setError('');
    setSuccessMsg('');
    try {
      const res = await processDueReminders();
      setSuccessMsg(
        `Processed ${res?.data?.application_reminders || 0} application reminders and ${res?.data?.scheduled_reminders || 0} scheduled reminders.`
      );
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSavePrefs = async (e) => {
    e.preventDefault();
    if (!prefs) return;
    setError('');
    setSuccessMsg('');
    try {
      const updated = await updateNotificationPreferences(prefs);
      setPrefs(updated);
      setSuccessMsg('Notification preferences saved.');
    } catch (err) {
      setError(err.message || 'Failed to save preferences.');
    }
  };

  const handleSubscribePush = async () => {
    setError('');
    setSuccessMsg('');
    try {
      await subscribeBrowserPush();
      if (typeof window !== 'undefined' && 'Notification' in window) {
        setPermissionState(window.Notification.permission);
      }
      setSuccessMsg('Browser push subscription registered.');
      await loadAll();
    } catch (err) {
      if (typeof window !== 'undefined' && 'Notification' in window) {
        setPermissionState(window.Notification.permission);
      }
      setError(err.message || 'Failed to enable browser push notifications.');
    }
  };

  const handleSendTest = async () => {
    setError('');
    setSuccessMsg('');
    try {
      await dispatchNotification({
        category: 'career_update',
        notification_type: 'career_update',
        title: 'Nexora AI Test Notification',
        message: 'Multi-channel notification delivery check.',
        action_url: '/notifications',
        channels: ['in_app', 'email', 'push'],
      });
      setSuccessMsg('Test notification dispatched. Check Delivery Logs for channel status.');
      await loadAll();
    } catch (err) {
      setError(err.message);
    }
  };

  if (isLoading) {
    return (
      <div className="flex min-h-[50vh] items-center justify-center">
        <LoadingIndicator label="Loading Notification Center..." />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Notification Center & Smart Reminders"
        description="Manage in-app alerts, SMTP email templates, browser Web Push subscriptions, and scheduled reminders."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant={tab === 'inbox' ? 'default' : 'outline'}
              onClick={() => setTab('inbox')}
            >
              <Bell className="mr-1.5 h-4 w-4" />
              Inbox ({unreadCount})
            </Button>
            <Button
              size="sm"
              variant={tab === 'reminders' ? 'default' : 'outline'}
              onClick={() => setTab('reminders')}
            >
              <CalendarClock className="mr-1.5 h-4 w-4" />
              Scheduler
            </Button>
            <Button
              size="sm"
              variant={tab === 'logs' ? 'default' : 'outline'}
              onClick={() => setTab('logs')}
            >
              <History className="mr-1.5 h-4 w-4" />
              Delivery Logs
            </Button>
            <Button
              size="sm"
              variant={tab === 'settings' ? 'default' : 'outline'}
              onClick={() => setTab('settings')}
            >
              <Settings className="mr-1.5 h-4 w-4" />
              Preferences
            </Button>
          </div>
        }
      />

      {error && (
        <Alert variant="destructive">
          <AlertCircle className="h-4 w-4" />
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}
      {successMsg && (
        <Alert>
          <Check className="h-4 w-4 text-teal-600" />
          <AlertDescription>{successMsg}</AlertDescription>
        </Alert>
      )}

      {/* INBOX TAB */}
      {tab === 'inbox' && (
        <Card>
          <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <CardTitle className="text-base">In-App Notifications ({unreadCount} unread)</CardTitle>
            <div className="flex flex-wrap items-center gap-2">
              <Select
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                className="w-40"
              >
                <option value="">All Categories</option>
                {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </Select>
              <Button
                size="sm"
                variant={unreadOnly ? 'default' : 'outline'}
                onClick={() => setUnreadOnly((p) => !p)}
              >
                Unread Only
              </Button>
              <Button size="sm" variant="outline" onClick={handleMarkAllRead} disabled={unreadCount === 0}>
                <CheckCheck className="mr-1.5 h-4 w-4" />
                Mark All Read
              </Button>
              <Button size="sm" variant="outline" onClick={handleSendTest}>
                <Send className="mr-1.5 h-4 w-4" />
                Dispatch Test
              </Button>
            </div>
          </CardHeader>
          <CardContent className="space-y-3">
            {notifications.length === 0 ? (
              <EmptyState
                icon={Bell}
                title="No notifications"
                description="Scheduled reminders and career updates will appear here."
              />
            ) : (
              notifications.map((n) => (
                <div
                  key={n.id}
                  className={cn(
                    'flex flex-col gap-2 rounded-xl border p-4 sm:flex-row sm:items-center sm:justify-between',
                    n.is_read ? 'border-slate-200 bg-white' : 'border-teal-200 bg-teal-50/40'
                  )}
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="outline">{CATEGORY_LABELS[n.category] || n.category}</Badge>
                      {!n.is_read && <Badge className="bg-teal-600 text-white">Unread</Badge>}
                      <span className="text-xs text-slate-400">
                        {new Date(n.created_at).toLocaleString()}
                      </span>
                    </div>
                    <p className="font-semibold text-sm text-slate-900">{n.title}</p>
                    <p className="text-xs text-slate-600">{n.message}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    {!n.is_read && (
                      <Button size="sm" variant="outline" onClick={() => handleMarkRead(n.id)}>
                        Mark Read
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => handleDeleteNotification(n.id)}
                    >
                      <Trash2 className="h-4 w-4 text-red-500" />
                    </Button>
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      )}

      {/* REMINDERS & SCHEDULER TAB */}
      {tab === 'reminders' && (
        <div className="space-y-6">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle className="text-base">Schedule New Reminder</CardTitle>
              <Button size="sm" variant="outline" onClick={handleProcessDue}>
                Process Due Reminders Now
              </Button>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleCreateReminder} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label>Category</Label>
                  <Select value={remCategory} onChange={(e) => setRemCategory(e.target.value)}>
                    <option value="learning">Learning Roadmap</option>
                    <option value="assessment">Assessment</option>
                    <option value="interview">Interview</option>
                    <option value="application">Job Application</option>
                    <option value="career_update">Career Update</option>
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label>Template / Type</Label>
                  <Select value={remType} onChange={(e) => setRemType(e.target.value)}>
                    <option value="learning_reminder">Learning Task Reminder</option>
                    <option value="assessment_reminder">Assessment Reminder</option>
                    <option value="upcoming_interview">Upcoming Interview</option>
                    <option value="interview_reminder">Interview Reminder</option>
                    <option value="recruiter_follow_up">Job Application Follow-up</option>
                    <option value="application_deadline">Application Deadline</option>
                    <option value="career_update">Important Career Update</option>
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label>Title</Label>
                  <Input
                    value={remTitle}
                    onChange={(e) => setRemTitle(e.target.value)}
                    placeholder="e.g., Complete LangGraph Module"
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>Scheduled Date & Time ({prefs?.timezone || 'UTC'})</Label>
                  <Input
                    type="datetime-local"
                    value={remScheduledFor}
                    onChange={(e) => setRemScheduledFor(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5 sm:col-span-2">
                  <Label>Message</Label>
                  <Textarea
                    rows={2}
                    value={remMessage}
                    onChange={(e) => setRemMessage(e.target.value)}
                    placeholder="Details for email, push, and in-app delivery..."
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>Recurrence</Label>
                  <Select value={remRecurrence} onChange={(e) => setRemRecurrence(e.target.value)}>
                    <option value="none">One-time</option>
                    <option value="daily">Daily</option>
                    <option value="weekly">Weekly</option>
                    <option value="monthly">Monthly</option>
                  </Select>
                </div>
                <div className="flex items-end justify-end">
                  <Button type="submit">Schedule Reminder</Button>
                </div>
              </form>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Scheduled Reminders</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2.5">
              {reminders.length === 0 ? (
                <p className="text-sm text-slate-500">No scheduled reminders yet.</p>
              ) : (
                reminders.map((r) => (
                  <div
                    key={r.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 p-3 text-xs"
                  >
                    <div>
                      <p className="font-semibold text-slate-900">{r.title}</p>
                      <p className="text-slate-500">
                        {new Date(r.scheduled_for).toLocaleString()} ({r.timezone}) · {r.recurrence_rule}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge variant="outline">{r.status}</Badge>
                      {r.status === 'scheduled' && (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => cancelScheduledReminder(r.id).then(loadAll)}
                        >
                          Cancel
                        </Button>
                      )}
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {/* DELIVERY LOGS TAB */}
      {tab === 'logs' && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Multi-Channel Delivery Audit Logs</CardTitle>
          </CardHeader>
          <CardContent className="overflow-x-auto p-0">
            {logs.length === 0 ? (
              <p className="p-6 text-sm text-slate-500">No delivery attempts recorded yet.</p>
            ) : (
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 bg-slate-50 uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Channel</th>
                    <th className="px-4 py-3">Type</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Retries</th>
                    <th className="px-4 py-3">Attempted</th>
                    <th className="px-4 py-3">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {logs.map((l) => (
                    <tr key={l.id}>
                      <td className="px-4 py-2.5 font-medium uppercase">{l.channel}</td>
                      <td className="px-4 py-2.5">{l.notification_type}</td>
                      <td className="px-4 py-2.5">
                        <Badge className={DELIVERY_BADGE[l.status] || ''}>{l.status}</Badge>
                      </td>
                      <td className="px-4 py-2.5">{l.retry_count}</td>
                      <td className="px-4 py-2.5 text-slate-500">
                        {new Date(l.attempted_at).toLocaleString()}
                      </td>
                      <td className="px-4 py-2.5 text-slate-500">{l.failure_reason || 'OK'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </CardContent>
        </Card>
      )}

      {/* PREFERENCES & PUSH TAB */}
      {tab === 'settings' && prefs && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Mail className="h-4 w-4 text-teal-600" />
                Channel & Reminder Preferences
              </CardTitle>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleSavePrefs} className="space-y-4 text-sm">
                <div className="space-y-2">
                  {[
                    ['in_app_enabled', 'Enable In-App Notifications'],
                    ['email_enabled', 'Enable Email Notifications (SMTP)'],
                    ['push_enabled', 'Enable Browser Push Notifications'],
                    ['interview_reminders_enabled', 'Interview Reminders'],
                    ['application_reminders_enabled', 'Job Application Reminders'],
                    ['learning_reminders_enabled', 'Learning Roadmap Reminders'],
                    ['assessment_reminders_enabled', 'Skill Assessment Reminders'],
                    ['career_updates_enabled', 'Important Career Updates'],
                  ].map(([key, label]) => (
                    <label key={key} className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2">
                      <span>{label}</span>
                      <input
                        type="checkbox"
                        checked={Boolean(prefs[key])}
                        onChange={(e) => setPrefs({ ...prefs, [key]: e.target.checked })}
                      />
                    </label>
                  ))}
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="space-y-1">
                    <Label>Frequency</Label>
                    <Select
                      value={prefs.reminder_frequency}
                      onChange={(e) => setPrefs({ ...prefs, reminder_frequency: e.target.value })}
                    >
                      <option value="immediate">Immediate</option>
                      <option value="daily_digest">Daily Digest</option>
                      <option value="weekly_digest">Weekly Digest</option>
                    </Select>
                  </div>
                  <div className="space-y-1">
                    <Label>Preferred Time (HH:MM)</Label>
                    <Input
                      type="time"
                      value={prefs.preferred_notification_time}
                      onChange={(e) =>
                        setPrefs({ ...prefs, preferred_notification_time: e.target.value })
                      }
                    />
                  </div>
                  <div className="space-y-1">
                    <Label>Timezone (IANA)</Label>
                    <Input
                      value={prefs.timezone}
                      onChange={(e) => setPrefs({ ...prefs, timezone: e.target.value })}
                      placeholder="UTC, Asia/Kolkata, America/New_York"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label>Notification Email Override</Label>
                    <Input
                      type="email"
                      value={prefs.override_email || ''}
                      onChange={(e) => setPrefs({ ...prefs, override_email: e.target.value })}
                      placeholder="you@example.com"
                    />
                  </div>
                </div>

                <Button type="submit">Save Preferences</Button>
              </form>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Smartphone className="h-4 w-4 text-teal-600" />
                Browser Web Push Subscriptions
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4 text-sm">
              {!pushSupported ? (
                <Alert>
                  <BellOff className="h-4 w-4" />
                  <AlertDescription>
                    Browser Push API / Service Worker is not supported in this browser. In-app and email notifications remain available.
                  </AlertDescription>
                </Alert>
              ) : (
                <div className="space-y-3">
                  <div className="flex items-center justify-between rounded-lg bg-slate-50 p-3 text-xs">
                    <span>Permission Status: <strong className="uppercase">{permissionState}</strong></span>
                    <Button size="sm" onClick={handleSubscribePush}>
                      Enable Browser Push
                    </Button>
                  </div>
                  {permissionState === 'denied' && (
                    <Alert variant="warning">
                      <AlertDescription>
                        Notification permission is denied in browser settings. Allow notifications for this site to receive push alerts.
                      </AlertDescription>
                    </Alert>
                  )}
                </div>
              )}

              <div className="space-y-2">
                <p className="text-xs font-semibold uppercase text-slate-500">
                  Registered Devices ({pushSubs.length})
                </p>
                {pushSubs.map((s) => (
                  <div
                    key={s.id}
                    className="flex items-center justify-between rounded-lg border border-slate-200 p-2.5 text-xs"
                  >
                    <span className="truncate max-w-[240px]">{s.endpoint}</span>
                    <div className="flex items-center gap-2">
                      <Badge variant="outline">{s.is_active ? 'Active' : 'Expired'}</Badge>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => deletePushSubscription(s.id).then(loadAll)}
                      >
                        <Trash2 className="h-3.5 w-3.5 text-red-500" />
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
