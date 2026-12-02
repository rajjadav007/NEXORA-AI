import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  AlertTriangle,
  Bookmark,
  BookmarkCheck,
  BookOpen,
  Bot,
  Check,
  Code2,
  Compass,
  Copy,
  Eraser,
  GraduationCap,
  HelpCircle,
  History,
  Menu,
  MessageSquarePlus,
  RefreshCw,
  Send,
  Sparkles,
  Target,
  Trash2,
  User,
  Wrench,
  X,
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
  LoadingIndicator,
  Select,
  Textarea,
} from '../components/ui';
import {
  clearConversation,
  createConversation,
  deleteConversation,
  getConversation,
  getLearningAssistantContext,
  listConversations,
  listSavedLearningItems,
  sendLearningMessage,
  toggleMessageBookmark,
} from '../services/learningAssistantService';
import { cn } from '../utils/cn';

const MODE_CONFIG = [
  {
    id: 'explain',
    label: 'Explain',
    icon: BookOpen,
    description: 'Simple concepts, analogies & step-by-step tutorials',
  },
  {
    id: 'code',
    label: 'Code',
    icon: Code2,
    description: 'Examples, line-by-line walkthroughs, debugging & Big-O',
  },
  {
    id: 'practice',
    label: 'Practice',
    icon: HelpCircle,
    description: 'Quizzes, MCQs, coding challenges & answer review',
  },
  {
    id: 'interview',
    label: 'Interview',
    icon: GraduationCap,
    description: 'Interactive technical interview prep & feedback',
  },
];

const MODE_BADGE_CLASS = {
  explain: 'border-teal-200 bg-teal-50 text-teal-800',
  code: 'border-indigo-200 bg-indigo-50 text-indigo-800',
  practice: 'border-amber-200 bg-amber-50 text-amber-800',
  interview: 'border-emerald-200 bg-emerald-50 text-emerald-800',
};

const DIFFICULTY_OPTIONS = [
  { value: 'beginner', label: 'Beginner' },
  { value: 'intermediate', label: 'Intermediate' },
  { value: 'advanced', label: 'Advanced' },
];

export function LearningAssistantPage() {
  const [searchParams] = useSearchParams();
  const initialRoadmapId = searchParams.get('roadmapId') || '';
  const initialTopic = searchParams.get('topic') || '';

  const [selectedRoadmapId, setSelectedRoadmapId] = useState(initialRoadmapId);
  const [mode, setMode] = useState('explain');
  const [difficulty, setDifficulty] = useState('intermediate');

  const [contextData, setContextData] = useState(null);
  const [conversations, setConversations] = useState([]);
  const [savedItems, setSavedItems] = useState([]);
  const [activeConversation, setActiveConversation] = useState(null);
  const [sidebarTab, setSidebarTab] = useState('history'); // history | saved
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);

  const [messageInput, setMessageInput] = useState(
    initialTopic ? `Explain "${initialTopic}" clearly with a practical example.` : ''
  );
  const [showCodeEditor, setShowCodeEditor] = useState(false);
  const [codeSnippet, setCodeSnippet] = useState('');
  const [codeLanguage, setCodeLanguage] = useState('python');

  const [isInitialLoading, setIsInitialLoading] = useState(true);
  const [isLoadingConv, setIsLoadingConv] = useState(false);
  const [isSending, setIsSending] = useState(false);
  const [error, setError] = useState('');
  const [failedTurnPayload, setFailedTurnPayload] = useState(null);
  const [copiedMessageId, setCopiedMessageId] = useState(null);
  const [showContextDetails, setShowContextDetails] = useState(false);

  const messagesEndRef = useRef(null);

  const scrollToBottom = useCallback(() => {
    if (messagesEndRef.current && typeof messagesEndRef.current.scrollIntoView === 'function') {
      messagesEndRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, []);

  const loadContext = useCallback(async (rmId, targetMode) => {
    try {
      const res = await getLearningAssistantContext({
        roadmapId: rmId || null,
        mode: targetMode || 'explain',
      });
      const data = res?.data || null;
      setContextData(data);
      if (data?.has_roadmap && !rmId && data.roadmap_id) {
        setSelectedRoadmapId(data.roadmap_id);
      }
      return data;
    } catch {
      return null;
    }
  }, []);

  const refreshSidebarData = useCallback(async () => {
    const [convRes, savedRes] = await Promise.all([
      listConversations().catch(() => ({ data: [] })),
      listSavedLearningItems('all').catch(() => ({ data: [] })),
    ]);
    setConversations(convRes?.data || []);
    setSavedItems(savedRes?.data || []);
  }, []);

  useEffect(() => {
    let active = true;
    async function init() {
      setIsInitialLoading(true);
      setError('');
      try {
        const [ctxRes, convRes, savedRes] = await Promise.all([
          getLearningAssistantContext({
            roadmapId: initialRoadmapId || null,
            mode: 'explain',
          }),
          listConversations().catch(() => ({ data: [] })),
          listSavedLearningItems('all').catch(() => ({ data: [] })),
        ]);
        if (!active) return;

        const ctx = ctxRes?.data || null;
        setContextData(ctx);
        if (ctx?.current_skill_level) {
          setDifficulty(ctx.current_skill_level);
        }
        if (!initialRoadmapId && ctx?.roadmap_id) {
          setSelectedRoadmapId(ctx.roadmap_id);
        }

        const convList = convRes?.data || [];
        setConversations(convList);
        setSavedItems(savedRes?.data || []);

        if (convList.length > 0 && !initialTopic) {
          const firstDetail = await getConversation(convList[0].id).catch(() => null);
          if (active && firstDetail?.data) {
            setActiveConversation(firstDetail.data);
            setMode(firstDetail.data.mode || 'explain');
            setDifficulty(firstDetail.data.difficulty || ctx?.current_skill_level || 'intermediate');
          }
        }
      } catch (err) {
        if (active) setError(err.message || 'Failed to initialize AI Learning Assistant.');
      } finally {
        if (active) setIsInitialLoading(false);
      }
    }
    init();
    return () => {
      active = false;
    };
  }, [initialRoadmapId, initialTopic]);

  useEffect(() => {
    loadContext(selectedRoadmapId, mode);
  }, [selectedRoadmapId, mode, loadContext]);

  useEffect(() => {
    if (activeConversation?.messages?.length) {
      scrollToBottom();
    }
  }, [activeConversation?.messages?.length, scrollToBottom]);

  const handleSelectConversation = async (convId) => {
    setIsLoadingConv(true);
    setError('');
    setFailedTurnPayload(null);
    setMobileSidebarOpen(false);
    try {
      const res = await getConversation(convId);
      if (res?.data) {
        setActiveConversation(res.data);
        setMode(res.data.mode || 'explain');
        setDifficulty(res.data.difficulty || 'intermediate');
        if (res.data.roadmap_id) setSelectedRoadmapId(res.data.roadmap_id);
      }
    } catch (err) {
      setError(err.message || 'Could not load conversation.');
    } finally {
      setIsLoadingConv(false);
    }
  };

  const handleNewConversation = async () => {
    setError('');
    setFailedTurnPayload(null);
    setMobileSidebarOpen(false);
    try {
      const res = await createConversation({
        mode,
        difficulty,
        roadmapId: selectedRoadmapId || null,
        currentTopic: contextData?.current_topic?.title || null,
      });
      if (res?.data) {
        setActiveConversation(res.data);
        await refreshSidebarData();
      }
    } catch (err) {
      setError(err.message || 'Could not start a new conversation.');
    }
  };

  const handleDeleteConversation = async (convId, e) => {
    e?.stopPropagation();
    setError('');
    try {
      await deleteConversation(convId);
      if (activeConversation?.id === convId) {
        setActiveConversation(null);
      }
      await refreshSidebarData();
    } catch (err) {
      setError(err.message || 'Failed to delete conversation.');
    }
  };

  const handleClearConversation = async () => {
    if (!activeConversation?.id) return;
    setError('');
    try {
      const res = await clearConversation(activeConversation.id);
      if (res?.data) {
        setActiveConversation(res.data);
        await refreshSidebarData();
      }
    } catch (err) {
      setError(err.message || 'Failed to clear conversation.');
    }
  };

  const executeSend = async (turnPayload) => {
    setIsSending(true);
    setError('');
    setFailedTurnPayload(null);
    try {
      const res = await sendLearningMessage(turnPayload);
      const data = res?.data;
      if (!data) return;

      setActiveConversation((prev) => {
        const prevMessages = prev && prev.id === data.conversation.id ? prev.messages : [];
        return {
          ...data.conversation,
          context_snapshot: prev?.context_snapshot || {},
          messages: [...prevMessages, data.user_message, data.assistant_message],
        };
      });

      if (turnPayload.action !== 'quiz_from_message') {
        setMessageInput('');
        if (turnPayload.codeSnippet) {
          setCodeSnippet('');
          setShowCodeEditor(false);
        }
      }
      await refreshSidebarData();
    } catch (err) {
      setError(err.message || 'AI Learning Assistant could not generate a response.');
      setFailedTurnPayload(turnPayload);
    } finally {
      setIsSending(false);
    }
  };

  const handleSendSubmit = async (e, overrideAction = 'chat', overrideMessage = null) => {
    if (e) e.preventDefault();
    const rawMsg = overrideMessage !== null ? overrideMessage : messageInput;
    const cleaned = String(rawMsg || '').trim();
    if (!cleaned && !codeSnippet.trim()) return;

    const finalMsg = cleaned || 'Please debug and explain the submitted code snippet.';
    const payload = {
      conversationId: activeConversation?.id || null,
      message: finalMsg,
      mode,
      difficulty,
      action: overrideAction,
      codeSnippet: codeSnippet.trim() || null,
      codeLanguage: codeSnippet.trim() ? codeLanguage : null,
      roadmapId: selectedRoadmapId || null,
    };
    await executeSend(payload);
  };

  const handleGenerateQuizFromMessage = async (msg) => {
    setMode('practice');
    await executeSend({
      conversationId: activeConversation?.id || null,
      message: 'Generate an interactive quiz based on your previous explanation.',
      mode: 'practice',
      difficulty,
      action: 'quiz_from_message',
      sourceMessageId: msg.id,
      roadmapId: selectedRoadmapId || null,
    });
  };

  const handleToggleSave = async (msg, field) => {
    setError('');
    const nextValue = field === 'bookmark' ? !msg.is_bookmarked : !msg.is_saved_explanation;
    try {
      const res = await toggleMessageBookmark(msg.id, {
        isBookmarked: field === 'bookmark' ? nextValue : undefined,
        isSavedExplanation: field === 'save' ? nextValue : undefined,
      });
      const updated = res?.data;
      if (updated) {
        setActiveConversation((prev) =>
          prev
            ? {
                ...prev,
                messages: prev.messages.map((m) => (m.id === updated.id ? updated : m)),
              }
            : prev
        );
        await refreshSidebarData();
      }
    } catch (err) {
      setError(err.message || 'Failed to update saved item.');
    }
  };

  const handleCopyMessage = async (msg) => {
    try {
      await navigator.clipboard.writeText(msg.content || '');
      setCopiedMessageId(msg.id);
      setTimeout(() => setCopiedMessageId(null), 1600);
    } catch {
      setCopiedMessageId(null);
    }
  };

  const handleUseSuggestedPrompt = (promptText) => {
    setMessageInput(promptText);
  };

  const activeModeInfo = useMemo(
    () => MODE_CONFIG.find((m) => m.id === mode) || MODE_CONFIG[0],
    [mode]
  );

  const messages = activeConversation?.messages || [];

  if (isInitialLoading) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="AI Learning Assistant & Doubt Solver"
          description="Personalized local-LLM tutor synced with your resume skills, skill gaps, roadmap, and learning progress."
          badge="Phase 7 · Ollama Tutor"
        />
        <Card>
          <CardContent className="py-16">
            <LoadingIndicator size="lg" label="Loading personalized learning context and conversation history..." />
          </CardContent>
        </Card>
      </div>
    );
  }

  const renderSidebarContent = () => (
    <div className="flex h-full flex-col">
      <div className="border-b border-slate-200 p-3 space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <Button
            type="button"
            onClick={handleNewConversation}
            className="w-full gap-2"
            size="sm"
          >
            <MessageSquarePlus className="h-4 w-4" />
            <span>New Conversation</span>
          </Button>
          {mobileSidebarOpen && (
            <button
              type="button"
              onClick={() => setMobileSidebarOpen(false)}
              className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 lg:hidden"
              aria-label="Close conversation sidebar"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>

        <div className="grid grid-cols-2 rounded-lg bg-slate-100 p-1 text-xs font-medium">
          <button
            type="button"
            onClick={() => setSidebarTab('history')}
            className={cn(
              'flex items-center justify-center gap-1.5 rounded-md py-1.5 transition-colors',
              sidebarTab === 'history' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
            )}
          >
            <History className="h-3.5 w-3.5" />
            <span>History ({conversations.length})</span>
          </button>
          <button
            type="button"
            onClick={() => setSidebarTab('saved')}
            className={cn(
              'flex items-center justify-center gap-1.5 rounded-md py-1.5 transition-colors',
              sidebarTab === 'saved' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
            )}
          >
            <Bookmark className="h-3.5 w-3.5" />
            <span>Saved ({savedItems.length})</span>
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-2.5 space-y-1.5">
        {sidebarTab === 'history' ? (
          conversations.length === 0 ? (
            <p className="px-2 py-6 text-center text-xs text-slate-500">
              No saved conversations yet. Start asking a technical doubt below.
            </p>
          ) : (
            conversations.map((conv) => {
              const isSelected = activeConversation?.id === conv.id;
              return (
                <div
                  key={conv.id}
                  onClick={() => handleSelectConversation(conv.id)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') handleSelectConversation(conv.id);
                  }}
                  className={cn(
                    'group flex flex-col gap-1 rounded-lg border p-2.5 text-left transition-colors cursor-pointer',
                    isSelected
                      ? 'border-teal-300 bg-teal-50/70'
                      : 'border-transparent hover:border-slate-200 hover:bg-slate-50'
                  )}
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="line-clamp-1 text-xs font-semibold text-slate-900">
                      {conv.title}
                    </span>
                    <button
                      type="button"
                      onClick={(e) => handleDeleteConversation(conv.id, e)}
                      aria-label={`Delete conversation ${conv.title}`}
                      className="rounded p-1 text-slate-400 opacity-75 hover:bg-red-50 hover:text-red-600 hover:opacity-100"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <div className="flex items-center justify-between gap-1.5">
                    <span
                      className={cn(
                        'inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-medium capitalize',
                        MODE_BADGE_CLASS[conv.mode] || MODE_BADGE_CLASS.explain
                      )}
                    >
                      {conv.mode}
                    </span>
                    <span className="text-[11px] text-slate-400">
                      {conv.message_count} msg{conv.message_count === 1 ? '' : 's'}
                    </span>
                  </div>
                  {conv.last_message_preview && (
                    <p className="line-clamp-2 text-[11px] text-slate-500">
                      {conv.last_message_preview}
                    </p>
                  )}
                </div>
              );
            })
          )
        ) : savedItems.length === 0 ? (
          <p className="px-2 py-6 text-center text-xs text-slate-500">
            Bookmark an AI answer or save an explanation to keep quick study notes here.
          </p>
        ) : (
          savedItems.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => handleSelectConversation(item.conversation_id)}
              className="w-full rounded-lg border border-slate-200 bg-white p-2.5 text-left hover:border-teal-300 hover:bg-teal-50/40 transition-colors"
            >
              <div className="flex items-center justify-between gap-2 mb-1">
                <span className="line-clamp-1 text-xs font-semibold text-slate-900">
                  {item.saved_title || item.conversation_title}
                </span>
                <div className="flex items-center gap-1 shrink-0">
                  {item.is_bookmarked && <BookmarkCheck className="h-3.5 w-3.5 text-amber-500" />}
                  {item.is_saved_explanation && <Sparkles className="h-3.5 w-3.5 text-teal-600" />}
                </div>
              </div>
              <p className="line-clamp-3 text-[11px] text-slate-600">{item.content}</p>
            </button>
          ))
        )}
      </div>
    </div>
  );

  return (
    <div className="space-y-4">
      <PageHeader
        title="AI Learning Assistant & Doubt Solver"
        description="Personalized technical tutor powered by local Ollama & LangChain, integrated with your profile, skill gaps, roadmap, and learning progress."
        badge="Phase 7 · Feature 43"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="lg:hidden gap-1.5"
              onClick={() => setMobileSidebarOpen(true)}
            >
              <Menu className="h-4 w-4" />
              <span>Sessions ({conversations.length})</span>
            </Button>
            {contextData?.available_roadmaps?.length > 0 && (
              <div className="w-56">
                <Select
                  aria-label="Select active roadmap context"
                  value={selectedRoadmapId}
                  onChange={(e) => setSelectedRoadmapId(e.target.value)}
                  className="h-9 text-xs"
                >
                  {contextData.available_roadmaps.map((rm) => (
                    <option key={rm.id} value={rm.id}>
                      {rm.title}
                    </option>
                  ))}
                </Select>
              </div>
            )}
          </div>
        }
      />

      {/* Roadmap & Profile Context Bar */}
      {contextData && (
        <Card className="border-teal-200/80 bg-gradient-to-r from-teal-50/60 via-white to-slate-50/70">
          <CardContent className="p-3.5 sm:p-4">
            <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <Badge variant="primary" className="gap-1">
                  <Target className="h-3 w-3" />
                  {contextData.target_role || contextData.career_goal || 'General Technical Tutor'}
                </Badge>
                {contextData.current_topic ? (
                  <Badge variant="info" className="gap-1">
                    <Compass className="h-3 w-3" />
                    Current Topic: {contextData.current_topic.skill_name} — {contextData.current_topic.title}
                  </Badge>
                ) : (
                  <Link to="/career" className="text-xs font-medium text-teal-700 hover:underline">
                    Create a roadmap for topic-aware tutoring →
                  </Link>
                )}
                {contextData.has_roadmap && (
                  <Badge variant="secondary">
                    Progress: {contextData.overall_progress_percentage}% · {contextData.total_learning_hours}h
                  </Badge>
                )}
                {contextData.weak_topics?.length > 0 && (
                  <Badge variant="warning" className="gap-1">
                    <AlertTriangle className="h-3 w-3" />
                    Needs revision: {contextData.weak_topics[0].skill_name}
                  </Badge>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {contextData.current_topic && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="h-7 text-xs"
                    onClick={() =>
                      handleUseSuggestedPrompt(
                        `Teach me "${contextData.current_topic.title}" (${contextData.current_topic.skill_name}) step by step and give me a quick practice exercise.`
                      )
                    }
                  >
                    Learn Current Topic
                  </Button>
                )}
                {contextData.weak_topics?.length > 0 && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="h-7 text-xs"
                    onClick={() =>
                      handleUseSuggestedPrompt(
                        `Help me revise ${contextData.weak_topics[0].skill_name} (${contextData.weak_topics[0].reason}) with core concepts and a quick check.`
                      )
                    }
                  >
                    Revise {contextData.weak_topics[0].skill_name}
                  </Button>
                )}
                <button
                  type="button"
                  onClick={() => setShowContextDetails((v) => !v)}
                  className="text-xs font-medium text-slate-600 hover:text-teal-700 underline-offset-2 hover:underline"
                >
                  {showContextDetails ? 'Hide context' : 'View integrated context'}
                </button>
              </div>
            </div>

            {showContextDetails && (
              <div className="mt-3 grid grid-cols-1 gap-3 border-t border-slate-200 pt-3 text-xs sm:grid-cols-3">
                <div>
                  <p className="font-semibold text-slate-800 mb-1">Candidate & Resume Skills</p>
                  <p className="text-slate-600">
                    {contextData.candidate_profile?.full_name || 'Candidate'}
                    {contextData.candidate_profile?.current_role ? ` · ${contextData.candidate_profile.current_role}` : ''}
                  </p>
                  <p className="mt-1 text-slate-500">
                    Skills: {contextData.candidate_profile?.extracted_skills?.slice(0, 8).join(', ') || 'No resume parsed yet'}
                  </p>
                </div>
                <div>
                  <p className="font-semibold text-slate-800 mb-1">Priority Skill Gaps (Feature #40)</p>
                  <p className="text-slate-600">
                    {contextData.skill_gaps?.length
                      ? contextData.skill_gaps
                          .slice(0, 5)
                          .map((g) => `${g.skill_name} (${g.priority})`)
                          .join(', ')
                      : 'No skill gap analysis linked yet.'}
                  </p>
                </div>
                <div>
                  <p className="font-semibold text-slate-800 mb-1">Recommended Exercises & Revisions</p>
                  <ul className="space-y-0.5 text-slate-600 list-disc pl-4">
                    {(contextData.recommended_revisions.length
                      ? contextData.recommended_revisions
                      : contextData.recommended_exercises
                    )
                      .slice(0, 3)
                      .map((item, idx) => (
                        <li key={idx}>{item}</li>
                      ))}
                    {!contextData.recommended_revisions.length && !contextData.recommended_exercises.length && (
                      <li>Ask any technical question or select a roadmap to get tailored exercises.</li>
                    )}
                  </ul>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Mobile Sidebar Overlay */}
      {mobileSidebarOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-900/40"
            onClick={() => setMobileSidebarOpen(false)}
          />
          <div className="relative z-10 w-80 max-w-[85vw] bg-white shadow-xl h-full">
            {renderSidebarContent()}
          </div>
        </div>
      )}

      {/* Main Split Chat Workspace */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Desktop Sidebar */}
        <Card className="hidden lg:flex lg:col-span-3 flex-col h-[680px] overflow-hidden">
          {renderSidebarContent()}
        </Card>

        {/* Chat Panel */}
        <Card className="lg:col-span-9 flex flex-col h-[680px] overflow-hidden">
          {/* Toolbar: Modes, Difficulty, Clear */}
          <CardHeader className="border-b border-slate-200 bg-slate-50/70 p-3 sm:p-4 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5" role="tablist" aria-label="Learning modes">
                {MODE_CONFIG.map((item) => {
                  const Icon = item.icon;
                  const active = mode === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      role="tab"
                      aria-selected={active}
                      onClick={() => {
                        setMode(item.id);
                        if (item.id === 'code') setShowCodeEditor(true);
                      }}
                      className={cn(
                        'inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-all border',
                        active
                          ? 'border-teal-600 bg-teal-600 text-white shadow-xs'
                          : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-100'
                      )}
                    >
                      <Icon className="h-3.5 w-3.5" />
                      <span>{item.label}</span>
                    </button>
                  );
                })}
              </div>

              <div className="flex items-center gap-2">
                <div className="w-36">
                  <Select
                    aria-label="Explanation difficulty level"
                    value={difficulty}
                    onChange={(e) => setDifficulty(e.target.value)}
                    className="h-8 text-xs"
                  >
                    {DIFFICULTY_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </Select>
                </div>
                {activeConversation && messages.length > 0 && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="h-8 gap-1 text-xs"
                    onClick={handleClearConversation}
                    title="Clear messages in this conversation"
                  >
                    <Eraser className="h-3.5 w-3.5" />
                    <span className="hidden sm:inline">Clear</span>
                  </Button>
                )}
              </div>
            </div>
            <p className="text-xs text-slate-500">
              <span className="font-medium text-slate-700">{activeModeInfo.label} Mode:</span>{' '}
              {activeModeInfo.description}
            </p>
          </CardHeader>

          {/* Message History */}
          <div className="flex-1 overflow-y-auto p-4 space-y-4 bg-white">
            {isLoadingConv ? (
              <div className="py-12">
                <LoadingIndicator label="Loading conversation history..." />
              </div>
            ) : messages.length === 0 ? (
              <div className="py-6 space-y-6">
                <EmptyState
                  icon={Bot}
                  title="Ask Any Technical Doubt or Start Practicing"
                  description={`Your tutor is running in ${activeModeInfo.label} Mode (${difficulty}) using your local Ollama model${contextData?.current_topic ? `, aligned to "${contextData.current_topic.title}"` : ''}.`}
                  className="border-dashed"
                />

                {contextData?.suggested_prompts?.length > 0 && (
                  <div className="max-w-2xl mx-auto space-y-2">
                    <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                      Suggested Prompts for {activeModeInfo.label} Mode
                    </p>
                    <div className="grid grid-cols-1 gap-2">
                      {contextData.suggested_prompts.map((promptText, idx) => (
                        <button
                          key={idx}
                          type="button"
                          onClick={() => handleUseSuggestedPrompt(promptText)}
                          className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 bg-slate-50/70 px-3.5 py-2.5 text-left text-xs font-medium text-slate-700 hover:border-teal-300 hover:bg-teal-50/60 transition-colors"
                        >
                          <span>{promptText}</span>
                          <Sparkles className="h-3.5 w-3.5 shrink-0 text-teal-600" />
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              messages.map((msg) => {
                const isUser = msg.role === 'user';
                return (
                  <div
                    key={msg.id}
                    className={cn('flex gap-3', isUser ? 'justify-end' : 'justify-start')}
                  >
                    {!isUser && (
                      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-teal-600 text-white mt-0.5">
                        <Bot className="h-4 w-4" />
                      </div>
                    )}

                    <div
                      className={cn(
                        'max-w-[88%] sm:max-w-[80%] rounded-xl px-4 py-3 text-sm',
                        isUser
                          ? 'bg-teal-600 text-white shadow-xs'
                          : 'border border-slate-200 bg-slate-50/80 text-slate-800'
                      )}
                    >
                      <div className="mb-1.5 flex items-center justify-between gap-3 text-[11px]">
                        <span className={cn('font-semibold', isUser ? 'text-teal-100' : 'text-slate-600')}>
                          {isUser ? 'You' : 'Nexora AI Tutor'}
                        </span>
                        <span
                          className={cn(
                            'rounded px-1.5 py-0.5 capitalize font-medium',
                            isUser ? 'bg-teal-700/70 text-teal-50' : 'bg-white text-slate-500 border border-slate-200'
                          )}
                        >
                          {msg.mode}
                        </span>
                      </div>

                      {isUser ? (
                        <div className="whitespace-pre-wrap leading-relaxed text-sm">{msg.content}</div>
                      ) : (
                        <MarkdownRenderer content={msg.content} />
                      )}

                      {!isUser && (
                        <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-slate-200/80 pt-2">
                          <button
                            type="button"
                            onClick={() => handleToggleSave(msg, 'save')}
                            className={cn(
                              'inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium transition-colors border',
                              msg.is_saved_explanation
                                ? 'border-teal-300 bg-teal-50 text-teal-800'
                                : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-100'
                            )}
                          >
                            <Sparkles className="h-3 w-3" />
                            <span>{msg.is_saved_explanation ? 'Saved' : 'Save Explanation'}</span>
                          </button>

                          <button
                            type="button"
                            onClick={() => handleToggleSave(msg, 'bookmark')}
                            className={cn(
                              'inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium transition-colors border',
                              msg.is_bookmarked
                                ? 'border-amber-300 bg-amber-50 text-amber-800'
                                : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-100'
                            )}
                          >
                            {msg.is_bookmarked ? (
                              <BookmarkCheck className="h-3 w-3" />
                            ) : (
                              <Bookmark className="h-3 w-3" />
                            )}
                            <span>{msg.is_bookmarked ? 'Bookmarked' : 'Bookmark'}</span>
                          </button>

                          <button
                            type="button"
                            disabled={isSending}
                            onClick={() => handleGenerateQuizFromMessage(msg)}
                            className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-600 hover:border-teal-300 hover:text-teal-700 disabled:opacity-50"
                          >
                            <HelpCircle className="h-3 w-3" />
                            <span>Quiz Me on This</span>
                          </button>

                          <button
                            type="button"
                            onClick={() => handleCopyMessage(msg)}
                            className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-100"
                          >
                            {copiedMessageId === msg.id ? (
                              <>
                                <Check className="h-3 w-3 text-emerald-600" />
                                <span>Copied</span>
                              </>
                            ) : (
                              <>
                                <Copy className="h-3 w-3" />
                                <span>Copy</span>
                              </>
                            )}
                          </button>
                        </div>
                      )}
                    </div>

                    {isUser && (
                      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-slate-200 text-slate-700 mt-0.5">
                        <User className="h-4 w-4" />
                      </div>
                    )}
                  </div>
                );
              })
            )}

            {isSending && (
              <div className="flex items-start gap-3">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-teal-600 text-white">
                  <Bot className="h-4 w-4" />
                </div>
                <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3">
                  <LoadingIndicator size="sm" label="Thinking with local Ollama model..." />
                </div>
              </div>
            )}

            {error && (
              <Alert variant="destructive" onClose={() => setError('')}>
                <AlertDescription className="flex flex-wrap items-center justify-between gap-2">
                  <span>{error}</span>
                  {failedTurnPayload && (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => executeSend(failedTurnPayload)}
                      disabled={isSending}
                      className="gap-1.5 bg-white"
                    >
                      <RefreshCw className="h-3.5 w-3.5" />
                      <span>Retry</span>
                    </Button>
                  )}
                </AlertDescription>
              </Alert>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Input Composer */}
          <form onSubmit={(e) => handleSendSubmit(e, 'chat')} className="border-t border-slate-200 bg-slate-50/70 p-3 space-y-2">
            {showCodeEditor && (
              <div className="rounded-lg border border-slate-200 bg-white p-2.5 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-semibold text-slate-700">Code Snippet (for explanation or debugging)</span>
                    <div className="w-32">
                      <Select
                        aria-label="Code language"
                        value={codeLanguage}
                        onChange={(e) => setCodeLanguage(e.target.value)}
                        className="h-7 text-xs"
                      >
                        <option value="python">Python</option>
                        <option value="javascript">JavaScript</option>
                        <option value="typescript">TypeScript</option>
                        <option value="sql">SQL</option>
                        <option value="java">Java</option>
                        <option value="cpp">C++</option>
                      </Select>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setShowCodeEditor(false)}
                    className="text-xs text-slate-500 hover:text-slate-800"
                  >
                    Hide
                  </button>
                </div>
                <Textarea
                  rows={4}
                  value={codeSnippet}
                  onChange={(e) => setCodeSnippet(e.target.value)}
                  placeholder="Paste code to explain line-by-line or debug..."
                  className="font-mono text-xs"
                />
              </div>
            )}

            <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
              <div className="flex-1">
                <Textarea
                  rows={2}
                  value={messageInput}
                  onChange={(e) => setMessageInput(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault();
                      handleSendSubmit(null, 'chat');
                    }
                  }}
                  placeholder={
                    mode === 'code'
                      ? 'Ask for a code example, complexity analysis, or paste buggy code...'
                      : mode === 'practice'
                      ? 'Ask for a quiz, coding challenge, or type your answer to evaluate...'
                      : mode === 'interview'
                      ? 'Start a mock interview or type your answer for feedback...'
                      : 'Ask any technical doubt, concept, or roadmap topic... (Enter to send)'
                  }
                  disabled={isSending}
                  className="min-h-[60px] bg-white text-sm"
                />
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setShowCodeEditor((v) => !v)}
                  className="h-10 gap-1"
                  title="Attach code snippet"
                >
                  <Code2 className="h-4 w-4" />
                  <span className="hidden sm:inline">Code</span>
                </Button>

                {codeSnippet.trim() && (
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    disabled={isSending}
                    onClick={() => handleSendSubmit(null, 'debug')}
                    className="h-10 gap-1"
                  >
                    <Wrench className="h-4 w-4" />
                    <span>Debug</span>
                  </Button>
                )}

                {(mode === 'practice' || mode === 'interview') && messageInput.trim() && messages.length > 0 && (
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    disabled={isSending}
                    onClick={() => handleSendSubmit(null, 'evaluate_answer')}
                    className="h-10 text-xs"
                  >
                    Evaluate Answer
                  </Button>
                )}

                <Button
                  type="submit"
                  disabled={isSending || (!messageInput.trim() && !codeSnippet.trim())}
                  className="h-10 gap-1.5 px-4"
                >
                  <Send className="h-4 w-4" />
                  <span>Send</span>
                </Button>
              </div>
            </div>
          </form>
        </Card>
      </div>
    </div>
  );
}
