import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  CheckCircle2,
  Filter,
  HelpCircle,
  Layers,
  Link2,
  RefreshCw,
  ShieldAlert,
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
  LoadingIndicator,
  Select,
} from '../components/ui';
import { getSavedResumes } from '../services/resumeService';
import { listJobDescriptions } from '../services/jobDescriptionService';
import { compareResumeAndJob } from '../services/jobMatchService';
import {
  analyzeSkillGaps,
  getSkillGapById,
  listSkillGapAnalyses,
  regenerateSkillGap,
} from '../services/skillGapService';

const GAP_CATEGORY_OPTIONS = [
  'All',
  'Strong Match',
  'Needs Improvement',
  'Missing Skill',
  'Related Skill',
  'Not Verifiable',
];

const PRIORITY_OPTIONS = ['All', 'Critical', 'High', 'Medium', 'Low'];

const GAP_BADGE_CLASS = {
  'Strong Match': 'border-emerald-200 bg-emerald-50 text-emerald-800',
  'Needs Improvement': 'border-amber-200 bg-amber-50 text-amber-800',
  'Missing Skill': 'border-rose-200 bg-rose-50 text-rose-800',
  'Related Skill': 'border-sky-200 bg-sky-50 text-sky-800',
  'Not Verifiable': 'border-slate-200 bg-slate-100 text-slate-700',
};

const PRIORITY_BADGE_CLASS = {
  Critical: 'border-rose-300 bg-rose-100 text-rose-900',
  High: 'border-orange-200 bg-orange-50 text-orange-800',
  Medium: 'border-amber-200 bg-amber-50 text-amber-800',
  Low: 'border-slate-200 bg-slate-100 text-slate-700',
};

function SkillGapCard({ item }) {
  return (
    <Card className="border-slate-200">
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <CardTitle className="text-base text-slate-900">{item.skill_name}</CardTitle>
            <p className="mt-0.5 text-xs text-slate-500">
              {item.skill_category} · Importance: {item.requirement_importance}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge variant="outline" className={PRIORITY_BADGE_CLASS[item.priority] || ''}>
              {item.priority} Priority
            </Badge>
            <Badge variant="outline" className={GAP_BADGE_CLASS[item.gap_category] || ''}>
              {item.gap_category}
            </Badge>
          </div>
        </div>
      </CardHeader>
      <CardContent className="space-y-3 text-sm">
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3 text-xs">
          <div className="rounded-md border border-slate-100 bg-slate-50 p-2.5">
            <span className="block text-slate-500">Demonstrated Proficiency</span>
            <span className="font-semibold text-slate-900">
              {item.candidate_proficiency || 'None'}
            </span>
          </div>
          <div className="rounded-md border border-slate-100 bg-slate-50 p-2.5">
            <span className="block text-slate-500">Expected Proficiency</span>
            <span className="font-semibold text-slate-900">
              {item.expected_proficiency || 'Unspecified'}
            </span>
          </div>
          <div className="rounded-md border border-slate-100 bg-slate-50 p-2.5">
            <span className="block text-slate-500">Analysis Confidence</span>
            <span className="font-semibold text-slate-900">
              {Math.round((item.confidence || 0) * 100)}%
            </span>
          </div>
        </div>

        <p className="text-xs leading-relaxed text-slate-700">{item.gap_explanation}</p>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 text-xs">
          <div className="rounded-md border border-slate-100 bg-slate-50/70 p-2.5">
            <span className="block font-semibold text-slate-700">Resume Evidence</span>
            {item.resume_evidence?.length > 0 ? (
              <ul className="mt-1 list-disc space-y-1 pl-4 text-teal-800">
                {item.resume_evidence.map((ev, idx) => (
                  <li key={idx}>{ev}</li>
                ))}
              </ul>
            ) : (
              <p className="mt-1 text-slate-400">No supporting resume evidence found.</p>
            )}
          </div>

          <div className="rounded-md border border-slate-100 bg-slate-50/70 p-2.5">
            <span className="block font-semibold text-slate-700">Job Description Evidence</span>
            {item.job_evidence?.length > 0 ? (
              <ul className="mt-1 list-disc space-y-1 pl-4 text-slate-700">
                {item.job_evidence.map((ev, idx) => (
                  <li key={idx}>{ev}</li>
                ))}
              </ul>
            ) : (
              <p className="mt-1 text-slate-400">No explicit job evidence recorded.</p>
            )}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

export function SkillGapPage() {
  const [resumes, setResumes] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [savedAnalyses, setSavedAnalyses] = useState([]);
  const [selectedResumeId, setSelectedResumeId] = useState('');
  const [selectedJobId, setSelectedJobId] = useState('');
  const [analysis, setAnalysis] = useState(null);

  const [gapFilter, setGapFilter] = useState('All');
  const [priorityFilter, setPriorityFilter] = useState('All');

  const [isLoadingOptions, setIsLoadingOptions] = useState(true);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    async function loadInitialData() {
      setIsLoadingOptions(true);
      setError('');
      try {
        const [resumesRes, jobsRes, analysesRes] = await Promise.all([
          getSavedResumes().catch(() => ({ data: [] })),
          listJobDescriptions().catch(() => ({ data: [] })),
          listSkillGapAnalyses().catch(() => ({ data: [] })),
        ]);
        if (!active) return;
        const resumeList = resumesRes?.data || [];
        const jobList = jobsRes?.data || [];
        setResumes(resumeList);
        setJobs(jobList);
        setSavedAnalyses(analysesRes?.data || []);
        if (resumeList.length > 0) setSelectedResumeId(resumeList[0].id);
        if (jobList.length > 0) setSelectedJobId(jobList[0].id);
      } catch (err) {
        if (active) setError(err.message || 'Failed to load resumes and job descriptions.');
      } finally {
        if (active) setIsLoadingOptions(false);
      }
    }
    loadInitialData();
    return () => {
      active = false;
    };
  }, []);

  async function handleAnalyze(regenerate = false) {
    if (!selectedResumeId || !selectedJobId) {
      setError('Please select both a resume and a job description.');
      return;
    }
    setIsAnalyzing(true);
    setError('');
    try {
      // Ensure Feature #39 match result exists and reuse its ID
      const matchRes = await compareResumeAndJob({
        resumeId: selectedResumeId,
        jobDescriptionId: selectedJobId,
        regenerate: false,
      });
      const matchResultId = matchRes?.data?.id || null;

      const response = await analyzeSkillGaps({
        resumeId: selectedResumeId,
        jobDescriptionId: selectedJobId,
        matchResultId,
        regenerate,
        useAi: true,
      });
      setAnalysis(response.data);
      const listRes = await listSkillGapAnalyses().catch(() => null);
      if (listRes?.data) setSavedAnalyses(listRes.data);
    } catch (err) {
      setError(err.message || 'Failed to run skill gap analysis.');
    } finally {
      setIsAnalyzing(false);
    }
  }

  async function handleRegenerateCurrent() {
    if (!analysis?.id) return;
    setIsAnalyzing(true);
    setError('');
    try {
      const response = await regenerateSkillGap(analysis.id, true);
      setAnalysis(response.data);
      const listRes = await listSkillGapAnalyses().catch(() => null);
      if (listRes?.data) setSavedAnalyses(listRes.data);
    } catch (err) {
      setError(err.message || 'Failed to regenerate skill gap analysis.');
    } finally {
      setIsAnalyzing(false);
    }
  }

  async function handleLoadSaved(analysisId) {
    setIsAnalyzing(true);
    setError('');
    try {
      const response = await getSkillGapById(analysisId);
      setAnalysis(response.data);
      setSelectedResumeId(response.data.resume_id);
      setSelectedJobId(response.data.job_description_id);
    } catch (err) {
      setError(err.message || 'Failed to load saved skill gap analysis.');
    } finally {
      setIsAnalyzing(false);
    }
  }

  const filteredItems = useMemo(() => {
    const items = analysis?.items || [];
    return items.filter((item) => {
      const gapMatch = gapFilter === 'All' || item.gap_category === gapFilter;
      const prioMatch = priorityFilter === 'All' || item.priority === priorityFilter;
      return gapMatch && prioMatch;
    });
  }, [analysis, gapFilter, priorityFilter]);

  const summary = analysis?.summary || {};

  return (
    <div className="space-y-6">
      <PageHeader
        title="Skill Gap Analysis"
        description="Detailed comparison of candidate resume evidence against target job skill requirements."
        badge="Feature #40"
      />

      {error && (
        <Alert variant="destructive">
          <AlertCircle className="h-4 w-4" />
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {/* Selection Controls */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Select Candidate Resume &amp; Target Job</CardTitle>
        </CardHeader>
        <CardContent>
          {isLoadingOptions ? (
            <LoadingIndicator label="Loading analyzed resumes and job descriptions..." />
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-12 md:items-end">
              <div className="space-y-1.5 md:col-span-5">
                <label htmlFor="gap-resume-selector" className="text-xs font-medium text-slate-600">
                  Analyzed Resume
                </label>
                <Select
                  id="gap-resume-selector"
                  value={selectedResumeId}
                  onChange={(e) => setSelectedResumeId(e.target.value)}
                  disabled={resumes.length === 0 || isAnalyzing}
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

              <div className="space-y-1.5 md:col-span-5">
                <label htmlFor="gap-job-selector" className="text-xs font-medium text-slate-600">
                  Job Description
                </label>
                <Select
                  id="gap-job-selector"
                  value={selectedJobId}
                  onChange={(e) => setSelectedJobId(e.target.value)}
                  disabled={jobs.length === 0 || isAnalyzing}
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

              <div className="flex gap-2 md:col-span-2">
                <Button
                  type="button"
                  onClick={() => handleAnalyze(false)}
                  disabled={!selectedResumeId || !selectedJobId || isAnalyzing}
                  className="w-full"
                >
                  {isAnalyzing ? 'Analyzing...' : 'Analyze Gaps'}
                </Button>
                {analysis && (
                  <Button
                    type="button"
                    variant="outline"
                    onClick={handleRegenerateCurrent}
                    disabled={isAnalyzing}
                    title="Regenerate skill gap analysis"
                  >
                    <RefreshCw className="h-4 w-4" />
                  </Button>
                )}
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {isAnalyzing && (
        <Card>
          <CardContent className="py-10">
            <LoadingIndicator label="Evaluating skill proficiencies, evidence, and gaps..." />
          </CardContent>
        </Card>
      )}

      {!isAnalyzing && !analysis && (
        <EmptyState
          icon={TrendingUp}
          title="Skill Gap Diagnostics Ready"
          description="Select an analyzed resume and a job description above, then click Analyze Gaps to inspect strong matches, improvements, and missing skills."
        />
      )}

      {!isAnalyzing && analysis && (
        <div className="space-y-6">
          {/* Summary & Priority Breakdown */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center justify-between text-base">
                  <span className="flex items-center gap-2">
                    <Layers className="h-4 w-4 text-slate-600" />
                    Skill Gap Summary
                  </span>
                  <Badge variant="outline">v{analysis.version_number}</Badge>
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                <p className="text-xs text-slate-600">
                  {analysis.resume_filename} vs {analysis.job_title}{' '}
                  {analysis.company_name ? `(${analysis.company_name})` : ''}
                </p>
                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 text-xs">
                  <div className="rounded-md border border-slate-200 bg-slate-50 p-2.5">
                    <span className="block text-slate-500">Total Required</span>
                    <span className="text-lg font-bold text-slate-900">
                      {summary.total_required_skills || 0}
                    </span>
                  </div>
                  <div className="rounded-md bg-emerald-50 p-2.5 text-emerald-900">
                    <span className="flex items-center gap-1 text-emerald-700">
                      <CheckCircle2 className="h-3.5 w-3.5" /> Strong Matches
                    </span>
                    <span className="text-lg font-bold">{summary.strong_match_count || 0}</span>
                  </div>
                  <div className="rounded-md bg-amber-50 p-2.5 text-amber-900">
                    <span className="flex items-center gap-1 text-amber-700">
                      <TrendingUp className="h-3.5 w-3.5" /> Needs Improvement
                    </span>
                    <span className="text-lg font-bold">{summary.needs_improvement_count || 0}</span>
                  </div>
                  <div className="rounded-md bg-rose-50 p-2.5 text-rose-900">
                    <span className="flex items-center gap-1 text-rose-700">
                      <ShieldAlert className="h-3.5 w-3.5" /> Missing Skills
                    </span>
                    <span className="text-lg font-bold">{summary.missing_count || 0}</span>
                  </div>
                  <div className="rounded-md bg-sky-50 p-2.5 text-sky-900">
                    <span className="flex items-center gap-1 text-sky-700">
                      <Link2 className="h-3.5 w-3.5" /> Related Skills
                    </span>
                    <span className="text-lg font-bold">{summary.related_count || 0}</span>
                  </div>
                  <div className="rounded-md bg-slate-100 p-2.5 text-slate-800">
                    <span className="flex items-center gap-1 text-slate-600">
                      <HelpCircle className="h-3.5 w-3.5" /> Unverifiable
                    </span>
                    <span className="text-lg font-bold">{summary.not_verifiable_count || 0}</span>
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="flex items-center gap-2 text-base">
                  <ShieldAlert className="h-4 w-4 text-slate-600" />
                  Skill Gap Breakdown by Priority
                </CardTitle>
              </CardHeader>
              <CardContent className="grid grid-cols-2 gap-3 text-xs">
                <div className="rounded-lg border border-rose-200 bg-rose-50/70 p-3">
                  <span className="block font-medium text-rose-800">Critical Priority</span>
                  <span className="mt-1 block text-2xl font-bold text-rose-900">
                    {summary.critical_priority_count || 0}
                  </span>
                  <span className="text-[11px] text-rose-700">Mandatory requirements</span>
                </div>
                <div className="rounded-lg border border-orange-200 bg-orange-50/70 p-3">
                  <span className="block font-medium text-orange-800">High Priority</span>
                  <span className="mt-1 block text-2xl font-bold text-orange-900">
                    {summary.high_priority_count || 0}
                  </span>
                  <span className="text-[11px] text-orange-700">Important skill gaps</span>
                </div>
                <div className="rounded-lg border border-amber-200 bg-amber-50/70 p-3">
                  <span className="block font-medium text-amber-800">Medium Priority</span>
                  <span className="mt-1 block text-2xl font-bold text-amber-900">
                    {summary.medium_priority_count || 0}
                  </span>
                  <span className="text-[11px] text-amber-700">Useful preferred skills</span>
                </div>
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                  <span className="block font-medium text-slate-700">Low Priority</span>
                  <span className="mt-1 block text-2xl font-bold text-slate-900">
                    {summary.low_priority_count || 0}
                  </span>
                  <span className="text-[11px] text-slate-500">Optional or unspecified</span>
                </div>
              </CardContent>
            </Card>
          </div>

          {/* Filters */}
          <Card>
            <CardContent className="flex flex-wrap items-center justify-between gap-4 py-4">
              <div className="flex items-center gap-2 text-sm font-medium text-slate-700">
                <Filter className="h-4 w-4 text-slate-500" />
                <span>Filter Skill Cards ({filteredItems.length} of {analysis.items?.length || 0})</span>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <div className="flex items-center gap-2">
                  <label htmlFor="filter-gap-category" className="text-xs text-slate-600">
                    Gap Category:
                  </label>
                  <Select
                    id="filter-gap-category"
                    value={gapFilter}
                    onChange={(e) => setGapFilter(e.target.value)}
                    className="w-44"
                  >
                    {GAP_CATEGORY_OPTIONS.map((opt) => (
                      <option key={opt} value={opt}>
                        {opt}
                      </option>
                    ))}
                  </Select>
                </div>
                <div className="flex items-center gap-2">
                  <label htmlFor="filter-priority" className="text-xs text-slate-600">
                    Priority:
                  </label>
                  <Select
                    id="filter-priority"
                    value={priorityFilter}
                    onChange={(e) => setPriorityFilter(e.target.value)}
                    className="w-36"
                  >
                    {PRIORITY_OPTIONS.map((opt) => (
                      <option key={opt} value={opt}>
                        {opt}
                      </option>
                    ))}
                  </Select>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Detailed Skill Cards */}
          {filteredItems.length === 0 ? (
            <Card>
              <CardContent className="py-8 text-center text-sm text-slate-500">
                No skills match the selected filters.
              </CardContent>
            </Card>
          ) : (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              {filteredItems.map((item) => (
                <SkillGapCard key={item.id || item.skill_name} item={item} />
              ))}
            </div>
          )}
        </div>
      )}

      {/* Recent Saved Skill Gap Analyses */}
      {savedAnalyses.length > 0 && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-base">Recent Skill Gap Analyses</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {savedAnalyses.slice(0, 5).map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => handleLoadSaved(item.id)}
                className="flex w-full items-center justify-between rounded-lg border border-slate-200 bg-white px-3 py-2 text-left text-sm hover:bg-slate-50"
              >
                <div>
                  <span className="font-medium text-slate-900">
                    {item.job_title || 'Job'} {item.company_name ? `(${item.company_name})` : ''}
                  </span>
                  <span className="ml-2 text-xs text-slate-500">{item.resume_filename}</span>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant="outline">
                    {item.summary?.missing_count || 0} missing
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
