import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Award,
  BarChart3,
  Bot,
  Briefcase,
  CheckCircle2,
  Clock,
  Code2,
  FolderGit2,
  History,
  Mic,
  MicOff,
  Play,
  RotateCcw,
  Send,
  SkipForward,
  Sparkles,
  Square,
  Trash2,
  Users,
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
  completeInterview,
  deleteInterview,
  getInterviewContext,
  getInterviewHistory,
  getInterviewSession,
  restartInterview,
  startInterview,
  submitInterviewAnswer,
} from '../services/interviewService';
import { cn } from '../utils/cn';

const ACTIVE_INTERVIEW_STORAGE_KEY = 'nexora_active_interview_session';

const INTERVIEW_TYPE_OPTIONS = [
  {
    id: 'technical',
    label: 'Technical Interview',
    desc: 'Python, SQL, ML, Deep Learning, GenAI, LLMs, LangChain & LangGraph.',
    icon: Code2,
  },
  {
    id: 'hr',
    label: 'HR / Behavioral',
    desc: 'Background, strengths, weaknesses, career goals, teamwork & conflict.',
    icon: Users,
  },
  {
    id: 'job_specific',
    label: 'Job-Specific',
    desc: 'Tailored to a selected job description, required skills & your resume.',
    icon: Briefcase,
  },
  {
    id: 'project',
    label: 'Project Deep-Dive',
    desc: 'Architecture, trade-offs, implementation & impact of your projects.',
    icon: FolderGit2,
  },
];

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

export function InterviewPage() {
  const [view, setView] = useState('hub'); // hub | active | report

  // Context & History
  const [contextData, setContextData] = useState(null);
  const [historyData, setHistoryData] = useState({ items: [], analytics: {} });
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState('');

  // Setup Form
  const [interviewType, setInterviewType] = useState('technical');
  const [difficulty, setDifficulty] = useState('intermediate');
  const [durationMinutes, setDurationMinutes] = useState('15');
  const [selectedJobId, setSelectedJobId] = useState('');
  const [selectedProjectId, setSelectedProjectId] = useState('');
  const [focusTopic, setFocusTopic] = useState('');
  const [isStarting, setIsStarting] = useState(false);

  // Active Session State
  const [session, setSession] = useState(null);
  const [answerText, setAnswerText] = useState('');
  const [answerMode, setAnswerMode] = useState('text');
  const [transcriptionEdited, setTranscriptionEdited] = useState(false);
  const [hasVoiceInput, setHasVoiceInput] = useState(false);
  const [lastEvaluatedTurn, setLastEvaluatedTurn] = useState(null);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [turnStartedAt, setTurnStartedAt] = useState(Date.now());
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isCompleting, setIsCompleting] = useState(false);

  // Speech Recognition State
  const speechRecognitionCtor = useMemo(() => {
    if (typeof window === 'undefined') return null;
    return window.SpeechRecognition || window.webkitSpeechRecognition || null;
  }, []);
  const voiceSupported = Boolean(speechRecognitionCtor);
  const [isListening, setIsListening] = useState(false);
  const [interimTranscript, setInterimTranscript] = useState('');
  const [voiceError, setVoiceError] = useState('');
  const recognitionRef = useRef(null);

  const loadHub = useCallback(async () => {
    const [ctxRes, histRes] = await Promise.all([
      getInterviewContext().catch(() => ({ data: null })),
      getInterviewHistory().catch(() => ({ data: [], analytics: {} })),
    ]);
    const ctx = ctxRes?.data || null;
    setContextData(ctx);
    if (ctx?.selected_job?.id && !selectedJobId) {
      setSelectedJobId(ctx.selected_job.id);
    }
    if (ctx?.projects?.length > 0 && !selectedProjectId) {
      setSelectedProjectId(ctx.projects[0].id);
    }
    setHistoryData({
      items: histRes?.data || [],
      analytics: histRes?.analytics || {},
    });
  }, [selectedJobId, selectedProjectId]);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        setIsLoading(true);
        await loadHub();
        const savedId = localStorage.getItem(ACTIVE_INTERVIEW_STORAGE_KEY);
        if (savedId && active) {
          try {
            const res = await getInterviewSession(savedId);
            const sess = res?.data;
            if (sess && sess.status === 'in_progress' && sess.active_turn) {
              setSession(sess);
              setElapsedSeconds(sess.elapsed_seconds || 0);
              setTurnStartedAt(Date.now());
              setView('active');
            } else {
              localStorage.removeItem(ACTIVE_INTERVIEW_STORAGE_KEY);
            }
          } catch {
            localStorage.removeItem(ACTIVE_INTERVIEW_STORAGE_KEY);
          }
        }
      } finally {
        if (active) setIsLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, [loadHub]);

  // Live timer during active interview
  useEffect(() => {
    if (view !== 'active' || !session || session.status !== 'in_progress') return undefined;
    const id = setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);
    return () => clearInterval(id);
  }, [view, session]);

  // Cleanup speech recognition on unmount or view change
  useEffect(() => {
    return () => {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch {
          // ignore
        }
      }
    };
  }, []);

  const stopVoiceInput = useCallback(() => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        // ignore
      }
      recognitionRef.current = null;
    }
    setIsListening(false);
    setInterimTranscript('');
  }, []);

  const startVoiceInput = useCallback(() => {
    if (!speechRecognitionCtor) return;
    setVoiceError('');
    try {
      const recognition = new speechRecognitionCtor();
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.lang = 'en-US';

      recognition.onresult = (event) => {
        let finalChunk = '';
        let interimChunk = '';
        for (let i = event.resultIndex; i < event.results.length; i += 1) {
          const transcript = event.results[i][0]?.transcript || '';
          if (event.results[i].isFinal) {
            finalChunk += `${transcript} `;
          } else {
            interimChunk += transcript;
          }
        }
        if (finalChunk.trim()) {
          setAnswerText((prev) => {
            const base = prev.trim();
            return base ? `${base} ${finalChunk.trim()}` : finalChunk.trim();
          });
          setAnswerMode('voice');
          setHasVoiceInput(true);
        }
        setInterimTranscript(interimChunk);
      };

      recognition.onerror = (event) => {
        setVoiceError(`Voice recognition error: ${event.error || 'microphone unavailable'}. You can type your answer below.`);
        setIsListening(false);
      };

      recognition.onend = () => {
        setIsListening(false);
        setInterimTranscript('');
      };

      recognitionRef.current = recognition;
      recognition.start();
      setIsListening(true);
    } catch (err) {
      setVoiceError(err.message || 'Could not start speech recognition. Use text input instead.');
      setIsListening(false);
    }
  }, [speechRecognitionCtor]);

  const resetAnswerDraft = useCallback(() => {
    stopVoiceInput();
    setAnswerText('');
    setAnswerMode('text');
    setTranscriptionEdited(false);
    setHasVoiceInput(false);
    setTurnStartedAt(Date.now());
  }, [stopVoiceInput]);

  const handleStartInterview = async (e) => {
    e.preventDefault();
    setError('');
    setIsStarting(true);
    try {
      const res = await startInterview({
        interviewType,
        difficulty,
        durationMinutes: Number(durationMinutes),
        jobDescriptionId: selectedJobId || null,
        roadmapId: contextData?.roadmap_id || null,
        projectId: interviewType === 'project' ? selectedProjectId || null : null,
        focusTopic: focusTopic.trim() || null,
      });
      const sess = res.data;
      setSession(sess);
      setLastEvaluatedTurn(null);
      setElapsedSeconds(0);
      resetAnswerDraft();
      localStorage.setItem(ACTIVE_INTERVIEW_STORAGE_KEY, sess.id);
      setView('active');
    } catch (err) {
      setError(err.message || 'Failed to start mock interview.');
    } finally {
      setIsStarting(false);
    }
  };

  const handleAnswerChange = (val) => {
    setAnswerText(val);
    if (hasVoiceInput) {
      setTranscriptionEdited(true);
    }
  };

  const handleSubmitTurn = async (skipped = false) => {
    if (!session?.active_turn) return;
    setError('');
    stopVoiceInput();
    setIsSubmitting(true);
    const timeSpent = Math.max(1, Math.round((Date.now() - turnStartedAt) / 1000));

    try {
      const res = await submitInterviewAnswer(session.id, {
        turnId: session.active_turn.id,
        answerText,
        answerMode,
        transcriptionEdited,
        skipped,
        timeSpentSeconds: timeSpent,
        elapsedSeconds,
      });
      const data = res.data;
      setSession(data.session);
      setLastEvaluatedTurn(data.evaluated_turn);
      resetAnswerDraft();

      if (data.interview_finished || !data.next_turn) {
        setIsCompleting(true);
        const compRes = await completeInterview(session.id, elapsedSeconds);
        setSession(compRes.data);
        localStorage.removeItem(ACTIVE_INTERVIEW_STORAGE_KEY);
        await loadHub();
        setView('report');
      }
    } catch (err) {
      setError(err.message || 'Failed to process answer.');
    } finally {
      setIsSubmitting(false);
      setIsCompleting(false);
    }
  };

  const handleEndInterview = async () => {
    if (!session) return;
    setError('');
    stopVoiceInput();
    setIsCompleting(true);
    try {
      const res = await completeInterview(session.id, elapsedSeconds);
      setSession(res.data);
      localStorage.removeItem(ACTIVE_INTERVIEW_STORAGE_KEY);
      await loadHub();
      setView('report');
    } catch (err) {
      setError(err.message || 'Failed to complete interview.');
    } finally {
      setIsCompleting(false);
    }
  };

  const handleViewSession = async (sessionId) => {
    setError('');
    setIsLoading(true);
    try {
      const res = await getInterviewSession(sessionId);
      const sess = res.data;
      setSession(sess);
      if (sess.status === 'completed') {
        setView('report');
      } else {
        setElapsedSeconds(sess.elapsed_seconds || 0);
        resetAnswerDraft();
        localStorage.setItem(ACTIVE_INTERVIEW_STORAGE_KEY, sess.id);
        setView('active');
      }
    } catch (err) {
      setError(err.message || 'Failed to load interview session.');
    } finally {
      setIsLoading(false);
    }
  };

  const handleRestartSession = async (sessionId) => {
    setError('');
    setIsStarting(true);
    try {
      const res = await restartInterview(sessionId);
      const sess = res.data;
      setSession(sess);
      setLastEvaluatedTurn(null);
      setElapsedSeconds(0);
      resetAnswerDraft();
      localStorage.setItem(ACTIVE_INTERVIEW_STORAGE_KEY, sess.id);
      setView('active');
    } catch (err) {
      setError(err.message || 'Failed to restart interview.');
    } finally {
      setIsStarting(false);
    }
  };

  const handleDeleteSession = async (sessionId) => {
    setError('');
    try {
      await deleteInterview(sessionId);
      if (localStorage.getItem(ACTIVE_INTERVIEW_STORAGE_KEY) === sessionId) {
        localStorage.removeItem(ACTIVE_INTERVIEW_STORAGE_KEY);
      }
      await loadHub();
    } catch (err) {
      setError(err.message || 'Failed to delete interview session.');
    }
  };

  if (isLoading) {
    return (
      <div className="flex min-h-[50vh] items-center justify-center">
        <LoadingIndicator label="Loading AI Mock Interview studio..." />
      </div>
    );
  }

  // -------------------------------------------------------------------------
  // ACTIVE INTERVIEW VIEW
  // -------------------------------------------------------------------------
  if (view === 'active' && session) {
    const activeTurn = session.active_turn;
    const durationLimitSec = (session.duration_minutes || 15) * 60;
    const remainingSec = Math.max(0, durationLimitSec - elapsedSeconds);
    const timeUp = elapsedSeconds >= durationLimitSec;
    const progressPct = Math.min(
      100,
      Math.round(((session.current_turn_index || 1) / (session.max_questions || 5)) * 100)
    );

    return (
      <div className="space-y-6">
        <PageHeader
          title="Live AI Mock Interview"
          description={`${session.interview_type.replace('_', ' ').toUpperCase()} · ${session.difficulty.toUpperCase()} · Target: ${session.target_role || 'Candidate'}`}
          actions={
            <div className="flex items-center gap-3">
              <div
                className={cn(
                  'flex items-center gap-2 rounded-lg border px-3 py-1.5 text-sm font-mono font-semibold',
                  timeUp
                    ? 'border-red-200 bg-red-50 text-red-700'
                    : remainingSec <= 120
                      ? 'border-amber-200 bg-amber-50 text-amber-800'
                      : 'border-slate-200 bg-white text-slate-800'
                )}
              >
                <Clock className="h-4 w-4" />
                <span>{formatDuration(remainingSec)} left</span>
                <span className="text-xs font-normal text-slate-400">
                  ({formatDuration(elapsedSeconds)} elapsed)
                </span>
              </div>
              <Button
                variant="outline"
                onClick={handleEndInterview}
                disabled={isCompleting || isSubmitting}
              >
                <Square className="mr-1.5 h-4 w-4" />
                {isCompleting ? 'Ending...' : 'End Interview'}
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

        {/* Progress Bar */}
        <Card>
          <CardContent className="pt-4">
            <div className="flex items-center justify-between text-xs font-medium text-slate-600 mb-2">
              <span>
                Question {session.current_turn_index} of {session.max_questions}
              </span>
              <span>{progressPct}% Progress</span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
              <div
                className="h-full rounded-full bg-teal-600 transition-all duration-300"
                style={{ width: `${progressPct}%` }}
              />
            </div>
          </CardContent>
        </Card>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          {/* Question & Answer Area */}
          <div className="space-y-4 lg:col-span-2">
            {activeTurn ? (
              <Card>
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Badge className="border-teal-200 bg-teal-50 text-teal-800">
                        {activeTurn.question_kind === 'follow_up' ? 'Follow-Up Probe' : 'Primary Question'}
                      </Badge>
                      <Badge variant="outline">{activeTurn.topic}</Badge>
                    </div>
                    <span className="text-xs text-slate-500">Turn #{activeTurn.turn_index}</span>
                  </div>
                  <CardTitle className="mt-3 text-lg leading-relaxed text-slate-900">
                    {activeTurn.question_text}
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-4">
                  {/* Voice Controls / Text Fallback */}
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2">
                    {voiceSupported ? (
                      <div className="flex items-center gap-2">
                        <Button
                          type="button"
                          size="sm"
                          variant={isListening ? 'destructive' : 'outline'}
                          onClick={isListening ? stopVoiceInput : startVoiceInput}
                          disabled={isSubmitting || isCompleting}
                        >
                          {isListening ? (
                            <>
                              <MicOff className="mr-1.5 h-4 w-4" />
                              Stop Voice
                            </>
                          ) : (
                            <>
                              <Mic className="mr-1.5 h-4 w-4" />
                              Answer by Voice
                            </>
                          )}
                        </Button>
                        <span className="text-xs text-slate-600">
                          {isListening
                            ? 'Listening... speak clearly. You can edit the transcript before submitting.'
                            : 'Browser speech recognition ready. Edit transcription anytime.'}
                        </span>
                      </div>
                    ) : (
                      <div className="flex items-center gap-2 text-xs text-slate-600">
                        <MicOff className="h-4 w-4 text-slate-400" />
                        <span>
                          Voice input is not supported in this browser. Using text-only fallback.
                        </span>
                      </div>
                    )}
                    {hasVoiceInput && (
                      <Badge variant="outline" className="text-xs">
                        {transcriptionEdited ? 'Voice (Edited)' : 'Voice Transcript'}
                      </Badge>
                    )}
                  </div>

                  {voiceError && (
                    <Alert variant="warning">
                      <AlertTriangle className="h-4 w-4" />
                      <AlertDescription>{voiceError}</AlertDescription>
                    </Alert>
                  )}

                  {interimTranscript && (
                    <div className="rounded-md border border-teal-200 bg-teal-50/50 px-3 py-2 text-xs italic text-teal-800">
                      Live transcript: {interimTranscript}
                    </div>
                  )}

                  <div className="space-y-2">
                    <Label htmlFor="interview-answer-input">Your Answer</Label>
                    <Textarea
                      id="interview-answer-input"
                      rows={7}
                      value={answerText}
                      onChange={(e) => handleAnswerChange(e.target.value)}
                      placeholder="Type your response here or use voice input above. Structure your explanation clearly with examples and trade-offs..."
                      disabled={isSubmitting || isCompleting}
                    />
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
                    <Button
                      type="button"
                      variant="ghost"
                      onClick={() => handleSubmitTurn(true)}
                      disabled={isSubmitting || isCompleting}
                    >
                      <SkipForward className="mr-1.5 h-4 w-4" />
                      Skip Question
                    </Button>
                    <Button
                      type="button"
                      onClick={() => handleSubmitTurn(false)}
                      disabled={isSubmitting || isCompleting || !answerText.trim()}
                    >
                      <Send className="mr-1.5 h-4 w-4" />
                      {isSubmitting ? 'Evaluating & Generating Next...' : 'Submit Answer'}
                    </Button>
                  </div>
                </CardContent>
              </Card>
            ) : (
              <Card>
                <CardContent className="py-8 text-center">
                  <p className="text-sm text-slate-600 mb-4">
                    All scheduled questions are complete. Generate your final performance report.
                  </p>
                  <Button onClick={handleEndInterview} disabled={isCompleting}>
                    {isCompleting ? 'Generating Report...' : 'View Final Report'}
                  </Button>
                </CardContent>
              </Card>
            )}
          </div>

          {/* Right Sidebar: Previous Evaluation & Context */}
          <div className="space-y-4">
            {lastEvaluatedTurn?.evaluation && (
              <Card className="border-teal-200 bg-teal-50/30">
                <CardHeader className="pb-2">
                  <CardTitle className="flex items-center justify-between text-sm">
                    <span className="flex items-center gap-1.5 text-teal-900">
                      <Bot className="h-4 w-4 text-teal-600" />
                      Previous Answer Coaching
                    </span>
                    <Badge className="bg-teal-600 text-white">
                      {lastEvaluatedTurn.overall_score ?? 0}/100
                    </Badge>
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3 text-xs text-slate-700">
                  <p>{lastEvaluatedTurn.evaluation.feedback}</p>
                  {lastEvaluatedTurn.evaluation.missing_concepts?.length > 0 && (
                    <div>
                      <p className="font-semibold text-slate-900 mb-1">Missing Concepts:</p>
                      <ul className="list-disc pl-4 space-y-0.5">
                        {lastEvaluatedTurn.evaluation.missing_concepts.map((c, idx) => (
                          <li key={idx}>{c}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {lastEvaluatedTurn.evaluation.suggested_improvements?.length > 0 && (
                    <div>
                      <p className="font-semibold text-slate-900 mb-1">To Improve:</p>
                      <ul className="list-disc pl-4 space-y-0.5">
                        {lastEvaluatedTurn.evaluation.suggested_improvements.map((s, idx) => (
                          <li key={idx}>{s}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </CardContent>
              </Card>
            )}

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">Interview Session Info</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs text-slate-600">
                <div className="flex justify-between">
                  <span>Type:</span>
                  <span className="font-medium text-slate-900">
                    {session.interview_type.replace('_', ' ')}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span>Difficulty:</span>
                  <span className="font-medium text-slate-900">{session.difficulty}</span>
                </div>
                <div className="flex justify-between">
                  <span>Duration:</span>
                  <span className="font-medium text-slate-900">{session.duration_minutes} mins</span>
                </div>
                <div className="flex justify-between">
                  <span>Target Role:</span>
                  <span className="font-medium text-slate-900">{session.target_role || 'General'}</span>
                </div>
              </CardContent>
            </Card>
          </div>
        </div>
      </div>
    );
  }

  // -------------------------------------------------------------------------
  // FINAL REPORT VIEW
  // -------------------------------------------------------------------------
  if (view === 'report' && session) {
    const report = session.report;
    return (
      <div className="space-y-6">
        <PageHeader
          title="Interview Performance Report"
          description={`${session.interview_type.replace('_', ' ').toUpperCase()} · ${session.difficulty.toUpperCase()} · ${session.target_role || 'Candidate'}`}
          actions={
            <div className="flex items-center gap-2">
              <Button variant="outline" onClick={() => setView('hub')}>
                <ArrowLeft className="mr-1.5 h-4 w-4" />
                Back to Hub
              </Button>
              <Button onClick={() => handleRestartSession(session.id)} disabled={isStarting}>
                <RotateCcw className="mr-1.5 h-4 w-4" />
                {isStarting ? 'Starting...' : 'Restart Interview'}
              </Button>
            </div>
          }
        />

        <Alert>
          <AlertTriangle className="h-4 w-4" />
          <AlertDescription>
            {report?.disclaimer ||
              'AI feedback and scores are estimates for interview practice and preparation only, not a guaranteed hiring assessment.'}
          </AlertDescription>
        </Alert>

        {/* Score Cards */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Card>
            <CardContent className="pt-5">
              <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
                Overall Score (Estimate)
              </p>
              <p className="mt-1 text-3xl font-bold text-teal-700">
                {report?.overall_score ?? session.overall_score ?? 0}
                <span className="text-base font-normal text-slate-400">/100</span>
              </p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-5">
              <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
                Technical Performance
              </p>
              <p className="mt-1 text-3xl font-bold text-slate-900">
                {report?.technical_performance ?? session.technical_score ?? 0}
                <span className="text-base font-normal text-slate-400">/100</span>
              </p>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="pt-5">
              <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
                Communication Performance
              </p>
              <p className="mt-1 text-3xl font-bold text-slate-900">
                {report?.communication_performance ?? session.communication_score ?? 0}
                <span className="text-base font-normal text-slate-400">/100</span>
              </p>
            </CardContent>
          </Card>
        </div>

        {/* Summary & Recommendations */}
        {report && (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Executive Summary & Strengths</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4 text-sm text-slate-700">
                <p>{report.summary}</p>
                <div>
                  <p className="font-semibold text-emerald-800 mb-1.5">Strong Areas</p>
                  <ul className="list-disc pl-5 space-y-1">
                    {(report.strong_areas || []).length > 0 ? (
                      report.strong_areas.map((item, idx) => <li key={idx}>{item}</li>)
                    ) : (
                      <li className="text-slate-400">No strong areas recorded yet.</li>
                    )}
                  </ul>
                </div>
                <div>
                  <p className="font-semibold text-amber-800 mb-1.5">Weak Areas</p>
                  <ul className="list-disc pl-5 space-y-1">
                    {(report.weak_areas || []).length > 0 ? (
                      report.weak_areas.map((item, idx) => <li key={idx}>{item}</li>)
                    ) : (
                      <li className="text-slate-400">None identified.</li>
                    )}
                  </ul>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-base">Coaching & Revision Plan</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4 text-sm text-slate-700">
                <div>
                  <p className="font-semibold text-slate-900 mb-1.5">Improvement Recommendations</p>
                  <ul className="list-disc pl-5 space-y-1">
                    {(report.improvement_recommendations || []).map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="font-semibold text-slate-900 mb-1.5">Suggested Topics for Revision</p>
                  <div className="flex flex-wrap gap-2">
                    {(report.suggested_revision_topics || []).map((topic, idx) => (
                      <Badge key={idx} className="border-teal-200 bg-teal-50 text-teal-800">
                        {topic}
                      </Badge>
                    ))}
                  </div>
                </div>
              </CardContent>
            </Card>
          </div>
        )}

        {/* Question-wise Evaluation */}
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Question-by-Question Evaluation</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {(session.turns || []).map((t) => (
              <div key={t.id} className="rounded-xl border border-slate-200 p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Badge variant="outline">Q{t.turn_index}</Badge>
                    <Badge className="border-slate-200 bg-slate-100 text-slate-800">
                      {t.question_kind === 'follow_up' ? 'Follow-up' : 'Primary'}
                    </Badge>
                    <span className="text-xs font-medium text-teal-700">{t.topic}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    {t.is_skipped ? (
                      <Badge variant="outline" className="text-amber-700 border-amber-300">
                        Skipped
                      </Badge>
                    ) : (
                      <Badge className="bg-teal-600 text-white">
                        Score: {t.overall_score ?? 0}/100
                      </Badge>
                    )}
                  </div>
                </div>

                <p className="font-medium text-slate-900">{t.question_text}</p>

                {!t.is_skipped && t.answer_text && (
                  <div className="rounded-lg bg-slate-50 p-3 text-sm text-slate-700">
                    <p className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-1">
                      Your Answer ({t.answer_mode}{t.transcription_edited ? ', edited' : ''})
                    </p>
                    <p className="whitespace-pre-wrap">{t.answer_text}</p>
                  </div>
                )}

                {t.evaluation && (
                  <div className="space-y-2 text-sm text-slate-700">
                    <p>
                      <span className="font-semibold text-slate-900">Feedback: </span>
                      {t.evaluation.feedback}
                    </p>
                    {t.evaluation.missing_concepts?.length > 0 && (
                      <p>
                        <span className="font-semibold text-slate-900">Missing Concepts: </span>
                        {t.evaluation.missing_concepts.join(', ')}
                      </p>
                    )}
                    {t.evaluation.example_stronger_answer && (
                      <div className="rounded-lg border border-emerald-200 bg-emerald-50/50 p-3 text-xs text-emerald-950">
                        <p className="font-semibold mb-1">Example Stronger Answer:</p>
                        <p>{t.evaluation.example_stronger_answer}</p>
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    );
  }

  // -------------------------------------------------------------------------
  // HUB VIEW (SETUP + HISTORY)
  // -------------------------------------------------------------------------
  const analytics = historyData.analytics || {};
  const jobs = contextData?.job_descriptions || [];
  const projects = contextData?.projects || [];

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI Mock Interview Studio"
        description="Personalized, dynamic mock interviews powered by your resume, skills, job targets, roadmap, and local Ollama AI."
      />

      {error && (
        <Alert variant="destructive">
          <AlertCircle className="h-4 w-4" />
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Left: Interview Setup */}
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Sparkles className="h-5 w-5 text-teal-600" />
              Configure Mock Interview
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleStartInterview} className="space-y-5">
              {/* Interview Type */}
              <div className="space-y-2">
                <Label>Interview Category</Label>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {INTERVIEW_TYPE_OPTIONS.map((opt) => {
                    const Icon = opt.icon;
                    const selected = interviewType === opt.id;
                    return (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => setInterviewType(opt.id)}
                        className={cn(
                          'flex items-start gap-3 rounded-xl border p-3.5 text-left transition-all',
                          selected
                            ? 'border-teal-600 bg-teal-50/60 ring-1 ring-teal-600'
                            : 'border-slate-200 bg-white hover:border-slate-300'
                        )}
                      >
                        <div
                          className={cn(
                            'mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg',
                            selected ? 'bg-teal-600 text-white' : 'bg-slate-100 text-slate-600'
                          )}
                        >
                          <Icon className="h-4 w-4" />
                        </div>
                        <div>
                          <p className="text-sm font-semibold text-slate-900">{opt.label}</p>
                          <p className="mt-0.5 text-xs text-slate-500">{opt.desc}</p>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Difficulty & Duration */}
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="interview-difficulty">Difficulty</Label>
                  <Select
                    id="interview-difficulty"
                    value={difficulty}
                    onChange={(e) => setDifficulty(e.target.value)}
                  >
                    <option value="beginner">Beginner</option>
                    <option value="intermediate">Intermediate</option>
                    <option value="advanced">Advanced</option>
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="interview-duration">Interview Duration</Label>
                  <Select
                    id="interview-duration"
                    value={durationMinutes}
                    onChange={(e) => setDurationMinutes(e.target.value)}
                  >
                    <option value="10">10 Minutes (~4 questions)</option>
                    <option value="15">15 Minutes (~5 questions)</option>
                    <option value="20">20 Minutes (~7 questions)</option>
                    <option value="30">30 Minutes (~10 questions)</option>
                    <option value="45">45 Minutes (~12 questions)</option>
                  </Select>
                </div>
              </div>

              {/* Job & Project Selection */}
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="interview-job">Target Job Description (Optional)</Label>
                  <Select
                    id="interview-job"
                    value={selectedJobId}
                    onChange={(e) => setSelectedJobId(e.target.value)}
                  >
                    <option value="">Use Career Goal / General</option>
                    {jobs.map((j) => (
                      <option key={j.id} value={j.id}>
                        {j.job_title} — {j.company_name}
                      </option>
                    ))}
                  </Select>
                </div>

                {interviewType === 'project' ? (
                  <div className="space-y-1.5">
                    <Label htmlFor="interview-project">Focus Project</Label>
                    <Select
                      id="interview-project"
                      value={selectedProjectId}
                      onChange={(e) => setSelectedProjectId(e.target.value)}
                    >
                      <option value="">All Candidate Projects</option>
                      {projects.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.project_title}
                        </option>
                      ))}
                    </Select>
                  </div>
                ) : (
                  <div className="space-y-1.5">
                    <Label htmlFor="interview-focus">Focus Topic (Optional)</Label>
                    <Input
                      id="interview-focus"
                      value={focusTopic}
                      onChange={(e) => setFocusTopic(e.target.value)}
                      placeholder="e.g., LangGraph, SQL Joins, System Design"
                    />
                  </div>
                )}
              </div>

              <div className="flex items-center justify-between pt-2">
                <span className="text-xs text-slate-500">
                  {voiceSupported
                    ? 'Voice & text answers supported in this browser.'
                    : 'Text-only answer mode (browser speech API unavailable).'}
                </span>
                <Button type="submit" disabled={isStarting}>
                  <Play className="mr-1.5 h-4 w-4" />
                  {isStarting ? 'Starting Interview...' : 'Start Mock Interview'}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        {/* Right: Integrated Context & Performance Snapshot */}
        <div className="space-y-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm">
                <Bot className="h-4 w-4 text-teal-600" />
                Integrated Candidate Context
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs text-slate-600">
              <div>
                <span className="font-semibold text-slate-900">Target Role: </span>
                {contextData?.target_role || contextData?.career_goal || 'Not set'}
              </div>
              <div>
                <span className="font-semibold text-slate-900">Extracted Skills: </span>
                {(contextData?.extracted_skills || []).slice(0, 6).join(', ') || 'None yet'}
              </div>
              <div>
                <span className="font-semibold text-slate-900">Skill Gaps (#40): </span>
                {(contextData?.skill_gaps || []).slice(0, 4).map((g) => g.skill_name).join(', ') || 'None'}
              </div>
              <div>
                <span className="font-semibold text-slate-900">Roadmap Progress (#41–42): </span>
                {contextData?.has_roadmap
                  ? `${contextData.overall_progress_percentage ?? 0}%`
                  : 'No active roadmap'}
              </div>
              <div>
                <span className="font-semibold text-slate-900">Recent Assessments (#44): </span>
                {(contextData?.recent_assessments || []).length > 0
                  ? `${contextData.recent_assessments[0].skill_name} (${contextData.recent_assessments[0].percentage}%)`
                  : 'No attempts yet'}
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-2 text-sm">
                <BarChart3 className="h-4 w-4 text-teal-600" />
                Performance Comparison
              </CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-3 text-xs">
              <div className="rounded-lg bg-slate-50 p-2.5">
                <p className="text-slate-500">Completed</p>
                <p className="text-lg font-bold text-slate-900">
                  {analytics.completed_sessions || 0}
                </p>
              </div>
              <div className="rounded-lg bg-slate-50 p-2.5">
                <p className="text-slate-500">Avg Overall</p>
                <p className="text-lg font-bold text-teal-700">
                  {analytics.average_overall_score || 0}%
                </p>
              </div>
              <div className="rounded-lg bg-slate-50 p-2.5">
                <p className="text-slate-500">Avg Technical</p>
                <p className="text-lg font-bold text-slate-900">
                  {analytics.average_technical_score || 0}%
                </p>
              </div>
              <div className="rounded-lg bg-slate-50 p-2.5">
                <p className="text-slate-500">Best Score</p>
                <p className="text-lg font-bold text-emerald-700">
                  {analytics.best_score || 0}%
                </p>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>

      {/* Interview History */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <History className="h-5 w-5 text-teal-600" />
            Interview History
          </CardTitle>
        </CardHeader>
        <CardContent>
          {historyData.items.length === 0 ? (
            <EmptyState
              icon={Award}
              title="No mock interviews yet"
              description="Configure an interview above to start practicing with dynamic AI questions and detailed evaluation."
            />
          ) : (
            <div className="space-y-3">
              {historyData.items.map((item) => (
                <div
                  key={item.id}
                  className="flex flex-col gap-3 rounded-xl border border-slate-200 p-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-slate-900 capitalize">
                        {item.interview_type.replace('_', ' ')} Interview
                      </span>
                      <Badge className={DIFFICULTY_BADGE[item.difficulty] || ''}>
                        {item.difficulty}
                      </Badge>
                      <Badge variant="outline">
                        {item.status === 'completed' ? 'Completed' : 'In Progress'}
                      </Badge>
                    </div>
                    <p className="text-xs text-slate-500">
                      Role: {item.target_role || 'General'} · {item.answered_turns}/{item.total_turns} answered · {item.duration_minutes} mins
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {item.status === 'completed' && (
                      <Badge className="bg-teal-600 text-white">
                        {item.overall_score}/100
                      </Badge>
                    )}
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => handleViewSession(item.id)}
                    >
                      {item.status === 'completed' ? 'View Report' : 'Resume'}
                      <ArrowRight className="ml-1 h-3.5 w-3.5" />
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => handleRestartSession(item.id)}
                      title="Restart with same settings"
                    >
                      <RotateCcw className="h-4 w-4" />
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => handleDeleteSession(item.id)}
                      title="Delete interview history"
                    >
                      <Trash2 className="h-4 w-4 text-red-500" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
