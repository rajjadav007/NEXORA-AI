import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  Award,
  BarChart3,
  Calendar as CalendarIcon,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock,
  Compass,
  Flame,
  Lightbulb,
  ListChecks,
  PencilLine,
  Plus,
  RefreshCw,
  Sparkles,
  Target,
  TrendingDown,
  TrendingUp,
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
  LoadingIndicator,
  Select,
  Textarea,
} from '../components/ui';
import {
  getLearningCalendar,
  getLearningDashboard,
  logStudySession,
  updateTaskProgress,
  upsertLearningGoals,
} from '../services/learningProgressService';
import { cn } from '../utils/cn';

const STATUS_BADGE = {
  completed: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  in_progress: 'border-amber-200 bg-amber-50 text-amber-800',
  pending: 'border-slate-200 bg-slate-100 text-slate-700',
};

const STATUS_LABEL = {
  completed: 'Completed',
  in_progress: 'In Progress',
  pending: 'Pending',
};

const ROADMAP_STATUS_BADGE = {
  completed: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  in_progress: 'border-teal-200 bg-teal-50 text-teal-800',
  not_started: 'border-slate-200 bg-slate-100 text-slate-700',
  archived: 'border-slate-200 bg-slate-100 text-slate-600',
};

const ROADMAP_STATUS_LABEL = {
  completed: 'Completed',
  in_progress: 'In Progress',
  not_started: 'Not Started',
  archived: 'Archived',
};

const INTENSITY_CLASS = {
  0: 'border-slate-200 bg-slate-50 text-slate-500',
  1: 'border-teal-200 bg-teal-50 text-teal-800',
  2: 'border-teal-300 bg-teal-100 text-teal-900',
  3: 'border-teal-500 bg-teal-400 text-white',
  4: 'border-teal-700 bg-teal-600 text-white',
};

const MONTH_NAMES = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];

function formatDateInput(isoVal) {
  if (!isoVal) return '';
  return String(isoVal).slice(0, 10);
}

export function LearningProgressPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialRoadmapId = searchParams.get('roadmapId') || '';

  const now = useMemo(() => new Date(), []);
  const [selectedRoadmapId, setSelectedRoadmapId] = useState(initialRoadmapId);
  const [calYear, setCalYear] = useState(now.getUTCFullYear());
  const [calMonth, setCalMonth] = useState(now.getUTCMonth() + 1);

  const [dashboard, setDashboard] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [isLoadingAi, setIsLoadingAi] = useState(false);
  const [error, setError] = useState('');
  const [actionMsg, setActionMsg] = useState('');

  // Filters & active UI selections
  const [chartMode, setChartMode] = useState('weekly'); // weekly | monthly | daily
  const [taskStatusFilter, setTaskStatusFilter] = useState('all');
  const [taskWeekFilter, setTaskWeekFilter] = useState('all');
  const [selectedCalDay, setSelectedCalDay] = useState(null);

  // Task progress editor state
  const [editingTaskId, setEditingTaskId] = useState(null);
  const [taskDraft, setTaskDraft] = useState({
    status: 'pending',
    progressPercentage: '0',
    actualHours: '0',
    addStudyHours: '',
    studyDate: now.toISOString().slice(0, 10),
    completedDate: '',
    notes: '',
  });
  const [savingTaskId, setSavingTaskId] = useState(null);

  // Goals editor state
  const [showGoalEditor, setShowGoalEditor] = useState(false);
  const [goalDraft, setGoalDraft] = useState({
    dailyStudyTargetHours: '2',
    weeklyStudyTargetHours: '10',
    weeklyTasksTarget: '5',
    activeDaysPerWeekTarget: '5',
    targetCompletionDate: '',
  });
  const [savingGoal, setSavingGoal] = useState(false);

  const syncGoalDraft = useCallback((goal) => {
    if (!goal) return;
    setGoalDraft({
      dailyStudyTargetHours: String(goal.daily_study_target_hours ?? 2),
      weeklyStudyTargetHours: String(goal.weekly_study_target_hours ?? 10),
      weeklyTasksTarget: String(goal.weekly_tasks_target ?? 5),
      activeDaysPerWeekTarget: String(goal.active_days_per_week_target ?? 5),
      targetCompletionDate: goal.target_completion_date || '',
    });
  }, []);

  const loadDashboard = useCallback(
    async ({ roadmapId = selectedRoadmapId, year = calYear, month = calMonth, useAi = false, background = false } = {}) => {
      if (useAi) setIsLoadingAi(true);
      else if (background) setIsRefreshing(true);
      else setIsLoading(true);
      setError('');

      try {
        const res = await getLearningDashboard({
          roadmapId: roadmapId || null,
          year,
          month,
          useAi,
        });
        const data = res.data;
        setDashboard(data);
        if (data?.roadmap_summary?.id && !roadmapId) {
          setSelectedRoadmapId(data.roadmap_summary.id);
        }
        syncGoalDraft(data?.goals?.goal);
        const days = data?.activity_calendar?.days || [];
        const activeOrToday =
          days.find((d) => d.is_active) || days[days.length - 1] || null;
        setSelectedCalDay(activeOrToday);
      } catch (err) {
        setError(err.message || 'Failed to load learning progress analytics.');
      } finally {
        setIsLoading(false);
        setIsRefreshing(false);
        setIsLoadingAi(false);
      }
    },
    [selectedRoadmapId, calYear, calMonth, syncGoalDraft]
  );

  useEffect(() => {
    loadDashboard({ roadmapId: initialRoadmapId || '', year: calYear, month: calMonth });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function handleSelectRoadmap(nextId) {
    setSelectedRoadmapId(nextId);
    if (nextId) setSearchParams({ roadmapId: nextId });
    else setSearchParams({});
    setTaskWeekFilter('all');
    setEditingTaskId(null);
    loadDashboard({ roadmapId: nextId, year: calYear, month: calMonth, background: true });
  }

  async function handleCalendarMonthShift(delta) {
    let nextMonth = calMonth + delta;
    let nextYear = calYear;
    if (nextMonth < 1) {
      nextMonth = 12;
      nextYear -= 1;
    } else if (nextMonth > 12) {
      nextMonth = 1;
      nextYear += 1;
    }
    setCalYear(nextYear);
    setCalMonth(nextMonth);
    try {
      const res = await getLearningCalendar({
        roadmapId: selectedRoadmapId || dashboard?.roadmap_summary?.id || null,
        year: nextYear,
        month: nextMonth,
      });
      setDashboard((prev) => (prev ? { ...prev, activity_calendar: res.data } : prev));
      const days = res.data?.days || [];
      setSelectedCalDay(days.find((d) => d.is_active) || days[0] || null);
    } catch (err) {
      setError(err.message || 'Failed to load calendar month.');
    }
  }

  function openTaskEditor(task) {
    setEditingTaskId(task.id);
    setTaskDraft({
      status: task.status,
      progressPercentage: String(task.progress_percentage ?? 0),
      actualHours: String(task.actual_hours ?? 0),
      addStudyHours: '',
      studyDate: new Date().toISOString().slice(0, 10),
      completedDate: formatDateInput(task.completed_at),
      notes: task.notes || '',
    });
  }

  async function handleSaveTaskEditor(taskId) {
    setSavingTaskId(taskId);
    setError('');
    setActionMsg('');
    try {
      const payload = {
        status: taskDraft.status,
        progressPercentage: Number(taskDraft.progressPercentage) || 0,
        notes: taskDraft.notes,
      };
      if (taskDraft.addStudyHours && Number(taskDraft.addStudyHours) > 0) {
        payload.addStudyHours = Number(taskDraft.addStudyHours);
        payload.studyDate = taskDraft.studyDate;
      } else {
        payload.actualHours = Number(taskDraft.actualHours) || 0;
        payload.studyDate = taskDraft.studyDate;
      }
      if (taskDraft.status === 'completed' && taskDraft.completedDate) {
        payload.completedAt = `${taskDraft.completedDate}T12:00:00Z`;
      }

      await updateTaskProgress(taskId, payload);
      setEditingTaskId(null);
      setActionMsg('Task progress saved.');
      await loadDashboard({
        roadmapId: selectedRoadmapId || dashboard?.roadmap_summary?.id || '',
        year: calYear,
        month: calMonth,
        background: true,
      });
    } catch (err) {
      setError(err.message || 'Failed to update task progress.');
    } finally {
      setSavingTaskId(null);
    }
  }

  async function handleQuickStatus(task, nextStatus) {
    setSavingTaskId(task.id);
    setError('');
    setActionMsg('');
    try {
      await updateTaskProgress(task.id, { status: nextStatus });
      setActionMsg(`Marked "${task.title}" as ${STATUS_LABEL[nextStatus]}.`);
      await loadDashboard({
        roadmapId: selectedRoadmapId || dashboard?.roadmap_summary?.id || '',
        year: calYear,
        month: calMonth,
        background: true,
      });
    } catch (err) {
      setError(err.message || 'Failed to update task status.');
    } finally {
      setSavingTaskId(null);
    }
  }

  async function handleQuickLogHour(task, hours) {
    setSavingTaskId(task.id);
    setError('');
    setActionMsg('');
    try {
      await logStudySession({
        roadmapItemId: task.id,
        studyHours: hours,
        studyDate: new Date().toISOString().slice(0, 10),
      });
      setActionMsg(`Logged +${hours}h study time for "${task.title}".`);
      await loadDashboard({
        roadmapId: selectedRoadmapId || dashboard?.roadmap_summary?.id || '',
        year: calYear,
        month: calMonth,
        background: true,
      });
    } catch (err) {
      setError(err.message || 'Failed to log study time.');
    } finally {
      setSavingTaskId(null);
    }
  }

  async function handleSaveGoals(e) {
    e.preventDefault();
    setSavingGoal(true);
    setError('');
    setActionMsg('');
    try {
      await upsertLearningGoals({
        roadmapId: selectedRoadmapId || dashboard?.roadmap_summary?.id || null,
        dailyStudyTargetHours: Number(goalDraft.dailyStudyTargetHours),
        weeklyStudyTargetHours: Number(goalDraft.weeklyStudyTargetHours),
        weeklyTasksTarget: parseInt(goalDraft.weeklyTasksTarget, 10),
        activeDaysPerWeekTarget: parseInt(goalDraft.activeDaysPerWeekTarget, 10),
        targetCompletionDate: goalDraft.targetCompletionDate || null,
      });
      setShowGoalEditor(false);
      setActionMsg('Learning goals updated.');
      await loadDashboard({
        roadmapId: selectedRoadmapId || dashboard?.roadmap_summary?.id || '',
        year: calYear,
        month: calMonth,
        background: true,
      });
    } catch (err) {
      setError(err.message || 'Failed to save learning goals.');
    } finally {
      setSavingGoal(false);
    }
  }

  const analytics = dashboard?.analytics || {};
  const calendar = dashboard?.activity_calendar || {};
  const insights = dashboard?.insights || {};
  const goalData = dashboard?.goals || {};
  const goal = goalData.goal || {};
  const goalProgress = goalData.progress || {};
  const tasks = dashboard?.tasks || [];
  const roadmapSummary = dashboard?.roadmap_summary;
  const availableRoadmaps = dashboard?.available_roadmaps || [];

  const filteredTasks = useMemo(() => {
    return tasks.filter((t) => {
      if (taskStatusFilter !== 'all' && t.status !== taskStatusFilter) return false;
      if (taskWeekFilter !== 'all' && String(t.week_number) !== taskWeekFilter) return false;
      return true;
    });
  }, [tasks, taskStatusFilter, taskWeekFilter]);

  const pendingTasks = useMemo(
    () => tasks.filter((t) => t.status !== 'completed'),
    [tasks]
  );

  const activeChartSeries = useMemo(() => {
    if (chartMode === 'daily') {
      return (analytics.daily_learning_time || []).map((d) => ({
        key: d.date,
        label: d.date.slice(5),
        hours: d.hours,
        tasks: d.completed_tasks,
      }));
    }
    if (chartMode === 'monthly') {
      return (analytics.monthly_learning_activity || []).map((m) => ({
        key: m.month,
        label: m.label,
        hours: m.hours,
        tasks: m.completed_tasks,
        sub: `${m.active_days}d active`,
      }));
    }
    return (analytics.weekly_learning_time || []).map((w) => ({
      key: w.week_start,
      label: w.week_label,
      hours: w.hours,
      tasks: w.completed_tasks,
      sub: `${w.active_days}d active`,
    }));
  }, [chartMode, analytics]);

  const maxChartHours = useMemo(
    () => Math.max(1, ...activeChartSeries.map((p) => p.hours || 0)),
    [activeChartSeries]
  );

  const firstWeekdayOffset = useMemo(() => {
    const first = new Date(Date.UTC(calYear, calMonth - 1, 1));
    const day = first.getUTCDay(); // 0=Sun..6=Sat -> Mon-first offset
    return (day + 6) % 7;
  }, [calYear, calMonth]);

  if (isLoading) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Learning Progress & Performance Analytics"
          description="Track roadmap task completion, daily study duration, skill mastery, activity streaks, and learning goals."
          badge="Feature #42"
        />
        <Card>
          <CardContent className="py-12">
            <LoadingIndicator label="Loading learning analytics, activity calendar, and progress records..." />
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Learning Progress & Performance Analytics"
        description="Real-time roadmap progress tracking, study duration analytics, activity heatmap, insights, and goal targets."
        badge="Feature #42"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isRefreshing}
              onClick={() => loadDashboard({ background: true })}
              className="gap-1.5"
            >
              <RefreshCw className={cn('h-3.5 w-3.5', isRefreshing && 'animate-spin')} />
              Refresh
            </Button>
            <Link to="/career">
              <Button type="button" variant="outline" size="sm" className="gap-1.5">
                <Compass className="h-3.5 w-3.5 text-teal-600" />
                Career Roadmap
              </Button>
            </Link>
            <Link to={selectedRoadmapId ? `/learning-assistant?roadmapId=${selectedRoadmapId}` : '/learning-assistant'}>
              <Button type="button" variant="outline" size="sm" className="gap-1.5">
                <Sparkles className="h-3.5 w-3.5 text-teal-600" />
                Ask AI Tutor
              </Button>
            </Link>
          </div>
        }
      />

      {error && (
        <Alert variant="destructive">
          <AlertCircle className="h-4 w-4" />
          <AlertDescription className="flex items-center justify-between gap-4">
            <span>{error}</span>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => loadDashboard({ background: false })}
            >
              Retry
            </Button>
          </AlertDescription>
        </Alert>
      )}

      {actionMsg && (
        <Alert className="border-emerald-200 bg-emerald-50 text-emerald-900">
          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          <AlertDescription>{actionMsg}</AlertDescription>
        </Alert>
      )}

      {/* Empty state for new users without a roadmap */}
      {!dashboard?.has_roadmap ? (
        <EmptyState
          icon={BarChart3}
          title="No Learning Roadmap Found Yet"
          description="Generate a personalized career roadmap in Feature #41 first. Your weekly tasks, study hours, skill progress charts, and activity calendar will automatically populate here."
          action={
            <Link to="/career">
              <Button className="gap-2">
                <Compass className="h-4 w-4" />
                Generate Career Roadmap
              </Button>
            </Link>
          }
        />
      ) : (
        <div className="space-y-6">
          {/* Active Roadmap Selector & Status Header */}
          <Card>
            <CardContent className="pt-5">
              <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-base font-bold text-slate-900">
                      {roadmapSummary?.title}
                    </h2>
                    <Badge
                      variant="outline"
                      className={ROADMAP_STATUS_BADGE[analytics.roadmap_completion_status] || ''}
                    >
                      {ROADMAP_STATUS_LABEL[analytics.roadmap_completion_status] || 'Active'}
                    </Badge>
                  </div>
                  <p className="text-xs text-slate-500">
                    Goal: <span className="font-medium text-slate-700">{roadmapSummary?.career_goal}</span> ·{' '}
                    {roadmapSummary?.total_duration_weeks} weeks · Planned pace{' '}
                    {roadmapSummary?.daily_hours}h/day ({roadmapSummary?.estimated_total_hours}h est.)
                  </p>
                </div>

                {availableRoadmaps.length > 0 && (
                  <div className="flex flex-wrap items-center gap-2">
                    <label htmlFor="lp-roadmap-select" className="text-xs font-medium text-slate-600">
                      Active Roadmap:
                    </label>
                    <Select
                      id="lp-roadmap-select"
                      value={selectedRoadmapId || roadmapSummary?.id || ''}
                      onChange={(e) => handleSelectRoadmap(e.target.value)}
                      className="min-w-[230px]"
                    >
                      {availableRoadmaps.map((rm) => (
                        <option key={rm.id} value={rm.id}>
                          {rm.title} ({rm.completion_percentage}%)
                        </option>
                      ))}
                    </Select>
                  </div>
                )}
              </div>
            </CardContent>
          </Card>

          {/* Top 4 KPI Summary Cards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <CardContent className="pt-5 space-y-2.5">
                <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
                  <span>Overall Completion</span>
                  <Target className="h-4 w-4 text-teal-600" />
                </div>
                <div className="flex items-baseline gap-2">
                  <span className="text-3xl font-extrabold text-slate-900">
                    {Number(analytics.overall_completion_percentage || 0).toFixed(1)}%
                  </span>
                  <span className="text-xs text-slate-500">
                    ({analytics.completed_tasks}/{analytics.total_tasks} tasks)
                  </span>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                  <div
                    className="h-full rounded-full bg-teal-600 transition-all"
                    style={{
                      width: `${Math.min(100, Math.max(0, Number(analytics.overall_completion_percentage || 0)))}%`,
                    }}
                  />
                </div>
                <p className="text-[11px] text-slate-500">
                  Weighted task progress: {Number(analytics.weighted_completion_percentage || 0).toFixed(1)}%
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="pt-5 space-y-2.5">
                <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
                  <span>Task Status Breakdown</span>
                  <ListChecks className="h-4 w-4 text-emerald-600" />
                </div>
                <div className="grid grid-cols-3 gap-2 text-center">
                  <div className="rounded-md bg-emerald-50 py-1.5">
                    <span className="block text-lg font-bold text-emerald-700">
                      {analytics.completed_tasks || 0}
                    </span>
                    <span className="text-[10px] font-medium text-emerald-800">Completed</span>
                  </div>
                  <div className="rounded-md bg-amber-50 py-1.5">
                    <span className="block text-lg font-bold text-amber-700">
                      {analytics.in_progress_tasks || 0}
                    </span>
                    <span className="text-[10px] font-medium text-amber-800">In Progress</span>
                  </div>
                  <div className="rounded-md bg-slate-100 py-1.5">
                    <span className="block text-lg font-bold text-slate-700">
                      {analytics.pending_tasks || 0}
                    </span>
                    <span className="text-[10px] font-medium text-slate-600">Pending</span>
                  </div>
                </div>
                <p className="text-[11px] text-slate-500">
                  Total roadmap items tracked: {analytics.total_tasks || 0}
                </p>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="pt-5 space-y-2.5">
                <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
                  <span>Total Learning Hours</span>
                  <Clock className="h-4 w-4 text-sky-600" />
                </div>
                <div className="flex items-baseline gap-2">
                  <span className="text-3xl font-extrabold text-slate-900">
                    {Number(analytics.total_learning_hours || 0).toFixed(1)}h
                  </span>
                  <span className="text-xs text-slate-500">
                    / {Number(analytics.estimated_total_hours || 0).toFixed(1)}h est.
                  </span>
                </div>
                <div className="flex items-center justify-between text-[11px] text-slate-600">
                  <span>Today: {Number(analytics.today_learning_hours || 0).toFixed(1)}h</span>
                  <span>Week: {Number(analytics.current_week_learning_hours || 0).toFixed(1)}h</span>
                  <span>Month: {Number(analytics.current_month_learning_hours || 0).toFixed(1)}h</span>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="pt-5 space-y-2.5">
                <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
                  <span>Learning Consistency</span>
                  <Flame className="h-4 w-4 text-amber-600" />
                </div>
                <div className="flex items-baseline gap-2">
                  <span className="text-3xl font-extrabold text-slate-900">
                    {calendar.current_streak_days || 0}d
                  </span>
                  <span className="text-xs text-slate-500">
                    streak (best {calendar.longest_streak_days || 0}d)
                  </span>
                </div>
                <div className="flex items-center justify-between text-[11px] text-slate-600">
                  <span>Active days: {calendar.total_active_days || 0}</span>
                  <Badge variant="outline" className="text-[10px]">
                    {insights.learning_consistency?.rating || 'Just Started'}
                  </Badge>
                </div>
              </CardContent>
            </Card>
          </div>

          {/* Goal Tracking & Progress Against Targets */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="flex flex-wrap items-center justify-between gap-2 text-base">
                <span className="flex items-center gap-2">
                  <Award className="h-4 w-4 text-teal-600" />
                  Daily &amp; Weekly Learning Goals
                </span>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => setShowGoalEditor((v) => !v)}
                >
                  {showGoalEditor ? 'Close Goal Editor' : 'Set / Update Goals'}
                </Button>
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              {showGoalEditor && (
                <form
                  onSubmit={handleSaveGoals}
                  className="grid grid-cols-1 gap-3 rounded-lg border border-teal-200 bg-teal-50/40 p-4 sm:grid-cols-2 lg:grid-cols-5 items-end"
                >
                  <div className="space-y-1">
                    <label htmlFor="goal-daily-hours" className="text-xs font-medium text-slate-700">
                      Daily Target (hrs)
                    </label>
                    <Input
                      id="goal-daily-hours"
                      type="number"
                      min="0.25"
                      max="16"
                      step="0.25"
                      value={goalDraft.dailyStudyTargetHours}
                      onChange={(e) =>
                        setGoalDraft((g) => ({ ...g, dailyStudyTargetHours: e.target.value }))
                      }
                      required
                    />
                  </div>
                  <div className="space-y-1">
                    <label htmlFor="goal-weekly-hours" className="text-xs font-medium text-slate-700">
                      Weekly Target (hrs)
                    </label>
                    <Input
                      id="goal-weekly-hours"
                      type="number"
                      min="0.5"
                      max="100"
                      step="0.5"
                      value={goalDraft.weeklyStudyTargetHours}
                      onChange={(e) =>
                        setGoalDraft((g) => ({ ...g, weeklyStudyTargetHours: e.target.value }))
                      }
                      required
                    />
                  </div>
                  <div className="space-y-1">
                    <label htmlFor="goal-weekly-tasks" className="text-xs font-medium text-slate-700">
                      Weekly Tasks Target
                    </label>
                    <Input
                      id="goal-weekly-tasks"
                      type="number"
                      min="1"
                      max="100"
                      step="1"
                      value={goalDraft.weeklyTasksTarget}
                      onChange={(e) =>
                        setGoalDraft((g) => ({ ...g, weeklyTasksTarget: e.target.value }))
                      }
                      required
                    />
                  </div>
                  <div className="space-y-1">
                    <label htmlFor="goal-active-days" className="text-xs font-medium text-slate-700">
                      Active Days / Week
                    </label>
                    <Input
                      id="goal-active-days"
                      type="number"
                      min="1"
                      max="7"
                      step="1"
                      value={goalDraft.activeDaysPerWeekTarget}
                      onChange={(e) =>
                        setGoalDraft((g) => ({ ...g, activeDaysPerWeekTarget: e.target.value }))
                      }
                      required
                    />
                  </div>
                  <Button type="submit" disabled={savingGoal} className="w-full">
                    {savingGoal ? 'Saving...' : 'Save Goals'}
                  </Button>
                </form>
              )}

              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5 space-y-2">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-slate-700">Daily Study Target</span>
                    <Badge
                      variant="outline"
                      className={
                        goalProgress.daily_goal_met
                          ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                          : 'border-slate-200 bg-white text-slate-600'
                      }
                    >
                      {goalProgress.daily_goal_met ? 'Goal Met' : `${goalProgress.daily_progress_pct || 0}%`}
                    </Badge>
                  </div>
                  <div className="text-sm font-bold text-slate-900">
                    {goalProgress.daily_hours_logged || 0}h / {goal.daily_study_target_hours || 2}h today
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
                    <div
                      className="h-full rounded-full bg-teal-600 transition-all"
                      style={{ width: `${Math.min(100, goalProgress.daily_progress_pct || 0)}%` }}
                    />
                  </div>
                </div>

                <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5 space-y-2">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-slate-700">Weekly Study Hours</span>
                    <Badge variant="outline">{goalProgress.weekly_hours_pct || 0}%</Badge>
                  </div>
                  <div className="text-sm font-bold text-slate-900">
                    {goalProgress.weekly_hours_logged || 0}h / {goal.weekly_study_target_hours || 10}h this week
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
                    <div
                      className="h-full rounded-full bg-sky-600 transition-all"
                      style={{ width: `${Math.min(100, goalProgress.weekly_hours_pct || 0)}%` }}
                    />
                  </div>
                </div>

                <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3.5 space-y-2">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-slate-700">Weekly Tasks &amp; Active Days</span>
                    <Badge
                      variant="outline"
                      className={
                        goalProgress.weekly_goal_met
                          ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                          : ''
                      }
                    >
                      {goalProgress.weekly_goal_met ? 'Weekly Goal Met' : `${goalProgress.weekly_tasks_pct || 0}%`}
                    </Badge>
                  </div>
                  <div className="text-sm font-bold text-slate-900">
                    {goalProgress.weekly_tasks_completed || 0}/{goal.weekly_tasks_target || 5} tasks ·{' '}
                    {goalProgress.weekly_active_days || 0}/{goal.active_days_per_week_target || 5} active days
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
                    <div
                      className="h-full rounded-full bg-emerald-600 transition-all"
                      style={{ width: `${Math.min(100, goalProgress.weekly_tasks_pct || 0)}%` }}
                    />
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Charts Row: Skill Progress + Weekly/Monthly/Daily Study Charts */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Skill Progress Chart & Learning Objectives */}
            <Card className="lg:col-span-6">
              <CardHeader className="pb-3">
                <CardTitle className="flex items-center justify-between text-base">
                  <span className="flex items-center gap-2">
                    <TrendingUp className="h-4 w-4 text-teal-600" />
                    Skill-Wise Progress &amp; Objectives
                  </span>
                  <Badge variant="outline">
                    {(analytics.skill_progress || []).length} skills
                  </Badge>
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                {(analytics.skill_progress || []).length === 0 ? (
                  <p className="text-xs text-slate-500">No skill breakdown available for this roadmap.</p>
                ) : (
                  (analytics.skill_progress || []).map((sk) => (
                    <div key={sk.skill_name} className="space-y-1.5 rounded-lg border border-slate-100 bg-slate-50/50 p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-slate-900">{sk.skill_name}</span>
                          <Badge variant="outline" className="text-[10px]">
                            {sk.priority}
                          </Badge>
                        </div>
                        <span className="font-semibold text-teal-700">
                          {sk.completion_percentage}% ({sk.completed_tasks}/{sk.total_tasks}) ·{' '}
                          {sk.actual_hours}h / {sk.estimated_hours}h
                        </span>
                      </div>
                      <div className="h-2 w-full overflow-hidden rounded-full bg-slate-200">
                        <div
                          className="h-full rounded-full bg-teal-600 transition-all"
                          style={{ width: `${Math.min(100, sk.completion_percentage)}%` }}
                        />
                      </div>
                      {sk.learning_objectives?.length > 0 && (
                        <p className="text-[11px] text-slate-500 line-clamp-2">
                          Objective: {sk.learning_objectives[0]}
                        </p>
                      )}
                    </div>
                  ))
                )}
              </CardContent>
            </Card>

            {/* Weekly / Monthly / Daily Learning Activity Chart */}
            <Card className="lg:col-span-6">
              <CardHeader className="pb-3">
                <CardTitle className="flex flex-wrap items-center justify-between gap-2 text-base">
                  <span className="flex items-center gap-2">
                    <BarChart3 className="h-4 w-4 text-teal-600" />
                    Study Duration &amp; Task Trends
                  </span>
                  <div className="flex gap-1">
                    {['daily', 'weekly', 'monthly'].map((mode) => (
                      <button
                        key={mode}
                        type="button"
                        onClick={() => setChartMode(mode)}
                        className={cn(
                          'rounded-md px-2.5 py-1 text-xs font-medium capitalize transition',
                          chartMode === mode
                            ? 'bg-teal-600 text-white'
                            : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                        )}
                      >
                        {mode}
                      </button>
                    ))}
                  </div>
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="flex h-48 items-end gap-2 border-b border-slate-200 pb-2 pt-4">
                  {activeChartSeries.map((pt) => {
                    const heightPct = pt.hours > 0 ? Math.max(8, Math.round((pt.hours / maxChartHours) * 100)) : 2;
                    return (
                      <div
                        key={pt.key}
                        className="group flex flex-1 flex-col items-center justify-end gap-1 h-full"
                        title={`${pt.label}: ${pt.hours}h studied, ${pt.tasks} tasks completed`}
                      >
                        <span className="text-[10px] font-semibold text-slate-600">
                          {pt.hours > 0 ? `${pt.hours}h` : ''}
                        </span>
                        <div className="flex w-full max-w-[34px] flex-1 items-end">
                          <div
                            className={cn(
                              'w-full rounded-t-md transition-all',
                              pt.hours > 0 ? 'bg-teal-600 group-hover:bg-teal-700' : 'bg-slate-100'
                            )}
                            style={{ height: `${heightPct}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
                <div className="flex gap-2 text-center">
                  {activeChartSeries.map((pt) => (
                    <div key={`${pt.key}-lbl`} className="flex-1 min-w-0">
                      <span className="block truncate text-[10px] font-medium text-slate-600">
                        {pt.label}
                      </span>
                      <span className="block text-[9px] text-slate-400">
                        {pt.tasks} done
                      </span>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>

          {/* Learning Activity Calendar + Roadmap Completion Timeline */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Learning Activity Calendar */}
            <Card className="lg:col-span-7">
              <CardHeader className="pb-3">
                <CardTitle className="flex flex-wrap items-center justify-between gap-2 text-base">
                  <span className="flex items-center gap-2">
                    <CalendarIcon className="h-4 w-4 text-teal-600" />
                    Learning Activity Calendar
                  </span>
                  <div className="flex items-center gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => handleCalendarMonthShift(-1)}
                      aria-label="Previous month"
                      className="h-7 w-7 p-0"
                    >
                      <ChevronLeft className="h-4 w-4" />
                    </Button>
                    <span className="min-w-[120px] text-center text-xs font-semibold text-slate-700">
                      {MONTH_NAMES[calMonth - 1]} {calYear}
                    </span>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => handleCalendarMonthShift(1)}
                      aria-label="Next month"
                      className="h-7 w-7 p-0"
                    >
                      <ChevronRight className="h-4 w-4" />
                    </Button>
                  </div>
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
                  <span>
                    Active days this month: <strong>{calendar.active_learning_days || 0}</strong>
                  </span>
                  <div className="flex items-center gap-1.5 text-[11px]">
                    <span>Less</span>
                    {[0, 1, 2, 3, 4].map((lvl) => (
                      <span
                        key={lvl}
                        className={cn('inline-block h-3 w-3 rounded-sm border', INTENSITY_CLASS[lvl])}
                      />
                    ))}
                    <span>More</span>
                  </div>
                </div>

                <div className="grid grid-cols-7 gap-1.5 text-center text-[11px] font-semibold text-slate-400">
                  {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((d) => (
                    <div key={d}>{d}</div>
                  ))}
                </div>

                <div className="grid grid-cols-7 gap-1.5">
                  {Array.from({ length: firstWeekdayOffset }).map((_, idx) => (
                    <div key={`pad-${idx}`} className="h-12 rounded-md bg-slate-50/40" />
                  ))}
                  {(calendar.days || []).map((day) => {
                    const isSelected = selectedCalDay?.date === day.date;
                    return (
                      <button
                        key={day.date}
                        type="button"
                        onClick={() => setSelectedCalDay(day)}
                        className={cn(
                          'flex h-12 flex-col items-center justify-center rounded-md border text-xs transition',
                          INTENSITY_CLASS[day.intensity] || INTENSITY_CLASS[0],
                          isSelected && 'ring-2 ring-slate-900 ring-offset-1'
                        )}
                      >
                        <span className="font-semibold leading-none">{day.day_of_month}</span>
                        {(day.study_hours > 0 || day.completed_tasks > 0) && (
                          <span className="mt-0.5 text-[9px] leading-none opacity-90">
                            {day.study_hours > 0 ? `${day.study_hours}h` : `${day.completed_tasks}t`}
                          </span>
                        )}
                      </button>
                    );
                  })}
                </div>

                {selectedCalDay && (
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs space-y-1">
                    <div className="flex items-center justify-between font-semibold text-slate-800">
                      <span>Activity on {selectedCalDay.date}</span>
                      <span>
                        {selectedCalDay.study_hours}h studied · {selectedCalDay.completed_tasks} completed
                      </span>
                    </div>
                    {selectedCalDay.completed_task_titles?.length > 0 ? (
                      <p className="text-[11px] text-slate-600">
                        Completed: {selectedCalDay.completed_task_titles.join(', ')}
                      </p>
                    ) : (
                      <p className="text-[11px] text-slate-500">
                        {selectedCalDay.is_active
                          ? 'Study time logged on this day.'
                          : 'No learning activity recorded on this day.'}
                      </p>
                    )}
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Roadmap Completion Timeline */}
            <Card className="lg:col-span-5">
              <CardHeader className="pb-3">
                <CardTitle className="flex items-center gap-2 text-base">
                  <Activity className="h-4 w-4 text-teal-600" />
                  Roadmap Completion Timeline
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                {(analytics.weekly_breakdown || []).map((wk) => (
                  <div
                    key={wk.week_number}
                    className="rounded-lg border border-slate-200 bg-white p-3 space-y-2"
                  >
                    <div className="flex items-start justify-between gap-2 text-xs">
                      <div>
                        <p className="font-semibold text-slate-900">{wk.theme}</p>
                        <p className="text-[11px] text-slate-500">
                          {wk.completed_tasks}/{wk.total_tasks} tasks · {wk.actual_hours}h / {wk.estimated_hours}h
                        </p>
                      </div>
                      <Badge
                        variant="outline"
                        className={
                          wk.completion_percentage >= 100
                            ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                            : ''
                        }
                      >
                        {wk.completion_percentage}%
                      </Badge>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                      <div
                        className="h-full rounded-full bg-teal-600 transition-all"
                        style={{ width: `${Math.min(100, wk.completion_percentage)}%` }}
                      />
                    </div>
                  </div>
                ))}
              </CardContent>
            </Card>
          </div>

          {/* Progress Insights + Pending Task Summary */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <Card className="lg:col-span-7">
              <CardHeader className="pb-3">
                <CardTitle className="flex flex-wrap items-center justify-between gap-2 text-base">
                  <span className="flex items-center gap-2">
                    <Lightbulb className="h-4 w-4 text-amber-600" />
                    Progress Insights &amp; Attention Areas
                  </span>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={isLoadingAi}
                    onClick={() => loadDashboard({ useAi: true, background: true })}
                    className="gap-1.5 text-xs"
                  >
                    <Sparkles className="h-3.5 w-3.5 text-teal-600" />
                    {isLoadingAi ? 'Analyzing...' : 'AI Coaching Summary'}
                  </Button>
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                {insights.ai_summary && (
                  <div className="rounded-lg border border-teal-200 bg-teal-50/50 p-3 text-slate-800 space-y-1">
                    <div className="flex items-center gap-1.5 font-semibold text-teal-800">
                      <Sparkles className="h-3.5 w-3.5" />
                      AI Coach Insight (Ollama)
                    </div>
                    <p>{insights.ai_summary}</p>
                  </div>
                )}

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50/40 p-3 space-y-1.5">
                    <p className="flex items-center gap-1.5 font-semibold text-emerald-900">
                      <TrendingUp className="h-3.5 w-3.5" /> Most Improved Skills
                    </p>
                    {insights.most_improved_skills?.length > 0 ? (
                      <ul className="space-y-1 text-slate-700">
                        {insights.most_improved_skills.map((s) => (
                          <li key={s.skill_name} className="flex justify-between">
                            <span className="font-medium">{s.skill_name}</span>
                            <span>{s.completion_percentage}% ({s.actual_hours}h)</span>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-slate-500">Complete or log study time on a task to surface top skills.</p>
                    )}
                  </div>

                  <div className="rounded-lg border border-amber-200 bg-amber-50/40 p-3 space-y-1.5">
                    <p className="flex items-center gap-1.5 font-semibold text-amber-900">
                      <TrendingDown className="h-3.5 w-3.5" /> Skills With Low Progress
                    </p>
                    {insights.low_progress_skills?.length > 0 ? (
                      <ul className="space-y-1 text-slate-700">
                        {insights.low_progress_skills.map((s) => (
                          <li key={s.skill_name} className="flex justify-between">
                            <span className="font-medium">{s.skill_name}</span>
                            <span>{s.completion_percentage}% ({s.priority})</span>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-emerald-700">All targeted skills are above 50% completion.</p>
                    )}
                  </div>
                </div>

                {insights.missed_or_delayed_tasks?.length > 0 && (
                  <div className="rounded-lg border border-rose-200 bg-rose-50/40 p-3 space-y-1.5">
                    <p className="flex items-center gap-1.5 font-semibold text-rose-900">
                      <AlertTriangle className="h-3.5 w-3.5" /> Missed or Delayed Tasks ({insights.missed_or_delayed_tasks.length})
                    </p>
                    <ul className="space-y-1 text-slate-700">
                      {insights.missed_or_delayed_tasks.slice(0, 4).map((dt) => (
                        <li key={dt.id}>
                          <span className="font-medium">{dt.title}</span> — {dt.delay_reason}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {insights.attention_areas?.length > 0 && (
                  <div className="space-y-1">
                    <p className="font-semibold text-slate-800">Suggested Areas Requiring Attention</p>
                    <ul className="list-disc space-y-1 pl-4 text-slate-600">
                      {insights.attention_areas.map((item, idx) => (
                        <li key={idx}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Pending Task Summary */}
            <Card className="lg:col-span-5">
              <CardHeader className="pb-3">
                <CardTitle className="flex items-center justify-between text-base">
                  <span className="flex items-center gap-2">
                    <ListChecks className="h-4 w-4 text-teal-600" />
                    Pending Task Summary
                  </span>
                  <Badge variant="outline">{pendingTasks.length} remaining</Badge>
                </CardTitle>
              </CardHeader>
              <CardContent>
                {pendingTasks.length === 0 ? (
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-xs font-medium text-emerald-800">
                    All roadmap tasks are completed!
                  </div>
                ) : (
                  <ul className="space-y-2">
                    {pendingTasks.slice(0, 6).map((task) => (
                      <li
                        key={task.id}
                        className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50/70 p-2.5 text-xs"
                      >
                        <div className="min-w-0">
                          <p className="truncate font-semibold text-slate-900">{task.title}</p>
                          <p className="text-[11px] text-slate-500">
                            Week {task.week_number} · {task.skill_name} · {task.actual_hours}/{task.estimated_hours}h
                          </p>
                        </div>
                        <div className="flex shrink-0 items-center gap-1">
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={savingTaskId === task.id}
                            onClick={() => handleQuickLogHour(task, 0.5)}
                            className="h-7 px-2 text-[11px]"
                            title="Log +0.5h study session"
                          >
                            +0.5h
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            disabled={savingTaskId === task.id}
                            onClick={() => handleQuickStatus(task, 'completed')}
                            className="h-7 px-2 text-[11px]"
                          >
                            Done
                          </Button>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          </div>

          {/* Interactive Task Progress Tracker */}
          <Card>
            <CardHeader className="pb-3">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <CardTitle className="flex items-center gap-2 text-base">
                  <PencilLine className="h-4 w-4 text-teal-600" />
                  Task Progress, Study Time &amp; Notes
                </CardTitle>
                <div className="flex flex-wrap items-center gap-2">
                  <Select
                    aria-label="Filter tasks by status"
                    value={taskStatusFilter}
                    onChange={(e) => setTaskStatusFilter(e.target.value)}
                    className="h-8 text-xs"
                  >
                    <option value="all">All Statuses ({tasks.length})</option>
                    <option value="pending">Pending ({analytics.pending_tasks || 0})</option>
                    <option value="in_progress">In Progress ({analytics.in_progress_tasks || 0})</option>
                    <option value="completed">Completed ({analytics.completed_tasks || 0})</option>
                  </Select>
                  <Select
                    aria-label="Filter tasks by week"
                    value={taskWeekFilter}
                    onChange={(e) => setTaskWeekFilter(e.target.value)}
                    className="h-8 text-xs"
                  >
                    <option value="all">All Weeks</option>
                    {(analytics.weekly_breakdown || []).map((wk) => (
                      <option key={wk.week_number} value={String(wk.week_number)}>
                        Week {wk.week_number}
                      </option>
                    ))}
                  </Select>
                </div>
              </div>
            </CardHeader>
            <CardContent className="space-y-3">
              {filteredTasks.length === 0 ? (
                <p className="text-xs text-slate-500">No tasks match the selected filters.</p>
              ) : (
                filteredTasks.map((task) => {
                  const isEditing = editingTaskId === task.id;
                  return (
                    <div
                      key={task.id}
                      className="rounded-lg border border-slate-200 bg-white p-3.5 space-y-3"
                    >
                      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
                        <div className="space-y-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-sm font-semibold text-slate-900">{task.title}</span>
                            <Badge variant="outline" className={STATUS_BADGE[task.status] || ''}>
                              {STATUS_LABEL[task.status] || task.status}
                            </Badge>
                            <Badge variant="outline" className="text-[11px]">
                              Week {task.week_number} · {task.skill_name}
                            </Badge>
                          </div>
                          <p className="text-xs text-slate-600">{task.description}</p>
                          <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-500">
                            <span>Progress: {task.progress_percentage}%</span>
                            <span>
                              Study Time: {task.actual_hours}h / {task.estimated_hours}h est.
                            </span>
                            {task.completed_at && (
                              <span>Completed: {formatDateInput(task.completed_at)}</span>
                            )}
                          </div>
                          {task.notes && !isEditing && (
                            <p className="rounded bg-slate-50 px-2.5 py-1.5 text-xs text-slate-700">
                              <span className="font-semibold">Notes:</span> {task.notes}
                            </p>
                          )}
                        </div>

                        <div className="flex shrink-0 flex-wrap items-center gap-1.5">
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={savingTaskId === task.id}
                            onClick={() => handleQuickLogHour(task, 1)}
                            className="h-8 gap-1 text-xs"
                          >
                            <Plus className="h-3 w-3" /> 1h
                          </Button>
                          {task.status !== 'completed' ? (
                            <Button
                              type="button"
                              size="sm"
                              disabled={savingTaskId === task.id}
                              onClick={() => handleQuickStatus(task, 'completed')}
                              className="h-8 text-xs"
                            >
                              Complete
                            </Button>
                          ) : (
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              disabled={savingTaskId === task.id}
                              onClick={() => handleQuickStatus(task, 'pending')}
                              className="h-8 text-xs"
                            >
                              Reopen
                            </Button>
                          )}
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={() => (isEditing ? setEditingTaskId(null) : openTaskEditor(task))}
                            className="h-8 text-xs"
                          >
                            {isEditing ? 'Cancel' : 'Edit Progress'}
                          </Button>
                        </div>
                      </div>

                      {isEditing && (
                        <div className="grid grid-cols-1 gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 sm:grid-cols-2 lg:grid-cols-4">
                          <div className="space-y-1">
                            <label className="text-xs font-medium text-slate-700">Status</label>
                            <Select
                              value={taskDraft.status}
                              onChange={(e) => {
                                const nextSt = e.target.value;
                                setTaskDraft((d) => ({
                                  ...d,
                                  status: nextSt,
                                  progressPercentage:
                                    nextSt === 'completed'
                                      ? '100'
                                      : nextSt === 'pending'
                                      ? '0'
                                      : d.progressPercentage === '0'
                                      ? '50'
                                      : d.progressPercentage,
                                }));
                              }}
                            >
                              <option value="pending">Pending</option>
                              <option value="in_progress">In Progress</option>
                              <option value="completed">Completed</option>
                            </Select>
                          </div>

                          <div className="space-y-1">
                            <label className="text-xs font-medium text-slate-700">
                              Progress % (0–100)
                            </label>
                            <Input
                              type="number"
                              min="0"
                              max="100"
                              step="5"
                              value={taskDraft.progressPercentage}
                              onChange={(e) =>
                                setTaskDraft((d) => ({ ...d, progressPercentage: e.target.value }))
                              }
                            />
                          </div>

                          <div className="space-y-1">
                            <label className="text-xs font-medium text-slate-700">
                              Total Actual Hours
                            </label>
                            <Input
                              type="number"
                              min="0"
                              max="500"
                              step="0.25"
                              value={taskDraft.actualHours}
                              onChange={(e) =>
                                setTaskDraft((d) => ({
                                  ...d,
                                  actualHours: e.target.value,
                                  addStudyHours: '',
                                }))
                              }
                            />
                          </div>

                          <div className="space-y-1">
                            <label className="text-xs font-medium text-slate-700">
                              Or Add Session (hrs)
                            </label>
                            <Input
                              type="number"
                              min="0"
                              max="24"
                              step="0.25"
                              placeholder="e.g. 1.5"
                              value={taskDraft.addStudyHours}
                              onChange={(e) =>
                                setTaskDraft((d) => ({ ...d, addStudyHours: e.target.value }))
                              }
                            />
                          </div>

                          <div className="space-y-1">
                            <label className="text-xs font-medium text-slate-700">Study Date</label>
                            <Input
                              type="date"
                              value={taskDraft.studyDate}
                              onChange={(e) =>
                                setTaskDraft((d) => ({ ...d, studyDate: e.target.value }))
                              }
                            />
                          </div>

                          <div className="space-y-1">
                            <label className="text-xs font-medium text-slate-700">
                              Completion Date
                            </label>
                            <Input
                              type="date"
                              value={taskDraft.completedDate}
                              disabled={taskDraft.status !== 'completed'}
                              onChange={(e) =>
                                setTaskDraft((d) => ({ ...d, completedDate: e.target.value }))
                              }
                            />
                          </div>

                          <div className="space-y-1 sm:col-span-2">
                            <label className="text-xs font-medium text-slate-700">Personal Notes</label>
                            <Textarea
                              rows={2}
                              value={taskDraft.notes}
                              placeholder="Record key takeaways, blockers, or resource notes..."
                              onChange={(e) =>
                                setTaskDraft((d) => ({ ...d, notes: e.target.value }))
                              }
                            />
                          </div>

                          <div className="sm:col-span-2 lg:col-span-4 flex justify-end gap-2">
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              onClick={() => setEditingTaskId(null)}
                            >
                              Cancel
                            </Button>
                            <Button
                              type="button"
                              size="sm"
                              disabled={savingTaskId === task.id}
                              onClick={() => handleSaveTaskEditor(task.id)}
                            >
                              {savingTaskId === task.id ? 'Saving...' : 'Save Task Progress'}
                            </Button>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
