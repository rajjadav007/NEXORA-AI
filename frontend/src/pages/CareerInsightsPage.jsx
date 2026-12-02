import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  Award,
  BarChart3,
  Briefcase,
  CheckCircle2,
  Compass,
  FolderGit2,
  GitCompare,
  HelpCircle,
  Layers,
  Lightbulb,
  ListChecks,
  RefreshCw,
  Rocket,
  Sparkles,
  Target,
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
} from '../components/ui';
import {
  analyzeCareerInsights,
  compareCareerPaths,
  getCareerContext,
  getCareerInsightById,
  getLatestCareerInsight,
  listCareerInsightHistory,
  regenerateCareerInsight,
} from '../services/careerInsightsService';

const INSIGHT_SECTIONS = [
  { key: 'current_career_strengths', label: 'Current Strengths', tone: 'emerald' },
  { key: 'missing_qualifications', label: 'Missing Qualifications', tone: 'rose' },
  { key: 'most_valuable_skills_to_develop', label: 'High-Value Skills', tone: 'teal' },
  { key: 'suitable_entry_level_opportunities', label: 'Entry-Level Opportunities', tone: 'sky' },
  { key: 'career_growth_opportunities', label: 'Growth Opportunities', tone: 'indigo' },
  { key: 'portfolio_improvement_suggestions', label: 'Portfolio Suggestions', tone: 'amber' },
  { key: 'interview_preparation_recommendations', label: 'Interview Prep', tone: 'violet' },
];

function scoreTone(score) {
  if (score >= 75) return 'bg-emerald-500';
  if (score >= 50) return 'bg-teal-500';
  if (score >= 30) return 'bg-amber-500';
  return 'bg-rose-500';
}

export function CareerInsightsPage() {
  const [context, setContext] = useState(null);
  const [history, setHistory] = useState([]);
  const [analysis, setAnalysis] = useState(null);
  const [comparison, setComparison] = useState(null);

  const [selectedResumeId, setSelectedResumeId] = useState('');
  const [targetRole, setTargetRole] = useState('');
  const [careerGoal, setCareerGoal] = useState('');
  const [compareSelection, setCompareSelection] = useState(['AI Engineer', 'Generative AI Engineer']);
  const [showMethodology, setShowMethodology] = useState(false);
  const [activeActionTab, setActiveActionTab] = useState('skills_to_learn');

  const [isLoading, setIsLoading] = useState(true);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [isComparing, setIsComparing] = useState(false);
  const [error, setError] = useState('');
  const [statusMessage, setStatusMessage] = useState('');

  useEffect(() => {
    let active = true;
    async function loadInitial() {
      setIsLoading(true);
      setError('');
      try {
        const [ctxRes, histRes] = await Promise.all([
          getCareerContext().catch(() => null),
          listCareerInsightHistory().catch(() => ({ data: [] })),
        ]);
        if (!active) return;

        const ctxData = ctxRes?.data || null;
        setContext(ctxData);
        setHistory(histRes?.data || []);

        if (ctxData?.primary_resume_id) {
          setSelectedResumeId(ctxData.primary_resume_id);
        }
        if (ctxData?.career_preferences?.career_goal) {
          setCareerGoal(ctxData.career_preferences.career_goal);
        }

        const latestRes = await getLatestCareerInsight().catch(() => null);
        if (active && latestRes?.data) {
          setAnalysis(latestRes.data);
          const topTwo = (latestRes.data.recommended_paths || []).slice(0, 2).map((p) => p.role);
          if (topTwo.length >= 2) {
            setCompareSelection(topTwo);
          }
        }
      } catch (err) {
        if (active) setError(err.message || 'Failed to load Career Intelligence data.');
      } finally {
        if (active) setIsLoading(false);
      }
    }
    loadInitial();
    return () => {
      active = false;
    };
  }, []);

  async function handleAnalyze(forceRegenerate = false) {
    setIsAnalyzing(true);
    setError('');
    setStatusMessage('');
    try {
      const res = await analyzeCareerInsights({
        resume_id: selectedResumeId || null,
        target_role: targetRole.trim() || null,
        career_goal: careerGoal.trim() || null,
        force_regenerate: forceRegenerate,
      });
      setAnalysis(res.data);
      setStatusMessage(
        res.cached
          ? 'Loaded cached Career Intelligence analysis (no context changes detected).'
          : 'Generated fresh Career Intelligence analysis.'
      );
      const histRes = await listCareerInsightHistory().catch(() => ({ data: [] }));
      setHistory(histRes?.data || []);
    } catch (err) {
      setError(err.message || 'Failed to generate career insights.');
    } finally {
      setIsAnalyzing(false);
    }
  }

  async function handleRegenerate() {
    if (!analysis?.id) {
      await handleAnalyze(true);
      return;
    }
    setIsAnalyzing(true);
    setError('');
    setStatusMessage('');
    try {
      const res = await regenerateCareerInsight(analysis.id);
      setAnalysis(res.data);
      setStatusMessage(`Regenerated analysis (version v${res.data.version_number}).`);
      const histRes = await listCareerInsightHistory().catch(() => ({ data: [] }));
      setHistory(histRes?.data || []);
    } catch (err) {
      setError(err.message || 'Failed to regenerate analysis.');
    } finally {
      setIsAnalyzing(false);
    }
  }

  async function handleSelectHistory(analysisId) {
    if (!analysisId) return;
    setError('');
    try {
      const res = await getCareerInsightById(analysisId);
      setAnalysis(res.data);
    } catch (err) {
      setError(err.message || 'Failed to load selected analysis.');
    }
  }

  function toggleCompareRole(role) {
    setCompareSelection((prev) => {
      if (prev.includes(role)) {
        return prev.filter((r) => r !== role);
      }
      if (prev.length >= 4) {
        return [...prev.slice(1), role];
      }
      return [...prev, role];
    });
  }

  async function handleCompare() {
    if (compareSelection.length < 2) {
      setError('Select at least 2 career roles to compare.');
      return;
    }
    setIsComparing(true);
    setError('');
    try {
      const res = await compareCareerPaths(compareSelection, selectedResumeId || null);
      setComparison(res.data);
    } catch (err) {
      setError(err.message || 'Failed to compare career paths.');
    } finally {
      setIsComparing(false);
    }
  }

  const readiness = analysis?.readiness;
  const paths = analysis?.recommended_paths || [];
  const market = analysis?.job_market_insights;
  const roadmapRecs = analysis?.roadmap_recommendations;
  const insights = analysis?.personalized_insights || {};
  const aiMeta = analysis?.analysis_metadata || {};

  const actionTabs = useMemo(
    () => [
      { key: 'skills_to_learn', label: 'Skills', items: roadmapRecs?.skills_to_learn || [] },
      { key: 'projects_to_build', label: 'Projects', items: roadmapRecs?.projects_to_build || [] },
      { key: 'certifications_to_consider', label: 'Certifications', items: roadmapRecs?.certifications_to_consider || [] },
      { key: 'assessments_to_complete', label: 'Assessments', items: roadmapRecs?.assessments_to_complete || [] },
      { key: 'interview_preparation_tasks', label: 'Interview Prep', items: roadmapRecs?.interview_preparation_tasks || [] },
      { key: 'job_application_targets', label: 'Job Targets', items: roadmapRecs?.job_application_targets || [] },
    ],
    [roadmapRecs]
  );

  if (isLoading) {
    return (
      <div className="py-16 flex justify-center">
        <LoadingIndicator label="Loading Career Intelligence workspace..." />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Career Insights & Recommendations"
        description="Unified career intelligence engine combining your resume, skills, assessments, mock interviews, roadmap progress, and live job data."
        badge="Phase 7 · Feature #48"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="outline"
              onClick={handleRegenerate}
              disabled={isAnalyzing}
            >
              <RefreshCw className={`h-4 w-4 mr-1.5 ${isAnalyzing ? 'animate-spin' : ''}`} />
              Regenerate
            </Button>
            <Button onClick={() => handleAnalyze(false)} disabled={isAnalyzing}>
              <Sparkles className="h-4 w-4 mr-1.5" />
              {isAnalyzing ? 'Analyzing...' : 'Generate Insights'}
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

      {statusMessage && (
        <Alert>
          <CheckCircle2 className="h-4 w-4 text-teal-600" />
          <AlertDescription>{statusMessage}</AlertDescription>
        </Alert>
      )}

      {/* Configuration & Context Bar */}
      <Card>
        <CardContent className="pt-5">
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">
                Primary Resume
              </label>
              <Select
                value={selectedResumeId}
                onChange={(e) => setSelectedResumeId(e.target.value)}
              >
                <option value="">Auto-select latest resume</option>
                {(context?.resumes || []).map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.filename}
                  </option>
                ))}
              </Select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">
                Target Role
              </label>
              <Select
                value={targetRole}
                onChange={(e) => setTargetRole(e.target.value)}
              >
                <option value="">All Recommended Roles</option>
                {(context?.supported_roles || []).map((role) => (
                  <option key={role} value={role}>
                    {role}
                  </option>
                ))}
              </Select>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">
                Career Goal (Custom)
              </label>
              <Input
                value={careerGoal}
                onChange={(e) => setCareerGoal(e.target.value)}
                placeholder="e.g., Generative AI Engineer"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-600 mb-1">
                Analysis History ({history.length})
              </label>
              <Select
                value={analysis?.id || ''}
                onChange={(e) => handleSelectHistory(e.target.value)}
              >
                <option value="">Select saved version...</option>
                {history.map((h) => (
                  <option key={h.id} value={h.id}>
                    v{h.version_number} · {Math.round(h.overall_readiness_score)}% · {h.top_recommended_role || 'General'}
                  </option>
                ))}
              </Select>
            </div>
          </div>

          {context && (
            <div className="mt-4 flex flex-wrap gap-2 text-xs text-slate-600">
              <Badge variant="outline">Tech Skills: {context.technical_skills_count}</Badge>
              <Badge variant="outline">Projects: {context.projects_count}</Badge>
              <Badge variant="outline">Experience: {context.experience_count}</Badge>
              <Badge variant="outline">Assessments: {context.assessments_completed}</Badge>
              <Badge variant="outline">Mock Interviews: {context.interviews_completed}</Badge>
              <Badge variant="outline">Tracked Jobs: {context.job_descriptions_count}</Badge>
              <Badge variant="outline">Applications: {context.applications_count}</Badge>
            </div>
          )}
        </CardContent>
      </Card>

      {!analysis ? (
        <EmptyState
          icon={Compass}
          title="No Career Intelligence Report Generated Yet"
          description="Click 'Generate Insights' above to compute your explainable career readiness score, match career paths, and inspect job market observations."
          action={
            <Button onClick={() => handleAnalyze(false)} disabled={isAnalyzing}>
              <Sparkles className="h-4 w-4 mr-1.5" />
              Generate Career Insights
            </Button>
          }
        />
      ) : (
        <>
          {/* Executive Summary & AI Mode Banner */}
          <Card className="border-teal-200 bg-gradient-to-r from-teal-50/60 to-white">
            <CardContent className="pt-5 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <Badge className="bg-teal-600 text-white">
                    {readiness?.readiness_level}
                  </Badge>
                  <Badge variant="outline">
                    {aiMeta.ai_status === 'ollama_enhanced'
                      ? `AI Enhanced (${aiMeta.model})`
                      : 'Deterministic Evidence Mode'}
                  </Badge>
                  <span className="text-xs text-slate-500">v{analysis.version_number}</span>
                </div>
                <p className="text-sm text-slate-800 font-medium">
                  {insights.executive_summary}
                </p>
              </div>
              <div className="shrink-0 text-right">
                <div className="text-3xl font-bold text-slate-900">
                  {readiness?.overall_score ?? 0}
                  <span className="text-base font-normal text-slate-500">/100</span>
                </div>
                <div className="text-xs text-slate-500">Career Readiness Score</div>
              </div>
            </CardContent>
          </Card>

          {/* 1. Career Readiness Breakdown */}
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle className="flex items-center gap-2 text-base">
                <BarChart3 className="h-4 w-4 text-teal-600" />
                Career Readiness Breakdown (Explainable Scoring)
              </CardTitle>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setShowMethodology((v) => !v)}
              >
                <HelpCircle className="h-4 w-4 mr-1" />
                {showMethodology ? 'Hide Methodology' : 'Methodology'}
              </Button>
            </CardHeader>
            <CardContent className="space-y-4">
              {showMethodology && (
                <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-xs text-slate-700">
                  {readiness?.methodology_summary}
                </div>
              )}

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {(readiness?.categories || []).map((cat) => (
                  <div
                    key={cat.category}
                    className="rounded-lg border border-slate-200 p-3 space-y-1.5"
                  >
                    <div className="flex items-center justify-between text-sm">
                      <span className="font-semibold text-slate-800">
                        {cat.label}{' '}
                        <span className="text-xs font-normal text-slate-500">
                          ({Math.round(cat.weight * 100)}%)
                        </span>
                      </span>
                      <span className="font-bold text-slate-900">{cat.score}/100</span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden">
                      <div
                        className={`h-full rounded-full ${scoreTone(cat.score)}`}
                        style={{ width: `${Math.min(100, Math.max(0, cat.score))}%` }}
                      />
                    </div>
                    <p className="text-xs text-slate-600">{cat.explanation}</p>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>

          {/* 2. Recommended Career Paths */}
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle className="flex items-center gap-2 text-base">
                <Target className="h-4 w-4 text-teal-600" />
                Recommended Career Paths
              </CardTitle>
              <Button
                variant="outline"
                size="sm"
                onClick={handleCompare}
                disabled={isComparing || compareSelection.length < 2}
              >
                <GitCompare className="h-4 w-4 mr-1.5" />
                {isComparing ? 'Comparing...' : `Compare Selected (${compareSelection.length})`}
              </Button>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                {paths.map((p) => {
                  const selected = compareSelection.includes(p.role);
                  return (
                    <div
                      key={p.role}
                      className={`rounded-xl border p-4 space-y-3 transition ${
                        selected ? 'border-teal-500 bg-teal-50/30' : 'border-slate-200 bg-white'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <h3 className="font-semibold text-slate-900">{p.role}</h3>
                          <p className="text-xs text-slate-500">{p.required_experience}</p>
                        </div>
                        <div className="flex items-center gap-2">
                          <Badge className="bg-slate-900 text-white">
                            {p.match_percentage}% Match
                          </Badge>
                          <Button
                            size="sm"
                            variant={selected ? 'default' : 'outline'}
                            onClick={() => toggleCompareRole(p.role)}
                          >
                            {selected ? 'Selected' : 'Compare'}
                          </Button>
                        </div>
                      </div>

                      <ul className="text-xs text-slate-700 space-y-1 list-disc pl-4">
                        {p.reasons_for_recommendation.map((r, idx) => (
                          <li key={idx}>{r}</li>
                        ))}
                      </ul>

                      <div className="grid grid-cols-2 gap-2 text-xs">
                        <div>
                          <span className="font-semibold text-emerald-700 block mb-1">
                            Relevant Skills ({p.relevant_existing_skills.length})
                          </span>
                          <div className="flex flex-wrap gap-1">
                            {p.relevant_existing_skills.slice(0, 6).map((s) => (
                              <Badge key={s} variant="outline" className="text-[11px]">
                                {s}
                              </Badge>
                            ))}
                            {p.relevant_existing_skills.length === 0 && (
                              <span className="text-slate-400">None matched yet</span>
                            )}
                          </div>
                        </div>
                        <div>
                          <span className="font-semibold text-rose-700 block mb-1">
                            Missing Skills ({p.missing_skills.length})
                          </span>
                          <div className="flex flex-wrap gap-1">
                            {p.missing_skills.slice(0, 6).map((s) => (
                              <Badge key={s} variant="outline" className="text-[11px] border-rose-200 text-rose-700">
                                {s}
                              </Badge>
                            ))}
                            {p.missing_skills.length === 0 && (
                              <span className="text-emerald-600">All core skills covered</span>
                            )}
                          </div>
                        </div>
                      </div>

                      <div className="text-xs text-slate-600 border-t border-slate-100 pt-2">
                        <span className="font-semibold text-slate-700">Recommended Project: </span>
                        {p.recommended_projects[0] || 'N/A'}
                      </div>
                    </div>
                  );
                })}
              </div>
            </CardContent>
          </Card>

          {/* 3. Career Comparison Matrix */}
          {comparison && (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <GitCompare className="h-4 w-4 text-teal-600" />
                  Career Path Comparison
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                <p className="text-sm text-slate-700">{comparison.summary}</p>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left border-collapse">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-500">
                        <th className="py-2 pr-4">Role</th>
                        <th className="py-2 pr-4">Match %</th>
                        <th className="py-2 pr-4">Role Readiness</th>
                        <th className="py-2 pr-4">Learning Effort</th>
                        <th className="py-2 pr-4">DB Opportunities</th>
                        <th className="py-2 pr-4">Skill Gaps</th>
                      </tr>
                    </thead>
                    <tbody>
                      {comparison.compared_roles.map((row) => (
                        <tr key={row.role} className="border-b border-slate-100">
                          <td className="py-2.5 pr-4 font-semibold text-slate-900">{row.role}</td>
                          <td className="py-2.5 pr-4">{row.match_percentage}%</td>
                          <td className="py-2.5 pr-4">{row.career_readiness}/100</td>
                          <td className="py-2.5 pr-4">
                            ~{row.learning_effort_hours}h ({row.learning_effort_weeks}w)
                          </td>
                          <td className="py-2.5 pr-4">{row.available_opportunities}</td>
                          <td className="py-2.5 pr-4 text-rose-700">
                            {row.skill_gaps.slice(0, 5).join(', ') || 'None'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          )}

          {/* 4. Personalized Career Insights */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Lightbulb className="h-4 w-4 text-teal-600" />
                Personalized Career Insights
              </CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {INSIGHT_SECTIONS.map((sec) => {
                const list = insights[sec.key] || [];
                return (
                  <div key={sec.key} className="rounded-lg border border-slate-200 p-3 space-y-2">
                    <h4 className="text-sm font-semibold text-slate-800">{sec.label}</h4>
                    {list.length === 0 ? (
                      <p className="text-xs text-slate-400">No items identified yet.</p>
                    ) : (
                      <div className="space-y-2">
                        {list.map((item, idx) => (
                          <div key={idx} className="rounded bg-slate-50 p-2 text-xs space-y-0.5">
                            <div className="font-medium text-slate-900">{item.title}</div>
                            {item.description && item.description !== item.title && (
                              <div className="text-slate-600">{item.description}</div>
                            )}
                            <div className="text-teal-700">Why relevant: {item.why_relevant}</div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
            </CardContent>
          </Card>

          {/* 5. Job Market Insights */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Briefcase className="h-4 w-4 text-teal-600" />
                Job Market Insights (Database Observations vs AI Suggestions)
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-xs text-slate-700 space-y-1">
                <div className="font-semibold text-slate-900">
                  Factual Database Observations ({market?.total_jobs_analyzed ?? 0} job(s) analyzed)
                </div>
                {(market?.data_observations || []).map((obs, idx) => (
                  <p key={idx}>• {obs}</p>
                ))}
                <p className="text-amber-700 font-medium pt-1">{market?.salary_notice}</p>
              </div>

              {(market?.frequently_requested_skills || []).length > 0 && (
                <div>
                  <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500 mb-2">
                    Frequently Requested Skills in Tracked Jobs
                  </h4>
                  <div className="flex flex-wrap gap-2">
                    {market.frequently_requested_skills.map((sk) => (
                      <Badge key={sk.skill} variant="outline">
                        {sk.skill} · {sk.job_count} ({sk.demand_percentage}%)
                      </Badge>
                    ))}
                  </div>
                </div>
              )}

              {(market?.ai_market_suggestions || []).length > 0 && (
                <div className="rounded-lg border border-teal-200 bg-teal-50/40 p-3 text-xs space-y-1">
                  <div className="font-semibold text-teal-900">AI-Generated Market Suggestions</div>
                  {market.ai_market_suggestions.map((sug, idx) => (
                    <p key={idx} className="text-teal-800">• {sug}</p>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          {/* 6. Roadmap-Integrated Next Actions */}
          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle className="flex items-center gap-2 text-base">
                <Rocket className="h-4 w-4 text-teal-600" />
                Recommended Next Actions (Feature #41 Roadmap-Aware)
              </CardTitle>
              <Badge variant="outline">
                Deduplicated {roadmapRecs?.deduplicated_existing_count ?? 0} existing task(s)
              </Badge>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex flex-wrap gap-2">
                {actionTabs.map((tab) => (
                  <Button
                    key={tab.key}
                    size="sm"
                    variant={activeActionTab === tab.key ? 'default' : 'outline'}
                    onClick={() => setActiveActionTab(tab.key)}
                  >
                    {tab.label} ({tab.items.length})
                  </Button>
                ))}
              </div>

              <div className="space-y-2">
                {(actionTabs.find((t) => t.key === activeActionTab)?.items || []).map(
                  (item, idx) => (
                    <div
                      key={idx}
                      className="flex items-start justify-between rounded-lg border border-slate-200 p-3 text-xs"
                    >
                      <div className="space-y-0.5">
                        <div className="font-semibold text-slate-900">{item.title}</div>
                        <div className="text-slate-600">{item.reason}</div>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        {item.estimated_hours && (
                          <Badge variant="outline">~{item.estimated_hours}h</Badge>
                        )}
                        <Badge variant="outline">{item.priority}</Badge>
                      </div>
                    </div>
                  )
                )}
                {(actionTabs.find((t) => t.key === activeActionTab)?.items || []).length === 0 && (
                  <p className="text-xs text-slate-500 py-2">
                    No additional recommendations in this category.
                  </p>
                )}
              </div>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
