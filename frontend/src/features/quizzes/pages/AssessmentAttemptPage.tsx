import { useCallback, useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  Bookmark,
  Check,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Circle,
  Clock3,
  Flag,
  Languages,
  LoaderCircle,
  Send,
  X,
} from 'lucide-react';
import { ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { paths } from '@/routes/paths';
import { useAuthStore } from '@/stores/authStore';
import { offlineStore, toPendingAttemptAnswers } from '@/pwa/offlineStore';
import { quizService } from '../api/quizService';
import {
  createRequestKey,
  formatRemainingTime,
  getQuestionStatus,
  getQuestionTypeLabel,
} from '../utils';
import type { Attempt, AttemptQuestion, AttemptReviewQuestion, OptionId } from '../types';

type Language = 'en' | 'te';

function percentage(value: number, total: number): number {
  return total > 0 ? Math.max(0, Math.min(100, (value / total) * 100)) : 0;
}

function OptionText({
  question,
  optionId,
  language,
}: {
  question: AttemptQuestion | AttemptReviewQuestion;
  optionId: OptionId;
  language: Language;
}) {
  return (
    <>
      {question.options.find((option) => option.option_id === optionId)?.[
        language === 'en' ? 'text_en' : 'text_te'
      ] ?? ''}
    </>
  );
}

function PerformanceSummary({
  title,
  rows,
}: {
  title: string;
  rows: { label: string; total: number; correct: number; accuracy: number }[];
}) {
  return (
    <section className="border border-slate-200 bg-white p-4 sm:p-5" aria-label={title}>
      <h2 className="text-lg font-semibold text-slate-950">{title}</h2>
      {rows.length === 0 ? (
        <p className="mt-3 text-sm text-slate-600">No performance breakdown is available.</p>
      ) : (
        <ul className="mt-3 space-y-4">
          {rows.map((row, index) => (
            <li key={`${row.label}-${String(index)}`}>
              <div className="flex flex-wrap items-baseline justify-between gap-2 text-sm">
                <span className="font-medium text-slate-800">{row.label}</span>
                <span className="text-xs tabular-nums text-slate-600">
                  {row.correct} / {row.total} correct · {row.accuracy}%
                </span>
              </div>
              <div
                className="mt-1.5 h-2 bg-slate-100"
                role="progressbar"
                aria-label={`${row.label} accuracy`}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.round(row.accuracy)}
              >
                <div
                  className="h-full bg-violet-700"
                  style={{ width: `${String(percentage(row.accuracy, 100))}%` }}
                />
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function SubmittedResult({
  attempt,
  language,
  onLanguageChange,
}: {
  attempt: Attempt;
  language: Language;
  onLanguageChange: (language: Language) => void;
}) {
  const result = attempt.result;
  const questions = result?.review ?? [];
  if (!result) {
    return (
      <section className="border border-amber-300 bg-amber-50 p-5" role="status">
        <h2 className="font-semibold text-amber-950">Your submission is being finalized</h2>
        <p className="mt-1 text-sm text-amber-900">
          Reload this page shortly to see the server-graded result.
        </p>
      </section>
    );
  }
  return (
    <div className="space-y-7">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-emerald-700">
            Assessment submitted
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">Your result</h1>
          <p className="mt-1 text-sm text-slate-600">
            {attempt.assessment.title} · Attempt {attempt.attempt_number}
          </p>
        </div>
        <div
          className="flex items-center gap-2 border border-slate-200 bg-white p-1"
          aria-label="Review language"
        >
          <button
            type="button"
            onClick={() => {
              onLanguageChange('en');
            }}
            aria-pressed={language === 'en'}
            className={`min-h-9 px-3 text-sm font-semibold ${language === 'en' ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-100'}`}
          >
            English
          </button>
          <button
            type="button"
            onClick={() => {
              onLanguageChange('te');
            }}
            aria-pressed={language === 'te'}
            className={`min-h-9 px-3 text-sm font-semibold ${language === 'te' ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-100'}`}
          >
            తెలుగు
          </button>
        </div>
      </header>

      <section
        className="grid gap-px border border-slate-200 bg-slate-200 sm:grid-cols-2 lg:grid-cols-4"
        aria-label="Score summary"
      >
        <div className="bg-white p-5">
          <p className="text-xs font-bold uppercase tracking-wide text-slate-500">Score</p>
          <p className="mt-2 text-3xl font-bold tabular-nums text-emerald-800">
            {result.score}
            <span className="ml-1 text-base font-semibold text-slate-500">
              / {result.maximum_score}
            </span>
          </p>
        </div>
        <div className="bg-white p-5">
          <p className="text-xs font-bold uppercase tracking-wide text-slate-500">Accuracy</p>
          <p className="mt-2 text-3xl font-bold tabular-nums text-slate-950">
            {result.accuracy}
            <span className="text-base">%</span>
          </p>
        </div>
        <div className="bg-white p-5">
          <p className="text-xs font-bold uppercase tracking-wide text-slate-500">Correct</p>
          <p className="mt-2 text-3xl font-bold tabular-nums text-emerald-800">
            {result.correct_count}
          </p>
          <p className="mt-1 text-sm text-slate-600">
            {result.incorrect_count} incorrect · {result.unanswered_count} unanswered
          </p>
        </div>
        <div className="bg-white p-5">
          <p className="text-xs font-bold uppercase tracking-wide text-slate-500">Negative marks</p>
          <p className="mt-2 text-3xl font-bold tabular-nums text-amber-800">
            {result.negative_marks}
          </p>
          <p className="mt-1 text-sm text-slate-600">
            {Math.floor(attempt.time_spent_seconds / 60)} min used
          </p>
        </div>
      </section>

      <div className="grid gap-4 lg:grid-cols-2">
        <PerformanceSummary
          title="Topic performance"
          rows={result.topic_performance.map((item) => ({
            label: item.topic_title,
            total: item.total,
            correct: item.correct,
            accuracy: item.accuracy,
          }))}
        />
        <PerformanceSummary
          title="Difficulty performance"
          rows={result.difficulty_performance.map((item) => ({
            label: item.difficulty.charAt(0).toUpperCase() + item.difficulty.slice(1),
            total: item.total,
            correct: item.correct,
            accuracy: item.accuracy,
          }))}
        />
      </div>

      <section className="border border-slate-200 bg-white">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-4 sm:px-6">
          <div>
            <h2 className="text-lg font-semibold text-slate-950">Question review</h2>
            <p className="mt-1 text-sm text-slate-600">
              Correct answers are revealed only after submission.
            </p>
          </div>
          <span className="inline-flex items-center gap-2 text-xs font-medium text-slate-500">
            <CheckCircle2 className="h-4 w-4 text-emerald-700" aria-hidden="true" />
            {questions.length} questions graded
          </span>
        </div>
        <ol className="divide-y divide-slate-200">
          {questions.map((question, index) => {
            const prompt = language === 'en' ? question.prompt_en : question.prompt_te;
            const explanation =
              language === 'en' ? question.explanation_en : question.explanation_te;
            const optionExplanations =
              language === 'en' ? question.option_explanations_en : question.option_explanations_te;
            return (
              <li key={`${question.question_id}-${String(index)}`} className="p-4 sm:p-6">
                <div className="flex items-start gap-3">
                  <span
                    className={`flex h-8 w-8 shrink-0 items-center justify-center text-sm font-bold ${question.is_correct ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'}`}
                  >
                    {String(index + 1).padStart(2, '0')}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`text-xs font-bold ${question.is_correct ? 'text-emerald-800' : 'text-rose-800'}`}
                      >
                        {question.is_correct ? 'Correct' : 'Review this answer'}
                      </span>
                      <span className="border border-violet-200 bg-violet-50 px-2 py-0.5 text-[10px] font-semibold text-violet-800">
                        {getQuestionTypeLabel(question.question_type)}
                      </span>
                      <span className="text-xs text-slate-500">
                        {question.topic.subject_title} / {question.topic.title}
                      </span>
                      {question.marks_awarded !== 0 && (
                        <span className="ml-auto text-xs font-semibold tabular-nums text-slate-600">
                          {question.marks_awarded > 0 ? '+' : ''}
                          {question.marks_awarded} marks
                        </span>
                      )}
                    </div>
                    <p
                      className="mt-3 whitespace-pre-wrap text-base leading-7 text-slate-900"
                      lang={language === 'te' ? 'te' : 'en'}
                    >
                      {prompt}
                    </p>
                    <div className="mt-4 grid gap-2">
                      {question.options.map((option) => {
                        const correct = option.option_id === question.correct_option_id;
                        const selected = option.option_id === question.selected_option_id;
                        return (
                          <div
                            key={option.option_id}
                            className={`border p-3 ${correct ? 'border-emerald-400 bg-emerald-50' : selected ? 'border-rose-300 bg-rose-50' : 'border-slate-200 bg-white'}`}
                          >
                            <div className="flex items-start gap-3">
                              <span
                                className={`flex h-6 w-6 shrink-0 items-center justify-center border text-xs font-bold ${correct ? 'border-emerald-700 bg-emerald-700 text-white' : selected ? 'border-rose-500 text-rose-800' : 'border-slate-300 text-slate-600'}`}
                              >
                                {option.option_id}
                              </span>
                              <div className="min-w-0 flex-1">
                                <p
                                  className="text-sm leading-6 text-slate-900"
                                  lang={language === 'te' ? 'te' : 'en'}
                                >
                                  <OptionText
                                    question={question}
                                    optionId={option.option_id}
                                    language={language}
                                  />
                                </p>
                                {optionExplanations[option.option_id] && (
                                  <p className="mt-1 text-xs leading-5 text-slate-600">
                                    {optionExplanations[option.option_id]}
                                  </p>
                                )}
                              </div>
                              <span className="text-[10px] font-bold uppercase tracking-wide">
                                {correct ? 'Correct' : selected ? 'Your choice' : ''}
                              </span>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                    <div className="mt-4 border-l-2 border-violet-500 bg-violet-50 px-4 py-3">
                      <p className="text-xs font-bold uppercase tracking-wide text-violet-900">
                        Explanation
                      </p>
                      <p
                        className="mt-1 text-sm leading-6 text-slate-800"
                        lang={language === 'te' ? 'te' : 'en'}
                      >
                        {explanation}
                      </p>
                    </div>
                    <p className="mt-3 text-xs text-slate-500">
                      Source: {question.source.title}
                      {question.source.pages.length
                        ? ` · page${question.source.pages.length > 1 ? 's' : ''} ${question.source.pages.join(', ')}`
                        : ''}
                    </p>
                  </div>
                </div>
              </li>
            );
          })}
        </ol>
      </section>
      <div className="flex flex-wrap gap-3">
        <Link
          to={paths.student.examinations}
          className="inline-flex min-h-11 items-center gap-2 bg-violet-800 px-4 text-sm font-semibold text-white hover:bg-violet-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-700"
        >
          Back to assessments <ArrowBack />
        </Link>
        <Link
          to={paths.student.analytics}
          className="inline-flex min-h-11 items-center gap-2 border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-800 hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-violet-700"
        >
          View analytics
        </Link>
      </div>
    </div>
  );
}

function ArrowBack() {
  return <ChevronLeft className="h-4 w-4" aria-hidden="true" />;
}

export function AssessmentAttemptPage() {
  const { attemptId = '' } = useParams();
  const queryClient = useQueryClient();
  const rawUserId = useAuthStore((state) => state.user?.id);
  const userId = rawUserId == null ? null : String(rawUserId);
  const [language, setLanguage] = useState<Language>('en');
  const [selectedIndex, setSelectedIndex] = useState(0);
  const [questions, setQuestions] = useState<AttemptQuestion[]>([]);
  const [dirty, setDirty] = useState(false);
  const [remaining, setRemaining] = useState(0);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [offlinePending, setOfflinePending] = useState(false);
  const initializedId = useRef<string | null>(null);
  const submittedAutomatically = useRef(false);
  const submissionKey = useRef(createRequestKey('submit'));
  const attemptQuery = useQuery({
    queryKey: ['quizzes', 'attempt', attemptId],
    queryFn: async () => {
      try {
        return await quizService.getAttempt(attemptId);
      } catch (error) {
        if (!userId) throw error;
        const saved = await offlineStore.getPendingAttempt(userId, attemptId);
        if (!saved?.attemptSnapshot) throw error;
        submissionKey.current = saved.submissionKey;
        return {
          ...saved.attemptSnapshot,
          questions: saved.attemptSnapshot.questions ?? [],
        };
      }
    },
    enabled: Boolean(attemptId),
    refetchInterval: (query) => (query.state.data?.status === 'in_progress' ? 30_000 : false),
  });
  const saveMutation = useMutation({
    mutationFn: (snapshot: AttemptQuestion[]) =>
      quizService.saveAnswers(
        attemptId,
        snapshot.map((question) => ({
          question_id: question.id,
          selected_option_id: question.selected_option_id,
          is_marked_for_review: question.is_marked_for_review,
        })),
      ),
    onSuccess: (_attempt, snapshot) => {
      if (JSON.stringify(snapshot) === JSON.stringify(questions)) setDirty(false);
    },
    onError: () => {
      const currentAttempt = attemptQuery.data;
      if (!userId || !currentAttempt) return;
      void offlineStore.savePendingAttempt({
        key: `${userId}:${attemptId}`,
        userId,
        attemptId,
        answers: toPendingAttemptAnswers(questions),
        submissionKey: submissionKey.current,
        state: 'draft',
        updatedAt: new Date().toISOString(),
        attemptSnapshot: { ...currentAttempt, questions },
      });
    },
  });
  const saveAnswerBatch = saveMutation.mutate;
  const submitMutation = useMutation({
    mutationFn: async (snapshot: AttemptQuestion[]) => {
      if (dirty) {
        await quizService.saveAnswers(
          attemptId,
          snapshot.map((question) => ({
            question_id: question.id,
            selected_option_id: question.selected_option_id,
            is_marked_for_review: question.is_marked_for_review,
          })),
        );
      }
      return quizService.submitAttempt(attemptId, submissionKey.current);
    },
    onSuccess: async (attempt) => {
      setDirty(false);
      queryClient.setQueryData(['quizzes', 'attempt', attemptId], attempt);
      await queryClient.invalidateQueries({ queryKey: ['quizzes', 'attempts'] });
    },
  });
  const attempt = attemptQuery.data;
  const isLive = attempt?.status === 'in_progress';

  useEffect(() => {
    if (!userId || attempt?.status !== 'in_progress' || !attempt.questions?.length) return;
    void offlineStore.getPendingAttempt(userId, attemptId).then((saved) => {
      if (saved && ['pending', 'syncing', 'failed'].includes(saved.state)) {
        setOfflinePending(true);
        submissionKey.current = saved.submissionKey;
      }
    });
  }, [attempt, attemptId, userId]);

  useEffect(() => {
    if (!userId || attempt?.status !== 'in_progress' || !questions.length || offlinePending) return;
    const timer = window.setTimeout(() => {
      void offlineStore.savePendingAttempt({
        key: `${userId}:${attemptId}`,
        userId,
        attemptId,
        answers: toPendingAttemptAnswers(questions),
        submissionKey: submissionKey.current,
        state: 'draft',
        updatedAt: new Date().toISOString(),
        attemptSnapshot: { ...attempt, questions },
      });
    }, 350);
    return () => {
      window.clearTimeout(timer);
    };
  }, [attempt, attemptId, offlinePending, questions, userId]);

  useDocumentTitle(attempt?.assessment.title ?? 'Assessment');

  useEffect(() => {
    if (attempt?.status !== 'in_progress' || initializedId.current === attempt.id) return;
    initializedId.current = attempt.id;
    setQuestions(attempt.questions ?? []);
    const nowServer = Date.parse(attempt.server_now);
    const expires = Date.parse(attempt.expires_at);
    setRemaining(Math.max(0, expires - nowServer));
  }, [attempt]);

  useEffect(() => {
    if (attempt?.status !== 'in_progress') return undefined;
    const serverOffset = Date.parse(attempt.server_now) - Date.now();
    const update = () => {
      setRemaining(Math.max(0, Date.parse(attempt.expires_at) - (Date.now() + serverOffset)));
    };
    update();
    const intervalId = window.setInterval(update, 1000);
    return () => {
      window.clearInterval(intervalId);
    };
  }, [attempt, isLive]);

  useEffect(() => {
    if (
      !isLive ||
      !dirty ||
      saveMutation.isPending ||
      saveMutation.isError ||
      questions.length === 0
    )
      return undefined;
    const snapshot = questions;
    const timeoutId = window.setTimeout(() => {
      saveAnswerBatch(snapshot);
    }, 650);
    return () => {
      window.clearTimeout(timeoutId);
    };
  }, [dirty, isLive, questions, saveAnswerBatch, saveMutation.isError, saveMutation.isPending]);

  const submit = useCallback(
    (confirmed: boolean) => {
      if (attempt?.status !== 'in_progress' || submitMutation.isPending || offlinePending) return;
      if (
        !confirmed &&
        !window.confirm('Submit this assessment now? Your answers can’t be changed afterward.')
      )
        return;
      if (!navigator.onLine && userId) {
        void offlineStore
          .savePendingAttempt({
            key: `${userId}:${attemptId}`,
            userId,
            attemptId,
            answers: toPendingAttemptAnswers(questions),
            submissionKey: submissionKey.current,
            state: 'pending',
            updatedAt: new Date().toISOString(),
            attemptSnapshot: { ...attempt, questions },
          })
          .then(() => {
            setDirty(false);
            setOfflinePending(true);
          });
        return;
      }
      submitMutation.mutate(questions);
    },
    [attempt, attemptId, offlinePending, questions, submitMutation, userId],
  );

  useEffect(() => {
    if (
      isLive &&
      !offlinePending &&
      questions.length > 0 &&
      remaining <= 0 &&
      !submittedAutomatically.current
    ) {
      submittedAutomatically.current = true;
      submit(true);
    }
  }, [isLive, offlinePending, questions.length, remaining, submit]);

  const currentQuestion = questions[selectedIndex];
  const answeredCount = questions.filter((question) => question.selected_option_id !== null).length;
  const progress = percentage(answeredCount, questions.length);
  const formatStatus = saveMutation.isPending
    ? 'Saving responses…'
    : saveMutation.isError
      ? 'Autosave failed'
      : dirty
        ? 'Changes not yet saved'
        : 'All responses saved';

  const updateQuestion = (
    questionId: string,
    change: (question: AttemptQuestion) => AttemptQuestion,
  ) => {
    setQuestions((current) =>
      current.map((question) => (question.id === questionId ? change(question) : question)),
    );
    setDirty(true);
  };

  if (attemptQuery.isPending) return <LoadingState label="Opening assessment..." />;
  if (attemptQuery.isError || !attempt) {
    return (
      <ErrorState
        title="Could not open this assessment"
        message="Your attempt may have expired or the link may be incorrect."
        onRetry={() => void attemptQuery.refetch()}
      />
    );
  }
  if (attempt.status !== 'in_progress') {
    return <SubmittedResult attempt={attempt} language={language} onLanguageChange={setLanguage} />;
  }
  if (offlinePending) {
    return (
      <section className="mx-auto max-w-2xl space-y-4 rounded-xl border border-amber-300 bg-amber-50 p-6">
        <h1 className="text-xl font-bold text-amber-950">Attempt pending synchronization</h1>
        <p className="text-sm leading-6 text-amber-900">
          Your answers are stored on this device and will be sent when connectivity returns. This
          attempt is not officially submitted or graded yet. Keep this account signed in on this
          device until the server confirms the submission.
        </p>
        <p className="text-xs text-amber-800">Assessment: {attempt.assessment.title}</p>
      </section>
    );
  }
  if (!currentQuestion) {
    return (
      <ErrorState
        title="No questions are available"
        message="This attempt has no question items. Return to your assessment list or contact support."
      />
    );
  }

  const timeCritical = remaining < 5 * 60 * 1000;
  const moveTo = (index: number) => {
    setSelectedIndex(Math.max(0, Math.min(index, questions.length - 1)));
  };
  const prompt = language === 'en' ? currentQuestion.prompt_en : currentQuestion.prompt_te;

  return (
    <div className="space-y-4 pb-20 lg:pb-0">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4">
        <div className="min-w-0">
          <Link
            to={paths.student.examinations}
            className="text-xs font-semibold text-violet-800 hover:underline"
          >
            Assessments
          </Link>
          <h1 className="mt-1 truncate text-xl font-semibold text-slate-950 sm:text-2xl">
            {attempt.assessment.title}
          </h1>
          <p className="mt-1 text-xs text-slate-600">
            Attempt {attempt.attempt_number} · {questions.length} questions · Server-timed
            assessment
          </p>
        </div>
        <div className="flex items-center gap-3">
          <div
            className={`hidden items-center gap-2 border px-3 py-2 font-mono text-lg font-bold tabular-nums lg:inline-flex ${timeCritical ? 'border-rose-300 bg-rose-50 text-rose-900' : 'border-slate-300 bg-white text-slate-900'}`}
            aria-live="polite"
            aria-label={`Time remaining ${formatRemainingTime(remaining)}`}
          >
            <Clock3 className="h-4 w-4" aria-hidden="true" />
            {formatRemainingTime(remaining)}
          </div>
          <button
            type="button"
            onClick={() => {
              setLanguage((current) => (current === 'en' ? 'te' : 'en'));
            }}
            className="inline-flex min-h-10 items-center gap-2 border border-slate-300 bg-white px-3 text-sm font-semibold text-slate-700 hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-violet-700"
            aria-label={`Switch language to ${language === 'en' ? 'Telugu' : 'English'}`}
          >
            <Languages className="h-4 w-4" aria-hidden="true" />
            {language === 'en' ? 'తెలుగు' : 'English'}
          </button>
        </div>
      </header>

      <div className="sticky top-14 z-10 -mx-4 flex items-center gap-3 border-y border-slate-200 bg-white/95 px-4 py-2 shadow-sm backdrop-blur lg:hidden">
        <span
          className={`shrink-0 font-mono text-sm font-bold tabular-nums ${timeCritical ? 'text-rose-800' : 'text-slate-900'}`}
          aria-label={`Time remaining ${formatRemainingTime(remaining)}`}
        >
          {formatRemainingTime(remaining)}
        </span>
        <div className="min-w-0 flex-1">
          <div className="mb-1 flex justify-between text-xs font-semibold text-slate-600">
            <span>
              {answeredCount} of {questions.length} answered
            </span>
            <span>{Math.round(progress)}%</span>
          </div>
          <div className="h-1.5 bg-slate-200">
            <div
              className="h-full bg-violet-700 transition-[width] motion-reduce:transition-none"
              style={{ width: `${String(progress)}%` }}
            />
          </div>
        </div>
        <button
          type="button"
          onClick={() => {
            setPaletteOpen((open) => !open);
          }}
          aria-expanded={paletteOpen}
          className="min-h-9 border border-slate-300 px-3 text-xs font-semibold text-slate-700"
        >
          {paletteOpen ? 'Hide map' : 'Question map'}
        </button>
      </div>

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_270px]">
        <main className="min-w-0 border border-slate-200 bg-white">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-3 sm:px-6">
            <div className="flex items-center gap-3">
              <span className="text-xs font-bold uppercase tracking-[0.12em] text-violet-800">
                Question {String(currentQuestion.position).padStart(2, '0')} / {questions.length}
              </span>
              <span className="border border-violet-200 bg-violet-50 px-2 py-1 text-[10px] font-bold uppercase tracking-wide text-violet-800">
                {getQuestionTypeLabel(currentQuestion.question_type)}
              </span>
              <span className="border border-slate-200 px-2 py-1 text-[10px] font-bold uppercase tracking-wide text-slate-500">
                {currentQuestion.difficulty}
              </span>
            </div>
            <p className="inline-flex items-center gap-1.5 text-xs text-slate-500" role="status">
              {saveMutation.isPending ? (
                <LoaderCircle className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : dirty ? (
                <AlertTriangle className="h-3.5 w-3.5 text-amber-700" aria-hidden="true" />
              ) : (
                <Check className="h-3.5 w-3.5 text-emerald-700" aria-hidden="true" />
              )}
              {formatStatus}
            </p>
          </div>
          <div className="px-4 py-6 sm:px-8 sm:py-9">
            <p className="mb-3 text-xs font-medium text-slate-500">
              {currentQuestion.topic?.subject_title ?? 'Assessment question'}
              {currentQuestion.topic?.title ? (
                <>
                  {' '}
                  <span aria-hidden="true">/</span> {currentQuestion.topic.title}
                </>
              ) : null}
            </p>
            <h2
              className="max-w-3xl whitespace-pre-wrap text-lg font-medium leading-8 text-slate-950 sm:text-xl sm:leading-9"
              lang={language}
            >
              {prompt}
            </h2>
            <fieldset className="mt-7 space-y-3">
              <legend className="sr-only">Choose the correct option</legend>
              {currentQuestion.options.map((option) => {
                const checked = currentQuestion.selected_option_id === option.option_id;
                return (
                  <label
                    key={option.option_id}
                    className={`flex cursor-pointer items-start gap-3 border p-3.5 transition-colors sm:p-4 ${checked ? 'border-violet-500 bg-violet-50 ring-1 ring-violet-500' : 'border-slate-200 bg-white hover:border-slate-400 hover:bg-slate-50'}`}
                  >
                    <input
                      type="radio"
                      name={`answer-${currentQuestion.id}`}
                      value={option.option_id}
                      checked={checked}
                      onChange={() => {
                        updateQuestion(currentQuestion.id, (question) => ({
                          ...question,
                          selected_option_id: option.option_id,
                        }));
                      }}
                      className="mt-1 h-4 w-4 accent-violet-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-700"
                    />
                    <span
                      className={`flex h-7 w-7 shrink-0 items-center justify-center border text-xs font-bold ${checked ? 'border-violet-800 bg-violet-800 text-white' : 'border-slate-300 text-slate-600'}`}
                    >
                      {option.option_id}
                    </span>
                    <span
                      className="pt-0.5 text-sm leading-6 text-slate-800 sm:text-base"
                      lang={language}
                    >
                      {language === 'en' ? option.text_en : option.text_te}
                    </span>
                  </label>
                );
              })}
            </fieldset>
            <div className="mt-7 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
              <button
                type="button"
                onClick={() => {
                  updateQuestion(currentQuestion.id, (question) => ({
                    ...question,
                    is_marked_for_review: !question.is_marked_for_review,
                  }));
                }}
                aria-pressed={currentQuestion.is_marked_for_review}
                className={`inline-flex min-h-10 items-center gap-2 border px-3 text-sm font-semibold transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-violet-700 ${currentQuestion.is_marked_for_review ? 'border-amber-300 bg-amber-50 text-amber-900' : 'border-slate-300 text-slate-700 hover:bg-slate-50'}`}
              >
                <Bookmark className="h-4 w-4" aria-hidden="true" />
                {currentQuestion.is_marked_for_review ? 'Marked for review' : 'Mark for review'}
              </button>
              {currentQuestion.selected_option_id && (
                <button
                  type="button"
                  onClick={() => {
                    updateQuestion(currentQuestion.id, (question) => ({
                      ...question,
                      selected_option_id: null,
                    }));
                  }}
                  className="inline-flex min-h-10 items-center gap-2 border border-slate-300 px-3 text-sm font-medium text-slate-600 hover:border-rose-300 hover:text-rose-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-violet-700"
                >
                  <X className="h-4 w-4" aria-hidden="true" />
                  Clear response
                </button>
              )}
              <span className="ml-auto hidden text-xs text-slate-500 sm:block">
                Four choices · choose one correct answer
              </span>
            </div>
          </div>
          <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-4 py-3 sm:px-6">
            <button
              type="button"
              disabled={selectedIndex === 0}
              onClick={() => {
                moveTo(selectedIndex - 1);
              }}
              className="inline-flex min-h-10 items-center gap-1 border border-slate-300 bg-white px-3 text-sm font-semibold text-slate-700 hover:bg-slate-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-violet-700 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
              Previous
            </button>
            <button
              type="button"
              disabled={selectedIndex === questions.length - 1}
              onClick={() => {
                moveTo(selectedIndex + 1);
              }}
              className="inline-flex min-h-10 items-center gap-1 bg-slate-900 px-4 text-sm font-semibold text-white hover:bg-slate-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-700 disabled:cursor-not-allowed disabled:bg-slate-300"
            >
              Next question
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </main>

        <aside
          className={`${paletteOpen ? 'block' : 'hidden'} border border-slate-200 bg-white lg:block`}
        >
          <div className="border-b border-slate-200 px-4 py-4">
            <h2 className="font-semibold text-slate-950">Question palette</h2>
            <p className="mt-1 text-xs text-slate-500">Jump to any question</p>
          </div>
          <div className="p-4">
            <div className="grid grid-cols-5 gap-2">
              {questions.map((question, index) => {
                const status = getQuestionStatus(question);
                const active = selectedIndex === index;
                const statusClass =
                  status === 'answered'
                    ? 'bg-emerald-700 text-white'
                    : status === 'review'
                      ? 'bg-amber-100 text-amber-950'
                      : status === 'answered-review'
                        ? 'bg-amber-700 text-white'
                        : 'border border-slate-300 bg-white text-slate-700';
                return (
                  <button
                    key={question.id}
                    type="button"
                    onClick={() => {
                      moveTo(index);
                      setPaletteOpen(false);
                    }}
                    aria-label={`Question ${String(index + 1)}, ${status.replace('-', ' and ')}`}
                    aria-current={active ? 'step' : undefined}
                    className={`relative flex aspect-square items-center justify-center text-sm font-bold tabular-nums transition hover:ring-2 hover:ring-violet-400 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-700 ${statusClass} ${active ? 'ring-2 ring-violet-900 ring-offset-2' : ''}`}
                  >
                    {index + 1}
                    {status.includes('review') && (
                      <Flag
                        className="absolute -right-1 -top-1 h-3 w-3 fill-amber-500 text-amber-800"
                        aria-hidden="true"
                      />
                    )}
                  </button>
                );
              })}
            </div>
            <ul className="mt-5 space-y-2 border-t border-slate-100 pt-4 text-xs text-slate-600">
              <li className="flex items-center gap-2">
                <Circle className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />
                Unanswered
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2
                  className="h-3.5 w-3.5 fill-emerald-700 text-emerald-700"
                  aria-hidden="true"
                />
                Answered
              </li>
              <li className="flex items-center gap-2">
                <Bookmark
                  className="h-3.5 w-3.5 fill-amber-300 text-amber-800"
                  aria-hidden="true"
                />
                Marked for review
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2
                  className="h-3.5 w-3.5 fill-amber-700 text-amber-700"
                  aria-hidden="true"
                />
                Answered + review
              </li>
            </ul>
            <div className="mt-5 border-t border-slate-100 pt-4">
              <p className="mb-2 text-xs font-semibold text-slate-700">
                {answeredCount} / {questions.length} answered
              </p>
              <div className="h-1.5 bg-slate-200">
                <div
                  className="h-full bg-emerald-700 transition-[width] motion-reduce:transition-none"
                  style={{ width: `${String(progress)}%` }}
                />
              </div>
            </div>
          </div>
        </aside>
      </div>

      <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-4">
        <span className="text-xs text-slate-500">
          Your saved answers are held by the assessment service until submission.
        </span>
        <button
          type="button"
          disabled={submitMutation.isPending}
          onClick={() => {
            submit(false);
          }}
          className="inline-flex min-h-11 items-center gap-2 bg-rose-800 px-5 text-sm font-semibold text-white hover:bg-rose-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rose-800 disabled:cursor-wait disabled:opacity-60"
        >
          {submitMutation.isPending ? (
            <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" />
          ) : (
            <Send className="h-4 w-4" aria-hidden="true" />
          )}
          {submitMutation.isPending ? 'Submitting…' : 'Submit assessment'}
        </button>
      </footer>
      {submitMutation.isError && (
        <p role="alert" className="border border-rose-200 bg-rose-50 p-3 text-sm text-rose-800">
          Submission could not be completed. Your responses remain available; please try again.
        </p>
      )}
      {saveMutation.isError && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900"
        >
          <p>Autosave failed. Your answers are still on this page and have not been cleared.</p>
          <button
            type="button"
            onClick={() => {
              saveMutation.reset();
              setDirty(true);
              saveAnswerBatch(questions);
            }}
            className="min-h-10 border border-amber-700 px-3 font-semibold text-amber-950 hover:bg-amber-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-amber-800"
          >
            Retry saving responses
          </button>
        </div>
      )}
    </div>
  );
}
