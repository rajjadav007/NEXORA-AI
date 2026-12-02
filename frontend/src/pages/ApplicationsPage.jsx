import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  BarChart3,
  Bell,
  Briefcase,
  Calendar,
  CheckCircle2,
  ClipboardList,
  Clock,
  ExternalLink,
  Kanban,
  List,
  Mic,
  Plus,
  Search,
  Sparkles,
  Trash2,
  UserCheck,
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
  APPLICATION_STATUSES,
  addApplicationInterview,
  addApplicationReminder,
  createApplication,
  deleteApplication,
  deleteApplicationInterview,
  deleteReminder,
  generateApplicationInsights,
  getApplicationAnalytics,
  getApplicationContext,
  getApplicationDetail,
  listAllReminders,
  listApplications,
  updateApplication,
  updateApplicationInterview,
  updateApplicationStatus,
  updateReminder,
} from '../services/applicationService';
import { cn } from '../utils/cn';

const STATUS_LABELS = {
  interested: 'Interested',
  preparing: 'Preparing',
  applied: 'Applied',
  under_review: 'Under Review',
  shortlisted: 'Shortlisted',
  assessment: 'Assessment',
  interview_scheduled: 'Interview Scheduled',
  interview_completed: 'Interview Completed',
  offer_received: 'Offer Received',
  rejected: 'Rejected',
  withdrawn: 'Withdrawn',
};

const STATUS_BADGE = {
  interested: 'border-slate-200 bg-slate-100 text-slate-700',
  preparing: 'border-sky-200 bg-sky-50 text-sky-800',
  applied: 'border-teal-200 bg-teal-50 text-teal-800',
  under_review: 'border-indigo-200 bg-indigo-50 text-indigo-800',
  shortlisted: 'border-violet-200 bg-violet-50 text-violet-800',
  assessment: 'border-amber-200 bg-amber-50 text-amber-800',
  interview_scheduled: 'border-cyan-200 bg-cyan-50 text-cyan-800',
  interview_completed: 'border-blue-200 bg-blue-50 text-blue-800',
  offer_received: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  rejected: 'border-red-200 bg-red-50 text-red-700',
  withdrawn: 'border-stone-200 bg-stone-100 text-stone-600',
};

function formatDate(iso) {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleDateString();
  } catch {
    return String(iso);
  }
}

export function ApplicationsPage() {
  const [tab, setTab] = useState('pipeline'); // pipeline | add | reminders | analytics | detail
  const [pipelineView, setPipelineView] = useState('kanban'); // kanban | table

  const [applications, setApplications] = useState([]);
  const [dashboard, setDashboard] = useState({});
  const [contextData, setContextData] = useState({ nexora_jobs: [], resumes: [], mock_interviews: [] });
  const [reminders, setReminders] = useState([]);
  const [analytics, setAnalytics] = useState(null);
  const [insights, setInsights] = useState(null);
  const [selectedDetail, setSelectedDetail] = useState(null);

  const [isLoading, setIsLoading] = useState(true);
  const [isGeneratingInsights, setIsGeneratingInsights] = useState(false);
  const [error, setError] = useState('');

  // Filters
  const [search, setSearch] = useState('');
  const [companyFilter, setCompanyFilter] = useState('');
  const [roleFilter, setRoleFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [sortOrder, setSortOrder] = useState('desc');

  // Add Application Form
  const [sourceMode, setSourceMode] = useState('manual'); // nexora_job | manual
  const [selectedJobId, setSelectedJobId] = useState('');
  const [selectedResumeId, setSelectedResumeId] = useState('');
  const [jobTitle, setJobTitle] = useState('');
  const [companyName, setCompanyName] = useState('');
  const [jobCategory, setJobCategory] = useState('Engineering');
  const [location, setLocation] = useState('');
  const [applicationUrl, setApplicationUrl] = useState('');
  const [initialStatus, setInitialStatus] = useState('applied');
  const [recruiterName, setRecruiterName] = useState('');
  const [recruiterEmail, setRecruiterEmail] = useState('');
  const [notes, setNotes] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Detail Edit / Interview / Reminder Forms
  const [detailNotes, setDetailNotes] = useState('');
  const [detailStatus, setDetailStatus] = useState('applied');
  const [statusNote, setStatusNote] = useState('');
  const [docName, setDocName] = useState('');
  const [docUrl, setDocUrl] = useState('');

  const [ivDate, setIvDate] = useState('');
  const [ivTime, setIvTime] = useState('');
  const [ivType, setIvType] = useState('technical');
  const [ivRound, setIvRound] = useState('Round 1');
  const [ivLocation, setIvLocation] = useState('');
  const [ivNotes, setIvNotes] = useState('');

  const [remType, setRemType] = useState('recruiter_follow_up');
  const [remTitle, setRemTitle] = useState('');
  const [remDueAt, setRemDueAt] = useState('');
  const [remNotes, setRemNotes] = useState('');

  const loadData = useCallback(async () => {
    const [listRes, ctxRes, remRes, anRes] = await Promise.all([
      listApplications({
        search,
        company: companyFilter,
        role: roleFilter,
        status: statusFilter,
        dateFrom,
        sortBy: 'created_at',
        sortOrder,
      }),
      getApplicationContext().catch(() => ({ data: { nexora_jobs: [], resumes: [], mock_interviews: [] } })),
      listAllReminders(false).catch(() => ({ data: [] })),
      getApplicationAnalytics().catch(() => ({ data: null })),
    ]);
    setApplications(listRes?.data || []);
    setDashboard(listRes?.dashboard || {});
    setContextData(ctxRes?.data || { nexora_jobs: [], resumes: [], mock_interviews: [] });
    setReminders(remRes?.data || []);
    setAnalytics(anRes?.data || null);
  }, [search, companyFilter, roleFilter, statusFilter, dateFrom, sortOrder]);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        setIsLoading(true);
        await loadData();
      } catch (err) {
        if (active) setError(err.message || 'Failed to load job applications.');
      } finally {
        if (active) setIsLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [loadData]);

  const openDetail = async (appId) => {
    setError('');
    try {
      const res = await getApplicationDetail(appId);
      const d = res.data;
      setSelectedDetail(d);
      setDetailNotes(d.notes || '');
      setDetailStatus(d.status);
      setTab('detail');
    } catch (err) {
      setError(err.message || 'Failed to load application details.');
    }
  };

  const handleCreateApplication = async (e) => {
    e.preventDefault();
    setError('');
    setIsSubmitting(true);
    try {
      const payload = {
        job_description_id: sourceMode === 'nexora_job' && selectedJobId ? selectedJobId : null,
        resume_id: selectedResumeId || null,
        job_title: jobTitle.trim() || null,
        company_name: companyName.trim() || null,
        job_category: jobCategory.trim() || 'Engineering',
        location: location.trim() || null,
        application_url: applicationUrl.trim() || null,
        status: initialStatus,
        recruiter_name: recruiterName.trim() || null,
        recruiter_email: recruiterEmail.trim() || null,
        notes: notes.trim() || null,
      };
      await createApplication(payload);
      setJobTitle('');
      setCompanyName('');
      setLocation('');
      setApplicationUrl('');
      setRecruiterName('');
      setRecruiterEmail('');
      setNotes('');
      await loadData();
      setTab('pipeline');
    } catch (err) {
      setError(err.message || 'Failed to create application.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleUpdateStatus = async () => {
    if (!selectedDetail) return;
    setError('');
    try {
      const res = await updateApplicationStatus(selectedDetail.id, {
        status: detailStatus,
        note: statusNote.trim() || null,
      });
      setSelectedDetail(res.data);
      setStatusNote('');
      await loadData();
    } catch (err) {
      setError(err.message || 'Failed to update status.');
    }
  };

  const handleSaveNotesAndDocs = async () => {
    if (!selectedDetail) return;
    setError('');
    try {
      const docs = [...(selectedDetail.documents || [])];
      if (docName.trim()) {
        docs.push({ name: docName.trim(), doc_type: 'document', url: docUrl.trim() || null });
      }
      const res = await updateApplication(selectedDetail.id, {
        notes: detailNotes,
        documents: docs,
      });
      setSelectedDetail(res.data);
      setDocName('');
      setDocUrl('');
      await loadData();
    } catch (err) {
      setError(err.message || 'Failed to update application.');
    }
  };

  const handleDeleteApplication = async (appId) => {
    setError('');
    try {
      await deleteApplication(appId);
      if (selectedDetail?.id === appId) {
        setSelectedDetail(null);
        setTab('pipeline');
      }
      await loadData();
    } catch (err) {
      setError(err.message || 'Failed to delete application.');
    }
  };

  const handleAddInterview = async (e) => {
    e.preventDefault();
    if (!selectedDetail) return;
    setError('');
    try {
      await addApplicationInterview(selectedDetail.id, {
        interview_date: ivDate,
        interview_time: ivTime || null,
        interview_type: ivType,
        interview_round: ivRound,
        location_or_url: ivLocation || null,
        notes: ivNotes || null,
      });
      setIvDate('');
      setIvTime('');
      setIvLocation('');
      setIvNotes('');
      await openDetail(selectedDetail.id);
      await loadData();
    } catch (err) {
      setError(err.message || 'Failed to schedule interview.');
    }
  };

  const handleInterviewResult = async (interviewId, result) => {
    if (!selectedDetail) return;
    try {
      await updateApplicationInterview(selectedDetail.id, interviewId, { result });
      await openDetail(selectedDetail.id);
      await loadData();
    } catch (err) {
      setError(err.message || 'Failed to update interview result.');
    }
  };

  const handleDeleteInterview = async (interviewId) => {
    if (!selectedDetail) return;
    try {
      await deleteApplicationInterview(selectedDetail.id, interviewId);
      await openDetail(selectedDetail.id);
      await loadData();
    } catch (err) {
      setError(err.message || 'Failed to delete interview.');
    }
  };

  const handleAddReminder = async (e) => {
    e.preventDefault();
    if (!selectedDetail) return;
    setError('');
    try {
      await addApplicationReminder(selectedDetail.id, {
        reminder_type: remType,
        title: remTitle.trim(),
        due_at: new Date(remDueAt).toISOString(),
        notes: remNotes.trim() || null,
      });
      setRemTitle('');
      setRemDueAt('');
      setRemNotes('');
      await openDetail(selectedDetail.id);
      await loadData();
    } catch (err) {
      setError(err.message || 'Failed to create reminder.');
    }
  };

  const handleToggleReminder = async (rem) => {
    try {
      await updateReminder(rem.id, { is_completed: !rem.is_completed });
      if (selectedDetail) await openDetail(selectedDetail.id);
      await loadData();
    } catch (err) {
      setError(err.message || 'Failed to update reminder.');
    }
  };

  const handleDeleteReminder = async (remId) => {
    try {
      await deleteReminder(remId);
      if (selectedDetail) await openDetail(selectedDetail.id);
      await loadData();
    } catch (err) {
      setError(err.message || 'Failed to delete reminder.');
    }
  };

  const handleGenerateInsights = async () => {
    setError('');
    setIsGeneratingInsights(true);
    try {
      const res = await generateApplicationInsights();
      setInsights(res.data);
    } catch (err) {
      setError(err.message || 'Failed to generate AI insights.');
    } finally {
      setIsGeneratingInsights(false);
    }
  };

  if (isLoading) {
    return (
      <div className="flex min-h-[50vh] items-center justify-center">
        <LoadingIndicator label="Loading job applications..." />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Job Application Tracker"
        description="Track applications, status history, interview schedules, follow-up reminders, analytics, and AI career insights."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant={tab === 'pipeline' ? 'default' : 'outline'}
              size="sm"
              onClick={() => setTab('pipeline')}
            >
              <ClipboardList className="mr-1.5 h-4 w-4" />
              Pipeline
            </Button>
            <Button
              variant={tab === 'reminders' ? 'default' : 'outline'}
              size="sm"
              onClick={() => setTab('reminders')}
            >
              <Bell className="mr-1.5 h-4 w-4" />
              Reminders ({reminders.filter((r) => !r.is_completed).length})
            </Button>
            <Button
              variant={tab === 'analytics' ? 'default' : 'outline'}
              size="sm"
              onClick={() => setTab('analytics')}
            >
              <BarChart3 className="mr-1.5 h-4 w-4" />
              Analytics & AI
            </Button>
            <Button size="sm" onClick={() => setTab('add')}>
              <Plus className="mr-1.5 h-4 w-4" />
              Add Application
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

      {/* Dashboard KPI Cards */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
        {[
          { label: 'Total', val: dashboard.total_applications ?? 0 },
          { label: 'Active', val: dashboard.active_applications ?? 0 },
          { label: 'Interviews', val: dashboard.interviews_scheduled ?? 0 },
          { label: 'Offers', val: dashboard.offers_received ?? 0, accent: 'text-emerald-700' },
          { label: 'Rejected', val: dashboard.rejected_applications ?? 0, accent: 'text-red-600' },
          { label: 'Pending', val: dashboard.pending_applications ?? 0 },
          { label: 'Success Rate', val: `${dashboard.application_success_rate ?? 0}%`, accent: 'text-teal-700' },
        ].map((kpi) => (
          <Card key={kpi.label}>
            <CardContent className="p-3.5">
              <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">
                {kpi.label}
              </p>
              <p className={cn('mt-1 text-xl font-bold text-slate-900', kpi.accent)}>
                {kpi.val}
              </p>
            </CardContent>
          </Card>
        ))}
      </div>

      {/* ADD APPLICATION TAB */}
      {tab === 'add' && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Add Job Application</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreateApplication} className="space-y-4">
              <div className="flex gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant={sourceMode === 'manual' ? 'default' : 'outline'}
                  onClick={() => setSourceMode('manual')}
                >
                  Manual Job Entry
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant={sourceMode === 'nexora_job' ? 'default' : 'outline'}
                  onClick={() => setSourceMode('nexora_job')}
                >
                  From Nexora Job Listings ({contextData.nexora_jobs?.length || 0})
                </Button>
              </div>

              {sourceMode === 'nexora_job' && (
                <div className="space-y-1.5">
                  <Label htmlFor="nexora-job-select">Select Nexora Job Listing</Label>
                  <Select
                    id="nexora-job-select"
                    value={selectedJobId}
                    onChange={(e) => setSelectedJobId(e.target.value)}
                    required
                  >
                    <option value="">Choose a saved job...</option>
                    {(contextData.nexora_jobs || []).map((j) => (
                      <option key={j.id} value={j.id}>
                        {j.job_title} — {j.company_name}
                      </option>
                    ))}
                  </Select>
                </div>
              )}

              {sourceMode === 'manual' && (
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <Label htmlFor="app-job-title">Job Role / Title *</Label>
                    <Input
                      id="app-job-title"
                      value={jobTitle}
                      onChange={(e) => setJobTitle(e.target.value)}
                      placeholder="e.g., Senior AI Engineer"
                      required
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="app-company">Company *</Label>
                    <Input
                      id="app-company"
                      value={companyName}
                      onChange={(e) => setCompanyName(e.target.value)}
                      placeholder="e.g., Anthropic"
                      required
                    />
                  </div>
                </div>
              )}

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div className="space-y-1.5">
                  <Label htmlFor="app-status">Initial Status</Label>
                  <Select
                    id="app-status"
                    value={initialStatus}
                    onChange={(e) => setInitialStatus(e.target.value)}
                  >
                    {APPLICATION_STATUSES.map((s) => (
                      <option key={s} value={s}>
                        {STATUS_LABELS[s]}
                      </option>
                    ))}
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="app-category">Category</Label>
                  <Input
                    id="app-category"
                    value={jobCategory}
                    onChange={(e) => setJobCategory(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="app-resume">Associate Resume</Label>
                  <Select
                    id="app-resume"
                    value={selectedResumeId}
                    onChange={(e) => setSelectedResumeId(e.target.value)}
                  >
                    <option value="">None</option>
                    {(contextData.resumes || []).map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.original_filename}
                      </option>
                    ))}
                  </Select>
                </div>
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
                <div className="space-y-1.5">
                  <Label htmlFor="app-url">Job Application URL</Label>
                  <Input
                    id="app-url"
                    value={applicationUrl}
                    onChange={(e) => setApplicationUrl(e.target.value)}
                    placeholder="https://..."
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="app-recruiter-name">Recruiter Name</Label>
                  <Input
                    id="app-recruiter-name"
                    value={recruiterName}
                    onChange={(e) => setRecruiterName(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="app-recruiter-email">Recruiter Email</Label>
                  <Input
                    id="app-recruiter-email"
                    value={recruiterEmail}
                    onChange={(e) => setRecruiterEmail(e.target.value)}
                  />
                </div>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="app-notes">Notes</Label>
                <Textarea
                  id="app-notes"
                  rows={3}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Referral details, compensation range, prep notes..."
                />
              </div>

              <div className="flex justify-end gap-2">
                <Button type="button" variant="outline" onClick={() => setTab('pipeline')}>
                  Cancel
                </Button>
                <Button type="submit" disabled={isSubmitting}>
                  {isSubmitting ? 'Saving...' : 'Save Application'}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {/* PIPELINE TAB */}
      {tab === 'pipeline' && (
        <div className="space-y-4">
          {/* Search & Filters */}
          <Card>
            <CardContent className="p-4">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-6">
                <div className="relative lg:col-span-2">
                  <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                  <Input
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search role, company, notes..."
                    className="pl-9"
                  />
                </div>
                <Input
                  value={companyFilter}
                  onChange={(e) => setCompanyFilter(e.target.value)}
                  placeholder="Filter company"
                />
                <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                  <option value="">All Statuses</option>
                  {APPLICATION_STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {STATUS_LABELS[s]}
                    </option>
                  ))}
                </Select>
                <Input
                  type="date"
                  value={dateFrom}
                  onChange={(e) => setDateFrom(e.target.value)}
                  title="From application date"
                />
                <div className="flex items-center justify-between gap-2">
                  <Select value={sortOrder} onChange={(e) => setSortOrder(e.target.value)}>
                    <option value="desc">Newest First</option>
                    <option value="asc">Oldest First</option>
                  </Select>
                  <div className="flex rounded-lg border border-slate-200 p-0.5">
                    <button
                      type="button"
                      onClick={() => setPipelineView('kanban')}
                      className={cn(
                        'rounded-md p-1.5',
                        pipelineView === 'kanban' ? 'bg-teal-600 text-white' : 'text-slate-500'
                      )}
                      aria-label="Kanban view"
                    >
                      <Kanban className="h-4 w-4" />
                    </button>
                    <button
                      type="button"
                      onClick={() => setPipelineView('table')}
                      className={cn(
                        'rounded-md p-1.5',
                        pipelineView === 'table' ? 'bg-teal-600 text-white' : 'text-slate-500'
                      )}
                      aria-label="Table view"
                    >
                      <List className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>

          {applications.length === 0 ? (
            <EmptyState
              icon={Briefcase}
              title="No job applications found"
              description="Add an application from your saved Nexora job listings or enter one manually."
              action={
                <Button onClick={() => setTab('add')}>
                  <Plus className="mr-1.5 h-4 w-4" />
                  Add Application
                </Button>
              }
            />
          ) : pipelineView === 'kanban' ? (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
              {APPLICATION_STATUSES.filter((st) =>
                applications.some((a) => a.status === st)
              ).map((st) => {
                const group = applications.filter((a) => a.status === st);
                return (
                  <Card key={st} className="bg-slate-50/70">
                    <CardHeader className="pb-2">
                      <CardTitle className="flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-slate-700">
                        <span>{STATUS_LABELS[st]}</span>
                        <Badge variant="outline">{group.length}</Badge>
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-2.5">
                      {group.map((app) => (
                        <button
                          key={app.id}
                          type="button"
                          onClick={() => openDetail(app.id)}
                          className="w-full rounded-xl border border-slate-200 bg-white p-3 text-left shadow-2xs transition hover:border-teal-400"
                        >
                          <p className="font-semibold text-sm text-slate-900">{app.job_title}</p>
                          <p className="text-xs text-slate-600">{app.company_name}</p>
                          <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-500">
                            <span>{formatDate(app.applied_at || app.created_at)}</span>
                            {app.match_score !== null && app.match_score !== undefined && (
                              <Badge className="border-teal-200 bg-teal-50 text-teal-800 text-[10px]">
                                {app.match_score}% Match
                              </Badge>
                            )}
                            {app.interview_count > 0 && (
                              <Badge variant="outline" className="text-[10px]">
                                {app.interview_count} IV
                              </Badge>
                            )}
                          </div>
                        </button>
                      ))}
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          ) : (
            <Card>
              <CardContent className="overflow-x-auto p-0">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Role</th>
                      <th className="px-4 py-3">Company</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3">Date</th>
                      <th className="px-4 py-3">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {applications.map((app) => (
                      <tr key={app.id} className="hover:bg-slate-50">
                        <td className="px-4 py-3 font-medium text-slate-900">{app.job_title}</td>
                        <td className="px-4 py-3 text-slate-600">{app.company_name}</td>
                        <td className="px-4 py-3">
                          <Badge className={STATUS_BADGE[app.status] || ''}>
                            {STATUS_LABELS[app.status] || app.status}
                          </Badge>
                        </td>
                        <td className="px-4 py-3 text-xs text-slate-500">
                          {formatDate(app.applied_at || app.created_at)}
                        </td>
                        <td className="px-4 py-3">
                          <div className="flex items-center gap-2">
                            <Button size="sm" variant="outline" onClick={() => openDetail(app.id)}>
                              Open
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => handleDeleteApplication(app.id)}
                            >
                              <Trash2 className="h-4 w-4 text-red-500" />
                            </Button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          )}
        </div>
      )}

      {/* DETAIL TAB */}
      {tab === 'detail' && selectedDetail && (
        <div className="space-y-6">
          <div className="flex items-center justify-between">
            <Button variant="outline" size="sm" onClick={() => setTab('pipeline')}>
              <ArrowLeft className="mr-1.5 h-4 w-4" />
              Back to Pipeline
            </Button>
            <Button
              variant="destructive"
              size="sm"
              onClick={() => handleDeleteApplication(selectedDetail.id)}
            >
              <Trash2 className="mr-1.5 h-4 w-4" />
              Delete Application
            </Button>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
            {/* Left: Overview, Status History, Notes & Docs */}
            <div className="space-y-6 lg:col-span-2">
              <Card>
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <CardTitle className="text-lg">{selectedDetail.job_title}</CardTitle>
                      <p className="text-sm text-slate-600">
                        {selectedDetail.company_name} · {selectedDetail.job_category}
                      </p>
                    </div>
                    <Badge className={STATUS_BADGE[selectedDetail.status] || ''}>
                      {STATUS_LABELS[selectedDetail.status]}
                    </Badge>
                  </div>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="flex flex-wrap gap-3 text-xs text-slate-600">
                    {selectedDetail.application_url && (
                      <a
                        href={selectedDetail.application_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-teal-700 hover:underline"
                      >
                        Job Posting <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                    )}
                    {selectedDetail.recruiter_name && (
                      <span>Recruiter: {selectedDetail.recruiter_name}</span>
                    )}
                    {selectedDetail.recruiter_email && (
                      <span>({selectedDetail.recruiter_email})</span>
                    )}
                  </div>

                  {/* Status Update */}
                  <div className="grid grid-cols-1 gap-3 rounded-xl border border-slate-200 bg-slate-50 p-3 sm:grid-cols-3">
                    <Select
                      value={detailStatus}
                      onChange={(e) => setDetailStatus(e.target.value)}
                    >
                      {APPLICATION_STATUSES.map((s) => (
                        <option key={s} value={s}>
                          {STATUS_LABELS[s]}
                        </option>
                      ))}
                    </Select>
                    <Input
                      value={statusNote}
                      onChange={(e) => setStatusNote(e.target.value)}
                      placeholder="Status change note..."
                    />
                    <Button type="button" onClick={handleUpdateStatus}>
                      Update Status
                    </Button>
                  </div>

                  {/* Notes & Documents */}
                  <div className="space-y-2">
                    <Label>Notes</Label>
                    <Textarea
                      rows={3}
                      value={detailNotes}
                      onChange={(e) => setDetailNotes(e.target.value)}
                    />
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                    <Input
                      value={docName}
                      onChange={(e) => setDocName(e.target.value)}
                      placeholder="Attach doc name (e.g. Cover Letter)"
                    />
                    <Input
                      value={docUrl}
                      onChange={(e) => setDocUrl(e.target.value)}
                      placeholder="Document URL (optional)"
                    />
                    <Button type="button" variant="outline" onClick={handleSaveNotesAndDocs}>
                      Save Notes & Docs
                    </Button>
                  </div>
                  {(selectedDetail.documents || []).length > 0 && (
                    <div className="flex flex-wrap gap-2">
                      {selectedDetail.documents.map((d, idx) => (
                        <Badge key={idx} variant="outline">
                          {d.name}
                        </Badge>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>

              {/* Interview Schedule */}
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center justify-between text-base">
                    <span className="flex items-center gap-2">
                      <Calendar className="h-4 w-4 text-teal-600" />
                      Interview Schedule
                    </span>
                    <Link
                      to="/interview"
                      className="inline-flex items-center gap-1 text-xs font-medium text-teal-700 hover:underline"
                    >
                      <Mic className="h-3.5 w-3.5" /> Practice in Mock Interview
                    </Link>
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <form onSubmit={handleAddInterview} className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                    <Input type="date" value={ivDate} onChange={(e) => setIvDate(e.target.value)} required />
                    <Input type="time" value={ivTime} onChange={(e) => setIvTime(e.target.value)} />
                    <Input
                      value={ivRound}
                      onChange={(e) => setIvRound(e.target.value)}
                      placeholder="Round (e.g. Technical 1)"
                    />
                    <Input
                      value={ivType}
                      onChange={(e) => setIvType(e.target.value)}
                      placeholder="Type (technical, hr...)"
                    />
                    <Input
                      value={ivLocation}
                      onChange={(e) => setIvLocation(e.target.value)}
                      placeholder="Meeting URL or location"
                    />
                    <Button type="submit" size="sm">
                      Add Interview
                    </Button>
                  </form>

                  {(selectedDetail.interviews || []).map((iv) => (
                    <div
                      key={iv.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 p-3 text-xs"
                    >
                      <div>
                        <p className="font-semibold text-slate-900">
                          {iv.interview_round} ({iv.interview_type}) — {iv.interview_date} {iv.interview_time || ''}
                        </p>
                        {iv.location_or_url && <p className="text-slate-500">{iv.location_or_url}</p>}
                      </div>
                      <div className="flex items-center gap-2">
                        <Select
                          value={iv.result}
                          onChange={(e) => handleInterviewResult(iv.id, e.target.value)}
                          className="h-8 text-xs"
                        >
                          <option value="pending">Pending</option>
                          <option value="passed">Passed</option>
                          <option value="failed">Failed</option>
                          <option value="rescheduled">Rescheduled</option>
                          <option value="cancelled">Cancelled</option>
                        </Select>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => handleDeleteInterview(iv.id)}
                        >
                          <Trash2 className="h-3.5 w-3.5 text-red-500" />
                        </Button>
                      </div>
                    </div>
                  ))}
                </CardContent>
              </Card>

              {/* Follow-up Reminders */}
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2 text-base">
                    <Bell className="h-4 w-4 text-teal-600" />
                    Follow-up Reminders
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  <form onSubmit={handleAddReminder} className="grid grid-cols-1 gap-2 sm:grid-cols-4">
                    <Select value={remType} onChange={(e) => setRemType(e.target.value)}>
                      <option value="recruiter_follow_up">Recruiter Follow-up</option>
                      <option value="application_deadline">Application Deadline</option>
                      <option value="upcoming_interview">Upcoming Interview</option>
                      <option value="assessment_deadline">Assessment Deadline</option>
                      <option value="pending_update">Pending Update</option>
                    </Select>
                    <Input
                      value={remTitle}
                      onChange={(e) => setRemTitle(e.target.value)}
                      placeholder="Reminder title..."
                      required
                    />
                    <Input
                      type="datetime-local"
                      value={remDueAt}
                      onChange={(e) => setRemDueAt(e.target.value)}
                      required
                    />
                    <Button type="submit" size="sm">
                      Add Reminder
                    </Button>
                  </form>

                  {(selectedDetail.reminders || []).map((rem) => (
                    <div
                      key={rem.id}
                      className="flex items-center justify-between rounded-lg border border-slate-200 p-3 text-xs"
                    >
                      <div className="flex items-center gap-2">
                        <input
                          type="checkbox"
                          checked={rem.is_completed}
                          onChange={() => handleToggleReminder(rem)}
                        />
                        <span className={rem.is_completed ? 'line-through text-slate-400' : 'font-medium text-slate-900'}>
                          {rem.title}
                        </span>
                        {rem.is_overdue && <Badge variant="destructive">Overdue</Badge>}
                      </div>
                      <div className="flex items-center gap-2 text-slate-500">
                        <span>{formatDate(rem.due_at)}</span>
                        <Button size="sm" variant="ghost" onClick={() => handleDeleteReminder(rem.id)}>
                          <Trash2 className="h-3.5 w-3.5 text-red-500" />
                        </Button>
                      </div>
                    </div>
                  ))}
                </CardContent>
              </Card>
            </div>

            {/* Right: Integrated Nexora Intelligence & Status History */}
            <div className="space-y-4">
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm">Nexora Career Intelligence</CardTitle>
                </CardHeader>
                <CardContent className="space-y-3 text-xs text-slate-600">
                  <div>
                    <span className="font-semibold text-slate-900">Resume Match (#39): </span>
                    {selectedDetail.integrated_intelligence?.job_match
                      ? `${selectedDetail.integrated_intelligence.job_match.overall_match_score}%`
                      : 'Not run'}
                  </div>
                  <div>
                    <span className="font-semibold text-slate-900">Skill Coverage (#40): </span>
                    {selectedDetail.integrated_intelligence?.skill_gap
                      ? `${selectedDetail.integrated_intelligence.skill_gap.skill_coverage_percentage}%`
                      : 'Not analyzed'}
                  </div>
                  {selectedDetail.integrated_intelligence?.skill_gap?.missing_skills?.length > 0 && (
                    <div>
                      <span className="font-semibold text-slate-900">Gap Skills: </span>
                      {selectedDetail.integrated_intelligence.skill_gap.missing_skills.join(', ')}
                    </div>
                  )}
                  <div>
                    <span className="font-semibold text-slate-900">Mock Interviews (#45): </span>
                    {(selectedDetail.integrated_intelligence?.mock_interviews || []).length}
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="flex items-center gap-2 text-sm">
                    <Clock className="h-4 w-4 text-teal-600" />
                    Status History
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-2.5 text-xs">
                  {(selectedDetail.status_history || []).map((h) => (
                    <div key={h.id} className="border-l-2 border-teal-500 pl-3 py-0.5">
                      <p className="font-semibold text-slate-900">
                        {STATUS_LABELS[h.to_status] || h.to_status}
                      </p>
                      <p className="text-slate-500">{h.note}</p>
                      <p className="text-[10px] text-slate-400">{formatDate(h.changed_at)}</p>
                    </div>
                  ))}
                </CardContent>
              </Card>
            </div>
          </div>
        </div>
      )}

      {/* REMINDERS TAB */}
      {tab === 'reminders' && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">All Follow-up & Deadline Reminders</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {reminders.length === 0 ? (
              <EmptyState
                icon={Bell}
                title="No reminders scheduled"
                description="Open an application in your pipeline to add interview, deadline, or recruiter follow-up reminders."
              />
            ) : (
              reminders.map((rem) => (
                <div
                  key={rem.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 p-3 text-sm"
                >
                  <div className="flex items-center gap-3">
                    <input
                      type="checkbox"
                      checked={rem.is_completed}
                      onChange={() => handleToggleReminder(rem)}
                    />
                    <div>
                      <p className={rem.is_completed ? 'line-through text-slate-400' : 'font-semibold text-slate-900'}>
                        {rem.title}
                      </p>
                      <p className="text-xs text-slate-500">
                        {rem.job_title} at {rem.company_name} · Due {formatDate(rem.due_at)}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {rem.is_overdue && <Badge variant="destructive">Overdue</Badge>}
                    <Button size="sm" variant="outline" onClick={() => openDetail(rem.application_id)}>
                      View App
                    </Button>
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      )}

      {/* ANALYTICS & AI INSIGHTS TAB */}
      {tab === 'analytics' && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs uppercase text-slate-500">Interview Conversion Rate</p>
                <p className="mt-1 text-2xl font-bold text-teal-700">
                  {analytics?.interview_conversion_rate ?? 0}%
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs uppercase text-slate-500">Offer Conversion Rate</p>
                <p className="mt-1 text-2xl font-bold text-emerald-700">
                  {analytics?.offer_conversion_rate ?? 0}%
                </p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-5">
                <p className="text-xs uppercase text-slate-500">Response Rate</p>
                <p className="mt-1 text-2xl font-bold text-slate-900">
                  {analytics?.response_rate ?? 0}%
                </p>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle className="flex items-center gap-2 text-base">
                <Sparkles className="h-5 w-5 text-teal-600" />
                AI Application Insights (Ollama + LangChain)
              </CardTitle>
              <Button onClick={handleGenerateInsights} disabled={isGeneratingInsights}>
                {isGeneratingInsights ? 'Analyzing...' : 'Generate AI Insights'}
              </Button>
            </CardHeader>
            <CardContent>
              {!insights ? (
                <p className="text-sm text-slate-500">
                  Click "Generate AI Insights" to analyze your real application pipeline, follow-ups, skill gaps, and mock interview readiness.
                </p>
              ) : (
                <div className="space-y-4 text-sm text-slate-700">
                  <p className="font-medium text-slate-900">{insights.pipeline_summary}</p>
                  <p>{insights.trend_analysis}</p>
                  <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                    <div>
                      <p className="font-semibold text-slate-900 mb-1">Follow-up Opportunities</p>
                      <ul className="list-disc pl-5 space-y-1">
                        {insights.follow_up_opportunities.map((x, i) => <li key={i}>{x}</li>)}
                      </ul>
                    </div>
                    <div>
                      <p className="font-semibold text-slate-900 mb-1">Preparation Suggestions</p>
                      <ul className="list-disc pl-5 space-y-1">
                        {insights.preparation_suggestions.map((x, i) => <li key={i}>{x}</li>)}
                      </ul>
                    </div>
                    <div>
                      <p className="font-semibold text-slate-900 mb-1">Skill Gap Reminders</p>
                      <ul className="list-disc pl-5 space-y-1">
                        {insights.skill_gap_reminders.map((x, i) => <li key={i}>{x}</li>)}
                      </ul>
                    </div>
                    <div>
                      <p className="font-semibold text-slate-900 mb-1">Interview Recommendations</p>
                      <ul className="list-disc pl-5 space-y-1">
                        {insights.interview_recommendations.map((x, i) => <li key={i}>{x}</li>)}
                      </ul>
                    </div>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
