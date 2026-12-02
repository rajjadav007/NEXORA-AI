import React, { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  AlertCircle,
  BookOpen,
  Calendar,
  CheckCircle2,
  Circle,
  Clock,
  Compass,
  ExternalLink,
  FolderGit2,
  ListChecks,
  RefreshCw,
  Rocket,
  Settings2,
  Sparkles,
  Target,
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
} from '../components/ui';
import { getSavedResumes } from '../services/resumeService';
import { listJobDescriptions } from '../services/jobDescriptionService';
import { compareResumeAndJob } from '../services/jobMatchService';
import { analyzeSkillGaps } from '../services/skillGapService';
import {
  generateRoadmap,
  getRoadmapById,
  listRoadmaps,
  regenerateRoadmap,
  updateRoadmapItemStatus,
  updateRoadmapPreferences,
} from '../services/roadmapService';

const SKILL_LEVEL_OPTIONS = [
  { value: 'beginner', label: 'Beginner' },
  { value: 'intermediate', label: 'Intermediate' },
  { value: 'advanced', label: 'Advanced' },
];

const LEARNING_METHOD_OPTIONS = [
  { value: 'hands_on', label: 'Hands-on Labs & Coding' },
  { value: 'project_based', label: 'Project-Based Learning' },
  { value: 'reading_docs', label: 'Official Docs & Reading' },
  { value: 'video_courses', label: 'Guided Video Courses' },
  { value: 'mixed', label: 'Mixed / Balanced' },
];

const PRIORITY_BADGE = {
  High: 'border-rose-200 bg-rose-50 text-rose-800',
  Medium: 'border-amber-200 bg-amber-50 text-amber-800',
  Low: 'border-slate-200 bg-slate-100 text-slate-700',
};

const ITEM_TYPE_LABEL = {
  daily_task: 'Daily Task',
  practical_exercise: 'Practical Exercise',
  mini_project: 'Mini-Project',
  final_project: 'Final Portfolio Project',
};

export function CareerPage() {
  const [searchParams] = useSearchParams();
  const [resumes, setResumes] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [savedRoadmaps, setSavedRoadmaps] = useState([]);
  const [selectedResumeId, setSelectedResumeId] = useState('');
  const [selectedJobId, setSelectedJobId] = useState('');
  const [roadmap, setRoadmap] = useState(null);
  const [activeWeek, setActiveWeek] = useState(1);

  // Customization preferences
  const [dailyHours, setDailyHours] = useState('2');
  const [totalWeeks, setTotalWeeks] = useState('4');
  const [skillLevel, setSkillLevel] = useState('intermediate');
  const [learningMethod, setLearningMethod] = useState('hands_on');
  const [careerGoal, setCareerGoal] = useState('');
  const [showPrefsEditor, setShowPrefsEditor] = useState(false);

  const [isLoadingOptions, setIsLoadingOptions] = useState(true);
  const [isGenerating, setIsGenerating] = useState(false);
  const [updatingItemId, setUpdatingItemId] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    async function loadInitial() {
      setIsLoadingOptions(true);
      setError('');
      try {
        const [resumesRes, jobsRes, roadmapsRes] = await Promise.all([
          getSavedResumes().catch(() => ({ data: [] })),
          listJobDescriptions().catch(() => ({ data: [] })),
          listRoadmaps().catch(() => ({ data: [] })),
        ]);
        if (!active) return;
        const resumeList = resumesRes?.data || [];
        const jobList = jobsRes?.data || [];
        const rmList = roadmapsRes?.data || [];

        setResumes(resumeList);
        setJobs(jobList);
        setSavedRoadmaps(rmList);

        const qResume = searchParams.get('resumeId');
        const qJob = searchParams.get('jobId');
        const initResume = qResume && resumeList.some((r) => r.id === qResume)
          ? qResume
          : resumeList[0]?.id || '';
        const initJob = qJob && jobList.some((j) => j.id === qJob)
          ? qJob
          : jobList[0]?.id || '';

        setSelectedResumeId(initResume);
        setSelectedJobId(initJob);
        const matchedJob = jobList.find((j) => j.id === initJob);
        if (matchedJob?.job_title) setCareerGoal(matchedJob.job_title);

        if (rmList.length > 0 && !qResume && !qJob) {
          const full = await getRoadmapById(rmList[0].id).catch(() => null);
          if (active && full?.data) {
            applyLoadedRoadmap(full.data);
          }
        }
      } catch (err) {
        if (active) setError(err.message || 'Failed to load roadmap data.');
      } finally {
        if (active) setIsLoadingOptions(false);
      }
    }
    loadInitial();
    return () => {
      active = false;
    };
  }, [searchParams]);

  function applyLoadedRoadmap(data) {
    setRoadmap(data);
    setSelectedResumeId(data.resume_id);
    setSelectedJobId(data.job_description_id);
    setDailyHours(String(data.daily_hours ?? 2));
    setTotalWeeks(String(data.total_duration_weeks ?? 4));
    setSkillLevel(data.current_skill_level || 'intermediate');
    setLearningMethod(data.preferred_learning_method || 'hands_on');
    setCareerGoal(data.career_goal || data.job_title || '');
    setActiveWeek(1);
  }

  async function handleGenerate(regenerate = false) {
    if (!selectedResumeId || !selectedJobId) {
      setError('Please select both a resume and a job description.');
      return;
    }
    setIsGenerating(true);
    setError('');
    try {
      // Reuse Feature #39 and Feature #40 seamlessly before generating roadmap
      const matchRes = await compareResumeAndJob({
        resumeId: selectedResumeId,
        jobDescriptionId: selectedJobId,
        regenerate: false,
      });
      const gapRes = await analyzeSkillGaps({
        resumeId: selectedResumeId,
        jobDescriptionId: selectedJobId,
        matchResultId: matchRes?.data?.id || null,
        regenerate: false,
        useAi: true,
      });

      const response = await generateRoadmap({
        resumeId: selectedResumeId,
        jobDescriptionId: selectedJobId,
        skillGapAnalysisId: gapRes?.data?.id || null,
        dailyHours: Number(dailyHours) || 2,
        totalDurationWeeks: Number(totalWeeks) || 4,
        currentSkillLevel: skillLevel,
        preferredLearningMethod: learningMethod,
        careerGoal,
        regenerate,
        useAi: true,
      });
      applyLoadedRoadmap(response.data);
      const listRes = await listRoadmaps().catch(() => null);
      if (listRes?.data) setSavedRoadmaps(listRes.data);
    } catch (err) {
      setError(err.message || 'Failed to generate personalized roadmap.');
    } finally {
      setIsGenerating(false);
    }
  }

  async function handleUpdatePreferences() {
    if (!roadmap?.id) return;
    setIsGenerating(true);
    setError('');
    try {
      const response = await updateRoadmapPreferences(roadmap.id, {
        dailyHours: Number(dailyHours) || 2,
        totalDurationWeeks: Number(totalWeeks) || 4,
        currentSkillLevel: skillLevel,
        preferredLearningMethod: learningMethod,
        careerGoal,
        regenerate: true,
        useAi: true,
      });
      applyLoadedRoadmap(response.data);
      setShowPrefsEditor(false);
      const listRes = await listRoadmaps().catch(() => null);
      if (listRes?.data) setSavedRoadmaps(listRes.data);
    } catch (err) {
      setError(err.message || 'Failed to update learning preferences.');
    } finally {
      setIsGenerating(false);
    }
  }

  async function handleRegenerateCurrent() {
    if (!roadmap?.id) return;
    setIsGenerating(true);
    setError('');
    try {
      const response = await regenerateRoadmap(roadmap.id, true);
      applyLoadedRoadmap(response.data);
      const listRes = await listRoadmaps().catch(() => null);
      if (listRes?.data) setSavedRoadmaps(listRes.data);
    } catch (err) {
      setError(err.message || 'Failed to regenerate roadmap.');
    } finally {
      setIsGenerating(false);
    }
  }

  async function handleResumeSaved(roadmapId) {
    setIsGenerating(true);
    setError('');
    try {
      const response = await getRoadmapById(roadmapId);
      applyLoadedRoadmap(response.data);
    } catch (err) {
      setError(err.message || 'Failed to load saved roadmap.');
    } finally {
      setIsGenerating(false);
    }
  }

  async function handleToggleItem(item) {
    if (!roadmap?.id) return;
    const nextStatus = item.status === 'completed' ? 'pending' : 'completed';
    setUpdatingItemId(item.id);
    setError('');
    try {
      const res = await updateRoadmapItemStatus(roadmap.id, item.id, nextStatus);
      setRoadmap((prev) => {
        if (!prev) return prev;
        const updatedItems = (prev.items || []).map((it) =>
          it.id === item.id ? res.data : it
        );
        return {
          ...prev,
          status: res.progress?.status || prev.status,
          items: updatedItems,
          progress: res.progress || prev.progress,
        };
      });
      const listRes = await listRoadmaps().catch(() => null);
      if (listRes?.data) setSavedRoadmaps(listRes.data);
    } catch (err) {
      setError(err.message || 'Failed to update task status.');
    } finally {
      setUpdatingItemId(null);
    }
  }

  const weekItems = useMemo(() => {
    return (roadmap?.items || []).filter((it) => it.week_number === activeWeek);
  }, [roadmap, activeWeek]);

  const activeWeekPlan = useMemo(() => {
    return (roadmap?.weekly_plans || []).find((w) => w.week_number === activeWeek);
  }, [roadmap, activeWeek]);

  const activeWeekProgress = useMemo(() => {
    return (roadmap?.progress?.weekly_progress || []).find((w) => w.week_number === activeWeek);
  }, [roadmap, activeWeek]);

  const progress = roadmap?.progress || {};
  const upcomingTasks = progress.upcoming_tasks || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Personalized Skill Development Roadmap"
        description="Structured weekly and daily learning plan built from your skill gap analysis, target job requirements, and verified resources."
        badge="Feature #41"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Link to={roadmap?.id ? `/learning-progress?roadmapId=${roadmap.id}` : '/learning-progress'}>
              <Button type="button" variant="outline" size="sm" className="gap-1.5">
                <Sparkles className="h-3.5 w-3.5 text-teal-600" />
                Track Progress &amp; Analytics
              </Button>
            </Link>
            <Link to={roadmap?.id ? `/learning-assistant?roadmapId=${roadmap.id}` : '/learning-assistant'}>
              <Button type="button" variant="outline" size="sm" className="gap-1.5">
                <BookOpen className="h-3.5 w-3.5 text-teal-600" />
                Ask AI Tutor
              </Button>
            </Link>
          </div>
        }
      />

      {error && (
        <Alert variant="destructive">
          <AlertCircle className="h-4 w-4" />
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {/* Generator & Preferences Card */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center justify-between text-base">
            <span className="flex items-center gap-2">
              <Settings2 className="h-4 w-4 text-teal-600" />
              Configure Target Role &amp; Learning Preferences
            </span>
            {roadmap && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setShowPrefsEditor((v) => !v)}
              >
                {showPrefsEditor ? 'Hide Editor' : 'Edit Preferences'}
              </Button>
            )}
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {isLoadingOptions ? (
            <LoadingIndicator label="Loading resumes, jobs, and saved roadmaps..." />
          ) : (
            <>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-12 md:items-end">
                <div className="space-y-1.5 md:col-span-4">
                  <label htmlFor="rm-resume-select" className="text-xs font-medium text-slate-600">
                    Resume
                  </label>
                  <Select
                    id="rm-resume-select"
                    value={selectedResumeId}
                    onChange={(e) => setSelectedResumeId(e.target.value)}
                    disabled={resumes.length === 0 || isGenerating}
                  >
                    {resumes.length === 0 ? (
                      <option value="">No saved resumes found</option>
                    ) : (
                      resumes.map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.original_filename}
                        </option>
                      ))
                    )}
                  </Select>
                </div>

                <div className="space-y-1.5 md:col-span-4">
                  <label htmlFor="rm-job-select" className="text-xs font-medium text-slate-600">
                    Target Job Description
                  </label>
                  <Select
                    id="rm-job-select"
                    value={selectedJobId}
                    onChange={(e) => {
                      const nextId = e.target.value;
                      setSelectedJobId(nextId);
                      const jobObj = jobs.find((j) => j.id === nextId);
                      if (jobObj?.job_title) setCareerGoal(jobObj.job_title);
                    }}
                    disabled={jobs.length === 0 || isGenerating}
                  >
                    {jobs.length === 0 ? (
                      <option value="">No job descriptions found</option>
                    ) : (
                      jobs.map((j) => (
                        <option key={j.id} value={j.id}>
                          {j.job_title} — {j.company_name}
                        </option>
                      ))
                    )}
                  </Select>
                </div>

                <div className="space-y-1.5 md:col-span-4">
                  <label htmlFor="rm-career-goal" className="text-xs font-medium text-slate-600">
                    Career Goal
                  </label>
                  <Input
                    id="rm-career-goal"
                    value={careerGoal}
                    onChange={(e) => setCareerGoal(e.target.value)}
                    placeholder="e.g., Senior Backend Engineer"
                    disabled={isGenerating}
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5 items-end">
                <div className="space-y-1.5">
                  <label htmlFor="rm-daily-hours" className="text-xs font-medium text-slate-600">
                    Daily Hours (0.5–12h)
                  </label>
                  <Input
                    id="rm-daily-hours"
                    type="number"
                    min="0.5"
                    max="12"
                    step="0.5"
                    value={dailyHours}
                    onChange={(e) => setDailyHours(e.target.value)}
                    disabled={isGenerating}
                  />
                </div>

                <div className="space-y-1.5">
                  <label htmlFor="rm-weeks" className="text-xs font-medium text-slate-600">
                    Duration (Weeks)
                  </label>
                  <Input
                    id="rm-weeks"
                    type="number"
                    min="1"
                    max="24"
                    step="1"
                    value={totalWeeks}
                    onChange={(e) => setTotalWeeks(e.target.value)}
                    disabled={isGenerating}
                  />
                </div>

                <div className="space-y-1.5">
                  <label htmlFor="rm-skill-level" className="text-xs font-medium text-slate-600">
                    Current Skill Level
                  </label>
                  <Select
                    id="rm-skill-level"
                    value={skillLevel}
                    onChange={(e) => setSkillLevel(e.target.value)}
                    disabled={isGenerating}
                  >
                    {SKILL_LEVEL_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </Select>
                </div>

                <div className="space-y-1.5">
                  <label htmlFor="rm-method" className="text-xs font-medium text-slate-600">
                    Learning Method
                  </label>
                  <Select
                    id="rm-method"
                    value={learningMethod}
                    onChange={(e) => setLearningMethod(e.target.value)}
                    disabled={isGenerating}
                  >
                    {LEARNING_METHOD_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </Select>
                </div>

                <div className="flex gap-2">
                  {showPrefsEditor && roadmap ? (
                    <Button
                      type="button"
                      onClick={handleUpdatePreferences}
                      disabled={isGenerating}
                      className="w-full"
                    >
                      {isGenerating ? 'Saving...' : 'Save & Rebuild'}
                    </Button>
                  ) : (
                    <Button
                      type="button"
                      onClick={() => handleGenerate(false)}
                      disabled={!selectedResumeId || !selectedJobId || isGenerating}
                      className="w-full"
                    >
                      {isGenerating ? 'Generating...' : 'Generate Roadmap'}
                    </Button>
                  )}
                  {roadmap && (
                    <Button
                      type="button"
                      variant="outline"
                      onClick={handleRegenerateCurrent}
                      disabled={isGenerating}
                      title="Regenerate roadmap"
                    >
                      <RefreshCw className="h-4 w-4" />
                    </Button>
                  )}
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      {isGenerating && (
        <Card>
          <CardContent className="py-10">
            <LoadingIndicator label="Building personalized weekly sequence, exercises, and projects..." />
          </CardContent>
        </Card>
      )}

      {!isGenerating && !roadmap && (
        <EmptyState
          icon={Compass}
          title="Personalized Career Roadmap Ready"
          description="Select your resume, target job, and learning preferences above to generate a custom multi-week roadmap with verified resources and progress tracking."
        />
      )}

      {!isGenerating && roadmap && (
        <div className="space-y-6">
          {/* Overview + Progress + Upcoming Tasks */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
            <Card className="lg:col-span-7">
              <CardHeader className="pb-2">
                <CardTitle className="flex flex-wrap items-center justify-between gap-2 text-base">
                  <span className="flex items-center gap-2">
                    <Target className="h-4 w-4 text-teal-600" />
                    {roadmap.title}
                  </span>
                  <div className="flex items-center gap-1.5">
                    <Badge variant="outline">v{roadmap.version_number}</Badge>
                    <Badge
                      variant="outline"
                      className={
                        roadmap.ai_metadata?.ai_status === 'success'
                          ? 'border-teal-200 bg-teal-50 text-teal-800'
                          : 'border-slate-200 bg-slate-50 text-slate-700'
                      }
                    >
                      <Sparkles className="mr-1 h-3 w-3" />
                      {roadmap.ai_metadata?.ai_status === 'success'
                        ? `Ollama (${roadmap.ai_metadata?.model_used})`
                        : 'Structured Plan'}
                    </Badge>
                  </div>
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-4">
                <p className="text-xs leading-relaxed text-slate-600">{roadmap.description}</p>

                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 text-xs">
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
                    <span className="flex items-center gap-1 text-slate-500">
                      <Calendar className="h-3.5 w-3.5" /> Duration
                    </span>
                    <span className="mt-0.5 block text-base font-bold text-slate-900">
                      {roadmap.total_duration_weeks} weeks
                    </span>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
                    <span className="flex items-center gap-1 text-slate-500">
                      <Clock className="h-3.5 w-3.5" /> Total Effort
                    </span>
                    <span className="mt-0.5 block text-base font-bold text-slate-900">
                      {roadmap.estimated_total_hours}h
                    </span>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
                    <span className="text-slate-500">Daily Pace</span>
                    <span className="mt-0.5 block text-base font-bold text-slate-900">
                      {roadmap.daily_hours}h / day
                    </span>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
                    <span className="text-slate-500">Level</span>
                    <span className="mt-0.5 block text-base font-bold capitalize text-slate-900">
                      {roadmap.current_skill_level}
                    </span>
                  </div>
                </div>

                <div>
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-slate-700">Overall Roadmap Progress</span>
                    <span className="font-bold text-teal-700">
                      {Number(progress.completion_percentage || 0).toFixed(1)}% (
                      {progress.completed_items || 0}/{progress.total_items || 0} tasks ·{' '}
                      {progress.completed_hours || 0}h / {progress.total_estimated_hours || 0}h)
                    </span>
                  </div>
                  <div className="mt-1.5 h-2.5 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="h-full rounded-full bg-teal-600 transition-all"
                      style={{
                        width: `${Math.min(100, Math.max(0, Number(progress.completion_percentage || 0)))}%`,
                      }}
                    />
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card className="lg:col-span-5">
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  <ListChecks className="h-4 w-4 text-teal-600" />
                  Upcoming Tasks
                </CardTitle>
              </CardHeader>
              <CardContent>
                {upcomingTasks.length === 0 ? (
                  <p className="text-xs text-emerald-700 font-medium">
                    All roadmap tasks completed! Great work.
                  </p>
                ) : (
                  <ul className="space-y-2">
                    {upcomingTasks.map((task) => (
                      <li
                        key={task.id}
                        className="flex items-start justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50/70 p-2.5 text-xs"
                      >
                        <div className="min-w-0">
                          <p className="font-semibold text-slate-900 truncate">{task.title}</p>
                          <p className="text-[11px] text-slate-500">
                            Week {task.week_number} · {task.skill_name} · {task.estimated_hours}h
                          </p>
                        </div>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={updatingItemId === task.id}
                          onClick={() => handleToggleItem(task)}
                          className="shrink-0 h-7 px-2 text-[11px]"
                        >
                          Done
                        </Button>
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          </div>

          {/* Skills Learning Sequence & Verified Resources */}
          {roadmap.skills_to_learn?.length > 0 && (
            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="flex items-center justify-between text-base">
                  <span className="flex items-center gap-2">
                    <BookOpen className="h-4 w-4 text-teal-600" />
                    Prioritized Skills &amp; Verified Learning Resources
                  </span>
                  <Badge variant="outline">{roadmap.skills_to_learn.length} skills targeted</Badge>
                </CardTitle>
              </CardHeader>
              <CardContent className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                {roadmap.skills_to_learn.map((sk) => (
                  <div
                    key={sk.skill_name}
                    className="rounded-lg border border-slate-200 bg-white p-4 space-y-2.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h4 className="text-sm font-semibold text-slate-900">
                          {sk.sequence_order}. {sk.skill_name}
                        </h4>
                        <p className="text-[11px] text-slate-500">
                          {sk.gap_category} · {sk.current_proficiency || 'None'} →{' '}
                          {sk.target_proficiency || 'Intermediate'} · ~{sk.estimated_hours}h
                        </p>
                      </div>
                      <Badge variant="outline" className={PRIORITY_BADGE[sk.priority] || ''}>
                        {sk.priority} Priority
                      </Badge>
                    </div>

                    {sk.learning_objectives?.length > 0 && (
                      <ul className="list-disc space-y-1 pl-4 text-xs text-slate-600">
                        {sk.learning_objectives.map((obj, idx) => (
                          <li key={idx}>{obj}</li>
                        ))}
                      </ul>
                    )}

                    {sk.resources?.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {sk.resources.map((res, rIdx) =>
                          res.url ? (
                            <a
                              key={rIdx}
                              href={res.url}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 rounded-md border border-teal-200 bg-teal-50 px-2 py-1 text-[11px] font-medium text-teal-800 hover:bg-teal-100"
                            >
                              {res.title}
                              <ExternalLink className="h-3 w-3" />
                            </a>
                          ) : null
                        )}
                      </div>
                    )}

                    {sk.project_ideas?.length > 0 && (
                      <p className="rounded bg-slate-50 px-2.5 py-1.5 text-[11px] text-slate-700">
                        <span className="font-semibold">Project Idea:</span> {sk.project_ideas[0]}
                      </p>
                    )}
                  </div>
                ))}
              </CardContent>
            </Card>
          )}

          {/* Weekly Learning Plans & Interactive Tasks */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="flex flex-wrap items-center justify-between gap-2 text-base">
                <span className="flex items-center gap-2">
                  <Calendar className="h-4 w-4 text-teal-600" />
                  Weekly Learning Plans &amp; Daily Tasks
                </span>
                {activeWeekProgress && (
                  <Badge variant="outline">
                    Week {activeWeek}: {activeWeekProgress.completed_items}/
                    {activeWeekProgress.total_items} completed (
                    {activeWeekProgress.completion_percentage}%)
                  </Badge>
                )}
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              {/* Week Selector Tabs */}
              <div className="flex flex-wrap gap-2">
                {(roadmap.weekly_plans || []).map((wk) => {
                  const wkProg = (progress.weekly_progress || []).find(
                    (p) => p.week_number === wk.week_number
                  );
                  const isActive = wk.week_number === activeWeek;
                  return (
                    <button
                      key={wk.week_number}
                      type="button"
                      onClick={() => setActiveWeek(wk.week_number)}
                      className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                        isActive
                          ? 'border-teal-600 bg-teal-600 text-white'
                          : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                      }`}
                    >
                      Week {wk.week_number}
                      {wkProg ? ` (${wkProg.completion_percentage}%)` : ''}
                    </button>
                  );
                })}
              </div>

              {activeWeekPlan && (
                <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-4 space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-slate-900">{activeWeekPlan.theme}</h3>
                    <span className="text-xs text-slate-500">
                      Est. {activeWeekPlan.estimated_hours}h · Focus:{' '}
                      {(activeWeekPlan.focus_skills || []).join(', ')}
                    </span>
                  </div>
                  {activeWeekPlan.learning_objectives?.length > 0 && (
                    <ul className="list-disc space-y-0.5 pl-4 text-xs text-slate-600">
                      {activeWeekPlan.learning_objectives.map((obj, idx) => (
                        <li key={idx}>{obj}</li>
                      ))}
                    </ul>
                  )}
                  {activeWeekPlan.mini_project_title && (
                    <div className="rounded-md border border-amber-200 bg-amber-50/70 p-2.5 text-xs text-amber-900">
                      <span className="font-semibold">
                        Mini-Project — {activeWeekPlan.mini_project_title}:
                      </span>{' '}
                      {activeWeekPlan.mini_project_description}
                    </div>
                  )}
                </div>
              )}

              {/* Tasks for Active Week */}
              <div className="space-y-2.5">
                {weekItems.map((item) => {
                  const isDone = item.status === 'completed';
                  return (
                    <div
                      key={item.id}
                      className={`flex items-start justify-between gap-3 rounded-lg border p-3.5 transition ${
                        isDone
                          ? 'border-emerald-200 bg-emerald-50/40'
                          : 'border-slate-200 bg-white'
                      }`}
                    >
                      <div className="flex items-start gap-3 min-w-0">
                        <button
                          type="button"
                          onClick={() => handleToggleItem(item)}
                          disabled={updatingItemId === item.id}
                          aria-label={`Mark ${item.title} as ${isDone ? 'pending' : 'completed'}`}
                          className="mt-0.5 shrink-0 text-teal-600 hover:text-teal-700"
                        >
                          {isDone ? (
                            <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                          ) : (
                            <Circle className="h-5 w-5 text-slate-400" />
                          )}
                        </button>
                        <div className="space-y-1 min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span
                              className={`text-sm font-semibold ${
                                isDone ? 'line-through text-slate-500' : 'text-slate-900'
                              }`}
                            >
                              {item.title}
                            </span>
                            <Badge variant="outline" className="text-[11px]">
                              {ITEM_TYPE_LABEL[item.item_type] || item.item_type}
                            </Badge>
                            <Badge
                              variant="outline"
                              className={`text-[11px] ${PRIORITY_BADGE[item.priority] || ''}`}
                            >
                              {item.priority}
                            </Badge>
                          </div>
                          <p className="text-xs text-slate-600">{item.description}</p>
                          <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-500">
                            <span>Skill: {item.skill_name}</span>
                            <span>Est. {item.estimated_hours}h</span>
                            {item.resource_url && (
                              <a
                                href={item.resource_url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 font-medium text-teal-700 hover:underline"
                              >
                                Resource <ExternalLink className="h-3 w-3" />
                              </a>
                            )}
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </CardContent>
          </Card>

          {/* Final Portfolio Project */}
          {roadmap.final_portfolio_project && (
            <Card className="border-teal-200 bg-teal-50/30">
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center justify-between text-base">
                  <span className="flex items-center gap-2">
                    <Rocket className="h-4 w-4 text-teal-600" />
                    Final Portfolio Capstone: {roadmap.final_portfolio_project.title}
                  </span>
                  <Badge variant="outline" className="border-teal-200 bg-teal-50 text-teal-800">
                    Est. {roadmap.final_portfolio_project.estimated_hours}h
                  </Badge>
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                <p className="text-slate-700">{roadmap.final_portfolio_project.description}</p>
                {roadmap.final_portfolio_project.target_skills?.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-semibold text-slate-700">Target Skills:</span>
                    {roadmap.final_portfolio_project.target_skills.map((s) => (
                      <Badge key={s} variant="outline" className="bg-white">
                        {s}
                      </Badge>
                    ))}
                  </div>
                )}
                {roadmap.final_portfolio_project.deliverables?.length > 0 && (
                  <div>
                    <span className="font-semibold text-slate-700">Deliverables:</span>
                    <ul className="mt-1 list-disc space-y-1 pl-4 text-slate-600">
                      {roadmap.final_portfolio_project.deliverables.map((d, idx) => (
                        <li key={idx}>{d}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </CardContent>
            </Card>
          )}
        </div>
      )}

      {/* Saved Roadmaps (Resume Existing) */}
      {savedRoadmaps.length > 0 && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center gap-2 text-base">
              <FolderGit2 className="h-4 w-4 text-slate-600" />
              Resume Existing Roadmaps
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {savedRoadmaps.slice(0, 6).map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => handleResumeSaved(item.id)}
                className="flex w-full items-center justify-between rounded-lg border border-slate-200 bg-white px-3 py-2 text-left text-sm hover:bg-slate-50"
              >
                <div>
                  <span className="font-medium text-slate-900">{item.title}</span>
                  <span className="ml-2 text-xs text-slate-500">
                    {item.resume_filename} · {item.total_duration_weeks}w ({item.daily_hours}h/day)
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant="outline" className="border-teal-200 bg-teal-50 text-teal-800">
                    {Number(item.completion_percentage ?? 0).toFixed(1)}% done
                  </Badge>
                  <Badge variant="outline">v{item.version_number}</Badge>
                </div>
              </button>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
