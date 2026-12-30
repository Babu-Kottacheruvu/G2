import { useMemo } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowUpRight, CheckCircle2, Clock3, FileText, Play, RotateCcw } from 'lucide-react';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { paths } from '@/routes/paths';
import { quizService } from '../api/quizService';
import { createRequestKey } from '../utils';
import type { Assessment, AttemptSummary } from '../types';

function kindLabel(kind: Assessment['kind']): string {
  return kind.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function StudentAssessmentsPage() {
  useDocumentTitle('Assessments');
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const assessmentsQuery = useQuery({
    queryKey: ['quizzes', 'assessments'],
    queryFn: quizService.listAssessments,
  });
  const attemptsQuery = useQuery({
    queryKey: ['quizzes', 'attempts'],
    queryFn: quizService.listAttempts,
  });
  const startMutation = useMutation({
    mutationFn: ({ assessmentId, key }: { assessmentId: string; key: string }) =>
      quizService.startAttempt(assessmentId, key),
    onSuccess: async (attempt) => {
      await queryClient.invalidateQueries({ queryKey: ['quizzes', 'attempts'] });
      navigate(`${paths.student.examinations}/${attempt.id}`);
    },
  });

  const attemptsByAssessment = useMemo(() => {
    const map = new Map<string, AttemptSummary[]>();
    for (const attempt of attemptsQuery.data?.attempts ?? []) {
      const key = attempt.assessment.assessment_id;
      map.set(key, [...(map.get(key) ?? []), attempt]);
    }
    return map;
  }, [attemptsQuery.data?.attempts]);

  if (assessmentsQuery.isPending || attemptsQuery.isPending) {
    return <LoadingState label="Loading your assessments..." />;
  }
  if (assessmentsQuery.isError || attemptsQuery.isError) {
    return (
      <ErrorState
        title="Assessments are unavailable"
        message="We couldn’t load your published assessments. Try again in a moment."
        onRetry={() => {
          void assessmentsQuery.refetch();
          void attemptsQuery.refetch();
        }}
      />
    );
  }

  const assessments = assessmentsQuery.data.assessments;
  const openCount = assessments.filter((assessment) =>
    (attemptsByAssessment.get(assessment.id) ?? []).some(
      (attempt) => attempt.status === 'in_progress',
    ),
  ).length;

  return (
    <div className="space-y-7">
      <header className="flex flex-col justify-between gap-5 border-b border-slate-200 pb-6 sm:flex-row sm:items-end">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.18em] text-violet-700">
            APPSC practice hall
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950 sm:text-4xl">
            Assessments
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">
            Build exam-day confidence with reviewed question sets. Your timer and eligibility are
            managed securely by the assessment service.
          </p>
        </div>
        <Link
          to={paths.student.analytics}
          className="inline-flex min-h-11 items-center justify-center gap-2 border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-800 transition hover:border-violet-400 hover:text-violet-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-700"
        >
          View performance <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
        </Link>
      </header>

      <section
        aria-label="Assessment overview"
        className="grid gap-px border border-slate-200 bg-slate-200 sm:grid-cols-3"
      >
        <div className="bg-white p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Available</p>
          <p className="mt-2 text-3xl font-semibold tabular-nums text-slate-950">
            {assessments.length}
          </p>
          <p className="mt-1 text-sm text-slate-600">published sets</p>
        </div>
        <div className="bg-white p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            In progress
          </p>
          <p className="mt-2 text-3xl font-semibold tabular-nums text-violet-800">{openCount}</p>
          <p className="mt-1 text-sm text-slate-600">ready to resume</p>
        </div>
        <div className="bg-white p-5">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Completed</p>
          <p className="mt-2 text-3xl font-semibold tabular-nums text-emerald-800">
            {
              (attemptsQuery.data.attempts ?? []).filter(
                (attempt) => attempt.status !== 'in_progress',
              ).length
            }
          </p>
          <p className="mt-1 text-sm text-slate-600">results in your history</p>
        </div>
      </section>

      {assessments.length === 0 ? (
        <EmptyState
          title="No assessments published yet"
          description="New practice sets appear here after the question bank has enough verified questions."
        />
      ) : (
        <section aria-labelledby="available-heading">
          <div className="mb-3 flex items-center justify-between">
            <h2 id="available-heading" className="text-lg font-semibold text-slate-900">
              Available practice
            </h2>
            <span className="text-xs text-slate-500">Sorted by latest update</span>
          </div>
          <div className="divide-y divide-slate-200 border-y border-slate-200 bg-white">
            {assessments.map((assessment) => {
              const attempts = attemptsByAssessment.get(assessment.id) ?? [];
              const activeAttempt = attempts.find((attempt) => attempt.status === 'in_progress');
              const latestResultAttempt = attempts.find(
                (attempt) => attempt.status !== 'in_progress',
              );
              const exhausted =
                assessment.max_attempts > 0 &&
                attempts.length >= assessment.max_attempts &&
                !activeAttempt;
              return (
                <article
                  key={assessment.id}
                  className="grid gap-4 px-4 py-5 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center sm:px-6"
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="border border-violet-200 bg-violet-50 px-2 py-1 text-[10px] font-bold uppercase tracking-[0.12em] text-violet-800">
                        {kindLabel(assessment.kind)}
                      </span>
                      {activeAttempt && (
                        <span className="inline-flex items-center gap-1 text-xs font-semibold text-amber-800">
                          <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" /> In progress
                        </span>
                      )}
                    </div>
                    <h3 className="mt-2 truncate text-lg font-semibold text-slate-950">
                      {assessment.title}
                    </h3>
                    <p className="mt-0.5 text-sm text-slate-600" lang="te">
                      {assessment.title_te}
                    </p>
                    <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-xs font-medium text-slate-600">
                      <span className="inline-flex items-center gap-1.5">
                        <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                        {assessment.question_count || 'Adaptive'} questions
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <Clock3 className="h-3.5 w-3.5" aria-hidden="true" />
                        {assessment.duration_minutes} min
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                        {attempts.length} {attempts.length === 1 ? 'attempt' : 'attempts'}
                      </span>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 sm:justify-end">
                    {latestResultAttempt && (
                      <Link
                        to={`${paths.student.examinations}/${latestResultAttempt.id}`}
                        className="inline-flex min-h-10 items-center justify-center border border-slate-300 px-3 text-sm font-semibold text-slate-700 hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-violet-700"
                      >
                        Latest result
                      </Link>
                    )}
                    {activeAttempt ? (
                      <button
                        type="button"
                        onClick={() => {
                          navigate(`${paths.student.examinations}/${activeAttempt.id}`);
                        }}
                        className="inline-flex min-h-10 items-center justify-center gap-2 bg-violet-800 px-4 text-sm font-semibold text-white transition hover:bg-violet-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-700"
                      >
                        <RotateCcw className="h-4 w-4" aria-hidden="true" /> Resume
                      </button>
                    ) : (
                      <button
                        type="button"
                        disabled={exhausted || startMutation.isPending}
                        onClick={() => {
                          startMutation.mutate({
                            assessmentId: assessment.id,
                            key: createRequestKey('start'),
                          });
                        }}
                        className="inline-flex min-h-10 items-center justify-center gap-2 bg-violet-800 px-4 text-sm font-semibold text-white transition hover:bg-violet-900 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-violet-700 disabled:cursor-not-allowed disabled:bg-slate-300"
                      >
                        <Play className="h-4 w-4" aria-hidden="true" />
                        {exhausted
                          ? 'Attempts used'
                          : startMutation.isPending
                            ? 'Starting…'
                            : 'Start assessment'}
                      </button>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
          {startMutation.isError && (
            <p role="alert" className="mt-3 text-sm text-red-700">
              Could not start this assessment. Check eligibility and try again.
            </p>
          )}
        </section>
      )}
    </div>
  );
}
