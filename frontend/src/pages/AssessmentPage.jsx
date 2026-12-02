import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Award,
  BarChart3,
  Bot,
  CheckCircle2,
  Clock,
  Code2,
  Compass,
  History,
  Play,
  RefreshCw,
  RotateCcw,
  Send,
  Sparkles,
  Target,
  XCircle,
} from 'lucide-react';
import { PageHeader } from '../components/layout/PageHeader';
import { EmptyState } from '../components/layout/EmptyState';
import { MarkdownRenderer } from '../components/learning/MarkdownRenderer';
import {
  Alert,
  AlertDescription,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Checkbox,
  Input,
  Label,
  LoadingIndicator,
  Select,
  Textarea,
} from '../components/ui';
import {
  generateAssessment,
  getAssessmentAttempt,
  getAssessmentContext,
  getAssessmentHistory,
  listAssessments,
  saveAttemptProgress,
  startAssessmentAttempt,
  submitAssessmentAttempt,
} from '../services/assessmentService';
import { cn } from '../utils/cn';

const ACTIVE_ATTEMPT_STORAGE_KEY = 'nexora_active_assessment_attempt';

const QUESTION_TYPE_LABELS = {
  mcq: 'MCQ',
  true_false: 'True / False',
  short_answer: 'Short Answer',
  coding: 'Coding',
};

const DIFFICULTY_BADGE = {
  beginner: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  intermediate: 'border-teal-200 bg-teal-50 text-teal-800',
  advanced: 'border-amber-200 bg-amber-50 text-amber-800',
};

function formatDuration(seconds) {
  const s = Math.max(0, Number(seconds) || 0);
  const mins = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(mins).padStart(2, '0')}:${String(rem).padStart(2, '0')}`;
}

function isAnswered(val) {
  if (val === undefined || val === null) return false;
  if (Array.isArray(val)) return val.length > 0;
  return String(val).trim().length > 0;
}

export function AssessmentPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [view, setView] = useState('hub'); // hub | active | results

  // Context & Hub data
  const [contextData, setContextData] = useState(null);
  const [assessments, setAssessments] = useState([]);
  const [historyData, setHistoryData] = useState({ items: [], analytics: {} });
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');

  // Generation Form
  const [skillName, setSkillName] = useState('');
  const [topic, setTopic] = useState('');
  const [difficulty, setDifficulty] = useState('intermediate');
  const [questionCount, setQuestionCount] = useState('5');
  const [durationMinutes, setDurationMinutes] = useState('15');
  const [careerRole, setCareerRole] = useState('');
  const [selectedRoadmapId, setSelectedRoadmapId] = useState('');
  const [selectedTypes, setSelectedTypes] = useState(['mcq', 'true_false', 'short_answer', 'coding']);
  const [isGenerating, setIsGenerating] = useState(false);

  // Active Attempt State
  const [activeAssessment, setActiveAssessment] = useState(null);
  const [activeAttempt, setActiveAttempt] = useState(null);
  const [answers, setAnswers] = useState({});
  const [currentIdx, setCurrentIdx] = useState(0);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [showSubmitConfirm, setShowSubmitConfirm] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isSavingDraft, setIsSavingDraft] = useState(false);

  // Results State
  const [resultAttempt, setResultAttempt] = useState(null);

  const loadHub = useCallback(async () => {
    const [ctxRes, assmRes, histRes] = await Promise.all([
      getAssessmentContext(selectedRoadmapId || null).catch(() => ({ data: null })),
      listAssessments().catch(() => ({ data: [] })),
      getAssessmentHistory().catch(() => ({ data: [], analytics: {} })),
    ]);
    const ctx = ctxRes?.data || null;
    setContextData(ctx);
    if (ctx) {
      if (!skillName && ctx.recommended_skills?.length) setSkillName(ctx.recommended_skills[0]);
      if (!careerRole && ctx.target_role) setCareerRole(ctx.target_role);
      if (!selectedRoadmapId && ctx.roadmap_id) setSelectedRoadmapId(ctx.roadmap_id);
      if (ctx.current_skill_level) setDifficulty(ctx.current_skill_level);
    }
    setAssessments(assmRes?.data || []);
    setHistoryData({
      items: histRes?.data || [],
      analytics: histRes?.analytics || {},
    });
  }, [selectedRoadmapId, skillName, careerRole]);

  // Initial load + Refresh recovery
  useEffect(() => {
    let active = true;
    async function init() {
      setIsLoading(true);
      setError('');
      try {
        await loadHub();
        const urlAttemptId = searchParams.get('attemptId');
        const savedAttemptId =
          urlAttemptId ||
          (typeof window !== 'undefined' ? window.localStorage.getItem(ACTIVE_ATTEMPT_STORAGE_KEY) : null);

        if (savedAttemptId && active) {
          const attRes = await getAssessmentAttempt(savedAttemptId).catch(() => null);
          if (attRes?.data && attRes?.assessment) {
            if (attRes.data.status === 'in_progress') {
              const localDraftKey = `nexora_attempt_draft_${attRes.data.id}`;
              let localAnswers = {};
              try {
                const raw = window.localStorage.getItem(localDraftKey);
                if (raw) localAnswers = JSON.parse(raw);
              } catch {
                localAnswers = {};
              }
              setActiveAttempt(attRes.data);
              setActiveAssessment(attRes.assessment);
              setAnswers({ ...(attRes.data.answers || {}), ...localAnswers });
              setElapsedSeconds(attRes.data.time_taken_seconds || 0);
              setCurrentIdx(0);
              setView('active');
            } else if (urlAttemptId) {
              setResultAttempt(attRes.data);
              setView('results');
            } else {
              window.localStorage.removeItem(ACTIVE_ATTEMPT_STORAGE_KEY);
            }
          }
        }
      } catch (err) {
        if (active) setError(err.message || 'Failed to load Skill Assessment module.');
      } finally {
        if (active) setIsLoading(false);
      }
    }
    init();
    return () => {
      active = false;
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Countdown & elapsed timer while active
  useEffect(() => {
    if (view !== 'active' || !activeAttempt) return;
    const timer = setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);
    return () => clearInterval(timer);
  }, [view, activeAttempt]);

  // Persist draft answers locally on every change
  useEffect(() => {
    if (view === 'active' && activeAttempt?.id && typeof window !== 'undefined') {
      try {
        window.localStorage.setItem(
          `nexora_attempt_draft_${activeAttempt.id}`,
          JSON.stringify(answers)
        );
      } catch {
        // ignore storage quota errors
      }
    }
  }, [answers, view, activeAttempt?.id]);

  // Periodic backend draft sync every 15s
  useEffect(() => {
    if (view !== 'active' || !activeAttempt?.id) return;
    const syncTimer = setInterval(() => {
      saveAttemptProgress(activeAttempt.id, {
        answers,
        timeTakenSeconds: elapsedSeconds,
      }).catch(() => {});
    }, 15000);
    return () => clearInterval(syncTimer);
  }, [view, activeAttempt?.id, answers, elapsedSeconds]);

  const handleToggleType = (qt) => {
    setSelectedTypes((prev) =>
      prev.includes(qt) ? prev.filter((item) => item !== qt) : [...prev, qt]
    );
  };

  const handleGenerate = async (e) => {
    if (e) e.preventDefault();
    setIsGenerating(true);
    setError('');
    try {
      const res = await generateAssessment({
        skillName: skillName || 'Python',
        topic: topic || null,
        difficulty,
        questionCount: Number(questionCount),
        durationMinutes: Number(durationMinutes),
        careerRole: careerRole || null,
        roadmapId: selectedRoadmapId || null,
        questionTypes: selectedTypes,
      });
      if (res?.data) {
        await loadHub();
        await handleStartAssessment(res.data.id, true);
      }
    } catch (err) {
      setError(err.message || 'Failed to generate assessment.');
    } finally {
      setIsGenerating(false);
    }
  };

  const handleStartAssessment = async (assessmentId, resume = true) => {
    setError('');
    try {
      const res = await startAssessmentAttempt(assessmentId, resume);
      if (res?.data && res?.assessment) {
        const attempt = res.data;
        const assm = res.assessment;
        const initialAnswers = { ...(attempt.answers || {}) };
        (assm.questions || []).forEach((q) => {
          if (q.question_type === 'coding' && q.starter_code && !initialAnswers[q.id]) {
            initialAnswers[q.id] = q.starter_code;
          }
        });
        setActiveAttempt(attempt);
        setActiveAssessment(assm);
        setAnswers(initialAnswers);
        setElapsedSeconds(attempt.time_taken_seconds || 0);
        setCurrentIdx(0);
        setShowSubmitConfirm(false);
        setView('active');
        if (typeof window !== 'undefined') {
          window.localStorage.setItem(ACTIVE_ATTEMPT_STORAGE_KEY, attempt.id);
        }
        setSearchParams({ attemptId: attempt.id });
      }
    } catch (err) {
      setError(err.message || 'Could not start assessment.');
    }
  };

  const handleSaveProgressNow = async () => {
    if (!activeAttempt?.id) return;
    setIsSavingDraft(true);
    try {
      await saveAttemptProgress(activeAttempt.id, {
        answers,
        timeTakenSeconds: elapsedSeconds,
      });
    } catch {
      // non-blocking
    } finally {
      setIsSavingDraft(false);
    }
  };

  const handleSetAnswer = (questionId, value) => {
    setAnswers((prev) => ({ ...prev, [questionId]: value }));
  };

  const handleToggleMultiOption = (questionId, optKey) => {
    setAnswers((prev) => {
      const current = Array.isArray(prev[questionId]) ? prev[questionId] : [];
      const next = current.includes(optKey)
        ? current.filter((k) => k !== optKey)
        : [...current, optKey];
      return { ...prev, [questionId]: next };
    });
  };

  const handleSubmit = async () => {
    if (!activeAttempt?.id) return;
    setIsSubmitting(true);
    setError('');
    try {
      const res = await submitAssessmentAttempt(activeAttempt.id, {
        answers,
        timeTakenSeconds: elapsedSeconds,
      });
      if (res?.data) {
        if (typeof window !== 'undefined') {
          window.localStorage.removeItem(ACTIVE_ATTEMPT_STORAGE_KEY);
          window.localStorage.removeItem(`nexora_attempt_draft_${activeAttempt.id}`);
        }
        setResultAttempt(res.data);
        setActiveAttempt(null);
        setActiveAssessment(null);
        setShowSubmitConfirm(false);
        setView('results');
        setSearchParams({ attemptId: res.data.id });
        await loadHub();
      }
    } catch (err) {
      setError(err.message || 'Failed to submit assessment.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleViewResult = async (attemptId) => {
    setError('');
    try {
      const res = await getAssessmentAttempt(attemptId);
      if (res?.data) {
        setResultAttempt(res.data);
        setView('results');
        setSearchParams({ attemptId: res.data.id });
      }
    } catch (err) {
      setError(err.message || 'Could not load attempt results.');
    }
  };

  const handleBackToHub = () => {
    setView('hub');
    setSearchParams({});
  };

  const questions = activeAssessment?.questions || [];
  const currentQuestion = questions[currentIdx] || null;
  const answeredCount = useMemo(
    () => questions.filter((q) => isAnswered(answers[q.id])).length,
    [questions, answers]
  );
  const totalSecondsAllowed = (activeAssessment?.duration_minutes || 15) * 60;
  const remainingSeconds = Math.max(0, totalSecondsAllowed - elapsedSeconds);

  if (isLoading) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="AI Skill Assessment & Quizzes"
          description="Personalized quizzes, coding challenges, and skill diagnostics powered by local Ollama."
          badge="Phase 7 · Feature 44"
        />
        <Card>
          <CardContent className="py-16">
            <LoadingIndicator size="lg" label="Loading assessment dashboard and roadmap context..." />
          </CardContent>
        </Card>
      </div>
    );
  }

  // ==================== ACTIVE ASSESSMENT VIEW ====================
  if (view === 'active' && activeAssessment && activeAttempt && currentQuestion) {
    return (
      <div className="space-y-4">
        <PageHeader
          title={activeAssessment.title}
          description={`${activeAssessment.skill_name} · ${activeAssessment.difficulty} · ${questions.length} questions`}
          badge="Active Assessment"
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <Badge
                variant={remainingSeconds < 60 ? 'destructive' : 'primary'}
                className="px-3 py-1 text-xs font-mono"
              >
                <Clock className="h-3.5 w-3.5 mr-1" />
                Remaining: {formatDuration(remainingSeconds)}
              </Badge>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleSaveProgressNow}
                disabled={isSavingDraft}
              >
                {isSavingDraft ? 'Saving...' : 'Save Progress'}
              </Button>
              <Button type="button" variant="outline" size="sm" onClick={handleBackToHub}>
                Exit to Hub
              </Button>
            </div>
          }
        />

        {error && (
          <Alert variant="destructive" onClose={() => setError('')}>
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}

        {/* Progress Bar & Question Navigator */}
        <Card>
          <CardContent className="p-4 space-y-3">
            <div className="flex items-center justify-between text-xs font-medium text-slate-600">
              <span>
                Question {currentIdx + 1} of {questions.length} ({answeredCount} answered)
              </span>
              <span>{Math.round((answeredCount / Math.max(1, questions.length)) * 100)}% completed</span>
            </div>
            <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden">
              <div
                className="h-full bg-teal-600 transition-all"
                style={{ width: `${Math.round((answeredCount / Math.max(1, questions.length)) * 100)}%` }}
              />
            </div>
            <div className="flex flex-wrap gap-1.5 pt-1">
              {questions.map((q, idx) => {
                const done = isAnswered(answers[q.id]);
                const isCur = idx === currentIdx;
                return (
                  <button
                    key={q.id}
                    type="button"
                    onClick={() => setCurrentIdx(idx)}
                    className={cn(
                      'h-8 w-8 rounded-md text-xs font-semibold border transition-colors',
                      isCur
                        ? 'border-teal-600 bg-teal-600 text-white'
                        : done
                        ? 'border-emerald-300 bg-emerald-50 text-emerald-800'
                        : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                    )}
                  >
                    {idx + 1}
                  </button>
                );
              })}
            </div>
          </CardContent>
        </Card>

        {/* Active Question Card */}
        <Card>
          <CardHeader className="border-b border-slate-100 pb-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Badge variant="primary">{QUESTION_TYPE_LABELS[currentQuestion.question_type]}</Badge>
                <Badge variant="secondary">{currentQuestion.topic}</Badge>
              </div>
              <span className="text-xs font-medium text-slate-500">
                {currentQuestion.points} pt{currentQuestion.points === 1 ? '' : 's'}
              </span>
            </div>
          </CardHeader>
          <CardContent className="p-5 space-y-5">
            <div className="text-slate-900">
              <MarkdownRenderer content={currentQuestion.prompt} />
            </div>

            {currentQuestion.question_type === 'mcq' && (
              <div className="space-y-2.5">
                {currentQuestion.allow_multiple && (
                  <p className="text-xs font-medium text-teal-700">Select all that apply:</p>
                )}
                {(currentQuestion.options || []).map((opt) => {
                  const curVal = answers[currentQuestion.id];
                  const isSelected = currentQuestion.allow_multiple
                    ? Array.isArray(curVal) && curVal.includes(opt.key)
                    : curVal === opt.key;
                  return (
                    <button
                      key={opt.key}
                      type="button"
                      onClick={() =>
                        currentQuestion.allow_multiple
                          ? handleToggleMultiOption(currentQuestion.id, opt.key)
                          : handleSetAnswer(currentQuestion.id, opt.key)
                      }
                      className={cn(
                        'flex w-full items-start gap-3 rounded-lg border p-3.5 text-left text-sm transition-colors',
                        isSelected
                          ? 'border-teal-600 bg-teal-50/70 text-slate-900'
                          : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                      )}
                    >
                      <span
                        className={cn(
                          'flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-xs font-bold',
                          isSelected
                            ? 'border-teal-600 bg-teal-600 text-white'
                            : 'border-slate-300 bg-slate-50 text-slate-600'
                        )}
                      >
                        {opt.key}
                      </span>
                      <span className="pt-0.5">{opt.text}</span>
                    </button>
                  );
                })}
              </div>
            )}

            {currentQuestion.question_type === 'true_false' && (
              <div className="grid grid-cols-2 gap-3 max-w-md">
                {['true', 'false'].map((val) => {
                  const isSelected = String(answers[currentQuestion.id] || '').toLowerCase() === val;
                  return (
                    <button
                      key={val}
                      type="button"
                      onClick={() => handleSetAnswer(currentQuestion.id, val)}
                      className={cn(
                        'rounded-lg border px-4 py-3 text-sm font-semibold capitalize transition-colors',
                        isSelected
                          ? 'border-teal-600 bg-teal-600 text-white'
                          : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                      )}
                    >
                      {val}
                    </button>
                  );
                })}
              </div>
            )}

            {currentQuestion.question_type === 'short_answer' && (
              <div className="space-y-2">
                <Label htmlFor={`ans-${currentQuestion.id}`}>Your Conceptual Answer</Label>
                <Textarea
                  id={`ans-${currentQuestion.id}`}
                  rows={5}
                  value={answers[currentQuestion.id] || ''}
                  onChange={(e) => handleSetAnswer(currentQuestion.id, e.target.value)}
                  placeholder="Write a clear, concise explanation covering key concepts..."
                />
              </div>
            )}

            {currentQuestion.question_type === 'coding' && (
              <div className="space-y-3">
                {(currentQuestion.sample_input || currentQuestion.sample_output) && (
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 rounded-lg bg-slate-50 border border-slate-200 p-3 text-xs font-mono">
                    <div>
                      <span className="font-semibold text-slate-700">Sample Input:</span>
                      <pre className="mt-1 whitespace-pre-wrap text-slate-600">{currentQuestion.sample_input || 'N/A'}</pre>
                    </div>
                    <div>
                      <span className="font-semibold text-slate-700">Sample Output:</span>
                      <pre className="mt-1 whitespace-pre-wrap text-slate-600">{currentQuestion.sample_output || 'N/A'}</pre>
                    </div>
                  </div>
                )}
                <div className="space-y-1.5">
                  <Label htmlFor={`code-${currentQuestion.id}`}>
                    Code Solution ({currentQuestion.language || 'python'})
                  </Label>
                  <Textarea
                    id={`code-${currentQuestion.id}`}
                    rows={9}
                    value={answers[currentQuestion.id] || ''}
                    onChange={(e) => handleSetAnswer(currentQuestion.id, e.target.value)}
                    placeholder="Write your solution here..."
                    className="font-mono text-xs bg-slate-950 text-slate-100 border-slate-800"
                  />
                </div>
              </div>
            )}

            {/* Navigation + Submit Confirmation */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
              <div className="flex items-center gap-2">
                <Button
                  type="button"
                  variant="outline"
                  disabled={currentIdx === 0}
                  onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
                  className="gap-1.5"
                >
                  <ArrowLeft className="h-4 w-4" />
                  Previous
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  disabled={currentIdx >= questions.length - 1}
                  onClick={() => setCurrentIdx((i) => Math.min(questions.length - 1, i + 1))}
                  className="gap-1.5"
                >
                  Next
                  <ArrowRight className="h-4 w-4" />
                </Button>
              </div>

              <Button
                type="button"
                onClick={() => setShowSubmitConfirm(true)}
                className="gap-1.5"
              >
                <Send className="h-4 w-4" />
                Submit Assessment
              </Button>
            </div>

            {showSubmitConfirm && (
              <Alert variant="warning">
                <AlertDescription className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                  <span>
                    Confirm final submission? You answered <strong>{answeredCount}</strong> of{' '}
                    <strong>{questions.length}</strong> questions. Unanswered questions receive 0 points.
                  </span>
                  <div className="flex items-center gap-2 shrink-0">
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => setShowSubmitConfirm(false)}
                      disabled={isSubmitting}
                    >
                      Continue Editing
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      onClick={handleSubmit}
                      disabled={isSubmitting}
                    >
                      {isSubmitting ? 'Evaluating...' : 'Confirm & Submit'}
                    </Button>
                  </div>
                </AlertDescription>
              </Alert>
            )}
          </CardContent>
        </Card>
      </div>
    );
  }

  // ==================== RESULTS DASHBOARD VIEW ====================
  if (view === 'results' && resultAttempt) {
    const analysis = resultAttempt.skill_analysis || {};
    return (
      <div className="space-y-6">
        <PageHeader
          title={`Results: ${resultAttempt.assessment_title}`}
          description={`${resultAttempt.skill_name} · ${resultAttempt.difficulty} · Time taken: ${formatDuration(resultAttempt.time_taken_seconds)}`}
          badge={`${resultAttempt.percentage}%`}
          actions={
            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => handleStartAssessment(resultAttempt.assessment_id, false)}
                className="gap-1.5"
              >
                <RotateCcw className="h-4 w-4" />
                Retake Assessment
              </Button>
              <Button type="button" size="sm" onClick={handleBackToHub}>
                Back to Assessments
              </Button>
            </div>
          }
        />

        {/* Summary KPI Cards */}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-slate-500">Total Score</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">
                {resultAttempt.total_score} / {resultAttempt.max_score}
              </p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-slate-500">Percentage</p>
              <p className="mt-1 text-2xl font-bold text-teal-700">{resultAttempt.percentage}%</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-slate-500">Correct</p>
              <p className="mt-1 text-2xl font-bold text-emerald-600">{resultAttempt.correct_count}</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-slate-500">Incorrect</p>
              <p className="mt-1 text-2xl font-bold text-rose-600">{resultAttempt.incorrect_count}</p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <p className="text-xs text-slate-500">Unanswered</p>
              <p className="mt-1 text-2xl font-bold text-slate-600">{resultAttempt.unanswered_count}</p>
            </CardContent>
          </Card>
        </div>

        {/* Topic-Wise Performance & Skill Analysis */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle className="text-base flex items-center gap-2">
                <BarChart3 className="h-4 w-4 text-teal-600" />
                Topic-Wise Performance
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {(resultAttempt.topic_performance || []).map((tp) => (
                <div key={tp.topic} className="space-y-1">
                  <div className="flex justify-between text-xs font-medium">
                    <span className="text-slate-800">{tp.topic}</span>
                    <span className="text-slate-600">
                      {tp.score}/{tp.max_score} pts ({tp.percentage}%)
                    </span>
                  </div>
                  <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden">
                    <div
                      className={cn(
                        'h-full rounded-full',
                        tp.percentage >= 75 ? 'bg-emerald-500' : tp.percentage >= 50 ? 'bg-amber-500' : 'bg-rose-500'
                      )}
                      style={{ width: `${tp.percentage}%` }}
                    />
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base flex items-center gap-2">
                <Target className="h-4 w-4 text-teal-600" />
                Skill Analysis &amp; Roadmap Recommendations
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <div className="flex flex-wrap gap-1.5">
                {analysis.strong_skills?.map((s) => (
                  <Badge key={s} variant="success">Strong: {s}</Badge>
                ))}
                {analysis.weak_skills?.map((s) => (
                  <Badge key={s} variant="destructive">Weak: {s}</Badge>
                ))}
                {analysis.topics_requiring_revision?.map((t) => (
                  <Badge key={t} variant="warning">Revise: {t}</Badge>
                ))}
              </div>
              {analysis.recommended_next_assessment && (
                <p className="rounded-lg bg-teal-50 border border-teal-200 p-2.5 text-teal-900">
                  <strong>Recommended Next Assessment:</strong> {analysis.recommended_next_assessment}
                </p>
              )}
              {analysis.improvement_recommendations?.length > 0 && (
                <ul className="list-disc pl-4 space-y-1 text-slate-700">
                  {analysis.improvement_recommendations.map((rec, i) => (
                    <li key={i}>{rec}</li>
                  ))}
                </ul>
              )}
              <div className="flex flex-wrap gap-2 pt-1">
                <Link to={`/learning-assistant?topic=${encodeURIComponent(resultAttempt.skill_name)}`}>
                  <Button type="button" size="sm" variant="outline" className="gap-1.5 text-xs">
                    <Bot className="h-3.5 w-3.5 text-teal-600" />
                    Revise in AI Tutor
                  </Button>
                </Link>
                <Link to="/career">
                  <Button type="button" size="sm" variant="outline" className="gap-1.5 text-xs">
                    <Compass className="h-3.5 w-3.5 text-teal-600" />
                    Open Career Roadmap
                  </Button>
                </Link>
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Detailed Question Breakdown */}
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Question Review &amp; Explanations</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {(resultAttempt.question_results || []).map((qr) => (
              <div
                key={qr.question_id}
                className={cn(
                  'rounded-lg border p-4 space-y-2',
                  qr.is_correct
                    ? 'border-emerald-200 bg-emerald-50/30'
                    : qr.is_unanswered
                    ? 'border-slate-200 bg-slate-50'
                    : 'border-rose-200 bg-rose-50/30'
                )}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    {qr.is_correct ? (
                      <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                    ) : (
                      <XCircle className="h-4 w-4 text-rose-600" />
                    )}
                    <span className="text-sm font-semibold text-slate-900">
                      Q{qr.index}. {QUESTION_TYPE_LABELS[qr.question_type]} · {qr.topic}
                    </span>
                  </div>
                  <Badge variant={qr.is_correct ? 'success' : 'secondary'}>
                    {qr.points_awarded} / {qr.max_points} pts
                  </Badge>
                </div>

                <MarkdownRenderer content={qr.prompt} />

                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 text-xs pt-1">
                  <div className="rounded bg-white border border-slate-200 p-2.5">
                    <span className="font-semibold text-slate-700">Your Answer:</span>
                    <p className="mt-1 text-slate-600 whitespace-pre-wrap">
                      {qr.is_unanswered
                        ? 'Unanswered'
                        : Array.isArray(qr.user_answer)
                        ? qr.user_answer.join(', ')
                        : String(qr.user_answer)}
                    </p>
                  </div>
                  <div className="rounded bg-white border border-slate-200 p-2.5">
                    <span className="font-semibold text-slate-700">Expected Answer / Solution:</span>
                    <p className="mt-1 text-slate-600 whitespace-pre-wrap">
                      {qr.correct_answers?.length
                        ? qr.correct_answers.join(', ')
                        : qr.expected_solution || 'See explanation'}
                    </p>
                  </div>
                </div>

                {qr.execution_status === 'unsupported_in_sandbox' && (
                  <p className="text-xs font-medium text-amber-700 flex items-center gap-1">
                    <AlertTriangle className="h-3.5 w-3.5" />
                    Code execution unsupported in sandbox; graded conceptually.
                  </p>
                )}

                <p className="text-xs text-slate-700">
                  <strong>Feedback:</strong> {qr.feedback}
                </p>
                {qr.explanation && (
                  <p className="text-xs text-slate-600">
                    <strong>Explanation:</strong> {qr.explanation}
                  </p>
                )}
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    );
  }

  // ==================== HUB / DASHBOARD VIEW ====================
  const analytics = historyData.analytics || {};
  const trend = analytics.score_trend || [];
  const skillBreakdown = analytics.skill_breakdown || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Skill Assessment & Quizzes"
        description="Generate personalized assessments from your skill gaps, roadmap, and learning progress, then track mastery over time."
        badge="Phase 7 · Feature 44"
        actions={
          <Link to="/learning-assistant">
            <Button type="button" variant="outline" size="sm" className="gap-1.5">
              <Bot className="h-4 w-4 text-teal-600" />
              Open AI Tutor
            </Button>
          </Link>
        }
      />

      {error && (
        <Alert variant="destructive" onClose={() => setError('')}>
          <AlertDescription className="flex items-center justify-between gap-3">
            <span>{error}</span>
            <Button type="button" size="sm" variant="outline" onClick={loadHub}>
              <RefreshCw className="h-3.5 w-3.5 mr-1" />
              Refresh
            </Button>
          </AlertDescription>
        </Alert>
      )}

      {/* Historical KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Card>
          <CardContent className="p-4 flex items-center justify-between">
            <div>
              <p className="text-xs text-slate-500">Completed Assessments</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">{analytics.total_attempts || 0}</p>
            </div>
            <Award className="h-8 w-8 text-teal-600/80" />
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4 flex items-center justify-between">
            <div>
              <p className="text-xs text-slate-500">Average Score</p>
              <p className="mt-1 text-2xl font-bold text-teal-700">{analytics.average_percentage || 0}%</p>
            </div>
            <BarChart3 className="h-8 w-8 text-teal-600/80" />
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4 flex items-center justify-between">
            <div>
              <p className="text-xs text-slate-500">Best Score</p>
              <p className="mt-1 text-2xl font-bold text-emerald-600">{analytics.best_percentage || 0}%</p>
            </div>
            <Sparkles className="h-8 w-8 text-emerald-600/80" />
          </CardContent>
        </Card>
      </div>

      {/* Assessment Creation Form */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Generate Personalized Skill Assessment</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleGenerate} className="space-y-4">
            {contextData?.recommended_skills?.length > 0 && (
              <div className="space-y-1.5">
                <p className="text-xs font-medium text-slate-500">
                  Recommended Skills (from your Skill Gaps, Roadmap &amp; Weak Topics):
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {contextData.recommended_skills.slice(0, 8).map((sk) => (
                    <button
                      key={sk}
                      type="button"
                      onClick={() => setSkillName(sk)}
                      className={cn(
                        'rounded-full border px-2.5 py-1 text-xs font-medium transition-colors',
                        skillName === sk
                          ? 'border-teal-600 bg-teal-600 text-white'
                          : 'border-slate-200 bg-slate-50 text-slate-700 hover:border-teal-300'
                      )}
                    >
                      {sk}
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <div className="space-y-1.5">
                <Label htmlFor="assm-skill">Technical Skill *</Label>
                <Input
                  id="assm-skill"
                  required
                  value={skillName}
                  onChange={(e) => setSkillName(e.target.value)}
                  placeholder="e.g. Kubernetes, Python, SQL"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="assm-topic">Topic Focus (Optional)</Label>
                <Input
                  id="assm-topic"
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                  placeholder="e.g. Pod Scheduling, Asyncio"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="assm-role">Career Role</Label>
                <Input
                  id="assm-role"
                  value={careerRole}
                  onChange={(e) => setCareerRole(e.target.value)}
                  placeholder="e.g. Backend Engineer"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="assm-diff">Difficulty Level</Label>
                <Select
                  id="assm-diff"
                  value={difficulty}
                  onChange={(e) => setDifficulty(e.target.value)}
                >
                  <option value="beginner">Beginner</option>
                  <option value="intermediate">Intermediate</option>
                  <option value="advanced">Advanced</option>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="assm-count">Number of Questions (2–20)</Label>
                <Input
                  id="assm-count"
                  type="number"
                  min={2}
                  max={20}
                  value={questionCount}
                  onChange={(e) => setQuestionCount(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="assm-dur">Duration (Minutes)</Label>
                <Input
                  id="assm-dur"
                  type="number"
                  min={3}
                  max={120}
                  value={durationMinutes}
                  onChange={(e) => setDurationMinutes(e.target.value)}
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-4 pt-1">
              <div className="flex flex-wrap items-center gap-4">
                <span className="text-xs font-semibold text-slate-700">Question Types:</span>
                {Object.entries(QUESTION_TYPE_LABELS).map(([qt, label]) => (
                  <label key={qt} className="inline-flex items-center gap-1.5 text-xs text-slate-700 cursor-pointer">
                    <Checkbox
                      checked={selectedTypes.includes(qt)}
                      onChange={() => handleToggleType(qt)}
                    />
                    <span>{label}</span>
                  </label>
                ))}
              </div>

              <Button
                type="submit"
                disabled={isGenerating || !skillName.trim() || selectedTypes.length === 0}
                className="gap-2"
              >
                {isGenerating ? (
                  <>
                    <RefreshCw className="h-4 w-4 animate-spin" />
                    <span>Generating with Ollama...</span>
                  </>
                ) : (
                  <>
                    <Sparkles className="h-4 w-4" />
                    <span>Generate &amp; Start Assessment</span>
                  </>
                )}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Available Assessments & Performance Charts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <CardHeader>
            <CardTitle className="text-base">Available Assessments ({assessments.length})</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {assessments.length === 0 ? (
              <EmptyState
                icon={Award}
                title="No Assessments Generated Yet"
                description="Use the form above to generate an AI-tailored skill assessment."
              />
            ) : (
              assessments.map((a) => (
                <div
                  key={a.id}
                  className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 rounded-lg border border-slate-200 p-3.5"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-slate-900">{a.title}</span>
                      <span
                        className={cn(
                          'rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize',
                          DIFFICULTY_BADGE[a.difficulty]
                        )}
                      >
                        {a.difficulty}
                      </span>
                    </div>
                    <p className="text-xs text-slate-500">
                      {a.skill_name} · {a.question_count} questions · {a.duration_minutes} min
                      {a.best_percentage !== null && ` · Best: ${a.best_percentage}%`}
                    </p>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <Button
                      type="button"
                      size="sm"
                      onClick={() => handleStartAssessment(a.id, true)}
                      className="gap-1.5"
                    >
                      <Play className="h-3.5 w-3.5" />
                      {a.attempts_count > 0 ? 'Start / Retake' : 'Start'}
                    </Button>
                    {a.latest_attempt_id && a.attempts_count > 0 && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => handleViewResult(a.latest_attempt_id)}
                      >
                        Results
                      </Button>
                    )}
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle className="text-base flex items-center gap-2">
              <BarChart3 className="h-4 w-4 text-teal-600" />
              Skill-Wise &amp; Trend Performance
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {trend.length === 0 ? (
              <p className="text-xs text-slate-500 py-6 text-center">
                Complete an assessment to view score trends and skill-wise mastery charts.
              </p>
            ) : (
              <>
                <div className="space-y-1.5">
                  <p className="text-xs font-semibold text-slate-700">Recent Score Trend</p>
                  <div className="flex items-end gap-2 h-28 pt-2 border-b border-slate-200">
                    {trend.map((pt) => (
                      <div key={pt.attempt_id} className="flex-1 flex flex-col items-center gap-1">
                        <span className="text-[10px] font-semibold text-slate-600">{pt.percentage}%</span>
                        <div
                          className="w-full max-w-[32px] rounded-t bg-teal-600 transition-all"
                          style={{ height: `${Math.max(8, Math.round(pt.percentage * 0.8))}%` }}
                          title={`${pt.label}: ${pt.percentage}%`}
                        />
                        <span className="text-[10px] text-slate-500 truncate max-w-[54px]">
                          {pt.label}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="space-y-2">
                  <p className="text-xs font-semibold text-slate-700">Skill Breakdown</p>
                  {skillBreakdown.map((sb) => (
                    <div key={sb.skill_name} className="space-y-1">
                      <div className="flex justify-between text-xs">
                        <span className="font-medium text-slate-800">{sb.skill_name}</span>
                        <span className="text-slate-500">
                          Avg {sb.average_percentage}% · Best {sb.best_percentage}%
                        </span>
                      </div>
                      <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden">
                        <div
                          className="h-full rounded-full bg-teal-600"
                          style={{ width: `${sb.average_percentage}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Assessment History Table */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base flex items-center gap-2">
            <History className="h-4 w-4 text-teal-600" />
            Assessment History
          </CardTitle>
        </CardHeader>
        <CardContent>
          {historyData.items.length === 0 ? (
            <p className="text-xs text-slate-500 py-4 text-center">
              No submitted assessments yet.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 text-slate-500">
                  <tr>
                    <th className="py-2 pr-3 font-semibold">Assessment</th>
                    <th className="py-2 pr-3 font-semibold">Skill</th>
                    <th className="py-2 pr-3 font-semibold">Difficulty</th>
                    <th className="py-2 pr-3 font-semibold">Score</th>
                    <th className="py-2 pr-3 font-semibold">Time</th>
                    <th className="py-2 text-right font-semibold">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {historyData.items.map((item) => (
                    <tr key={item.id}>
                      <td className="py-2.5 pr-3 font-medium text-slate-900">{item.assessment_title}</td>
                      <td className="py-2.5 pr-3 text-slate-600">{item.skill_name}</td>
                      <td className="py-2.5 pr-3 capitalize text-slate-600">{item.difficulty}</td>
                      <td className="py-2.5 pr-3 font-semibold text-teal-700">
                        {item.total_score}/{item.max_score} ({item.percentage}%)
                      </td>
                      <td className="py-2.5 pr-3 text-slate-500">{formatDuration(item.time_taken_seconds)}</td>
                      <td className="py-2.5 text-right space-x-2">
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          className="h-7 text-xs"
                          onClick={() => handleViewResult(item.id)}
                        >
                          Review
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="ghost"
                          className="h-7 text-xs"
                          onClick={() => handleStartAssessment(item.assessment_id, false)}
                        >
                          Retake
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
