import { Link } from 'react-router-dom';
import type { ReactNode } from 'react';
import { ArrowUpRight, BarChart3, BookOpenCheck, CircleHelp, TrendingUp } from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { paths } from '@/routes/paths';
import { quizService } from '../api/quizService';

function formatDate(value: string | null): string {
  if (!value) return '—';
  return new Intl.DateTimeFormat('en-IN', { month: 'short', day: 'numeric' }).format(
    new Date(value),
  );
}

export function StudentAnalyticsPage() {
  useDocumentTitle('Assessment analytics');
  const analyticsQuery = useQuery({
    queryKey: ['quizzes', 'analytics'],
    queryFn: quizService.getAnalytics,
  });
  if (analyticsQuery.isPending)
    return <LoadingState label="Loading your assessment analytics..." />;
  if (analyticsQuery.isError)
    return (
      <ErrorState
        title="Performance data unavailable"
        message="Your assessment history could not be loaded. Please try again."
        onRetry={() => void analyticsQuery.refetch()}
      />
    );

  const analytics = analyticsQuery.data;
  const timeline = analytics.improvement_over_time;
  const averageAccuracy = timeline.length
    ? Math.round(timeline.reduce((sum, item) => sum + item.accuracy, 0) / timeline.length)
    : 0;
  const highestScore = timeline.reduce((highest, item) => Math.max(highest, item.score), 0);
  const maxScore = timeline.reduce((highest, item) => Math.max(highest, item.maximum_score), 0);
  const hasData = analytics.attempt_count > 0;

  return (
    <div className="space-y-7">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.17em] text-violet-700">
            Your preparation dashboard
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">
            Assessment analytics
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">
            Turn each completed mock into a clear next step. This view uses submitted, server-graded
            attempts only.
          </p>
        </div>
        <Link
          to={paths.student.examinations}
          className="inline-flex min-h-11 items-center gap-2 border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-800 hover:border-violet-400 focus-visible:outline focus-visible:outline-2 focus-visible:outline-violet-700"
        >
          Explore assessments <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
        </Link>
      </header>

      {!hasData ? (
        <EmptyState
          title="Your first result will start the trend"
          description="Complete a published assessment to see accuracy by subject, topic-level strengths, and your score history."
        />
      ) : (
        <>
          <section
            aria-label="Performance summary"
            className="grid gap-px border border-slate-200 bg-slate-200 sm:grid-cols-2 lg:grid-cols-4"
          >
            <div className="bg-white p-5">
              <p className="text-xs font-bold uppercase tracking-wide text-slate-500">
                Completed attempts
              </p>
              <p className="mt-2 text-3xl font-bold tabular-nums text-slate-950">
                {analytics.attempt_count}
              </p>
              <p className="mt-1 text-sm text-slate-600">submitted or timed out</p>
            </div>
            <div className="bg-white p-5">
              <p className="text-xs font-bold uppercase tracking-wide text-slate-500">
                Average accuracy
              </p>
              <p className="mt-2 text-3xl font-bold tabular-nums text-violet-800">
                {averageAccuracy}%
              </p>
              <p className="mt-1 text-sm text-slate-600">across completed mocks</p>
            </div>
            <div className="bg-white p-5">
              <p className="text-xs font-bold uppercase tracking-wide text-slate-500">
                Topics tracked
              </p>
              <p className="mt-2 text-3xl font-bold tabular-nums text-slate-950">
                {analytics.topic_performance.length}
              </p>
              <p className="mt-1 text-sm text-slate-600">with graded responses</p>
            </div>
            <div className="bg-white p-5">
              <p className="text-xs font-bold uppercase tracking-wide text-slate-500">
                Highest score
              </p>
              <p className="mt-2 text-3xl font-bold tabular-nums text-emerald-800">
                {highestScore}
                <span className="ml-1 text-base font-semibold text-slate-500">/ {maxScore}</span>
              </p>
              <p className="mt-1 text-sm text-slate-600">best attempt to date</p>
            </div>
          </section>

          <section className="grid gap-5 lg:grid-cols-[minmax(0,1.35fr)_minmax(280px,0.65fr)]">
            <div className="border border-slate-200 bg-white">
              <div className="border-b border-slate-200 px-4 py-4 sm:px-6">
                <div className="flex items-center gap-2">
                  <TrendingUp className="h-4 w-4 text-violet-700" aria-hidden="true" />
                  <h2 className="font-semibold text-slate-950">Improvement over time</h2>
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  Score and accuracy from each submitted assessment
                </p>
              </div>
              {timeline.length === 0 ? (
                <p className="p-5 text-sm text-slate-600">No completed attempt scores yet.</p>
              ) : (
                <ol className="divide-y divide-slate-100">
                  {timeline
                    .slice()
                    .reverse()
                    .map((entry) => {
                      const accuracy = Math.max(0, Math.min(100, entry.accuracy));
                      return (
                        <li
                          key={entry.attempt_id}
                          className="grid gap-2 px-4 py-4 sm:grid-cols-[90px_minmax(0,1fr)_105px] sm:items-center sm:px-6"
                        >
                          <time className="text-xs font-semibold text-slate-500">
                            {formatDate(entry.submitted_at)}
                          </time>
                          <div className="min-w-0">
                            <div className="flex items-center justify-between gap-3">
                              <p className="truncate text-sm font-semibold text-slate-900">
                                {entry.assessment_title}
                              </p>
                              <span className="shrink-0 text-xs tabular-nums text-slate-600">
                                {entry.score} / {entry.maximum_score}
                              </span>
                            </div>
                            <div className="mt-2 h-2 bg-slate-100">
                              <div
                                className="h-full bg-violet-700 transition-[width] motion-reduce:transition-none"
                                style={{ width: `${String(accuracy)}%` }}
                              />
                            </div>
                          </div>
                          <span className="text-sm font-bold tabular-nums text-violet-800 sm:text-right">
                            {accuracy}% accuracy
                          </span>
                        </li>
                      );
                    })}
                </ol>
              )}
            </div>
            <div className="border border-slate-200 bg-white">
              <div className="border-b border-slate-200 px-4 py-4 sm:px-5">
                <div className="flex items-center gap-2">
                  <CircleHelp className="h-4 w-4 text-amber-700" aria-hidden="true" />
                  <h2 className="font-semibold text-slate-950">Frequent mistakes</h2>
                </div>
                <p className="mt-1 text-xs text-slate-500">Questions missed more than once</p>
              </div>
              {analytics.frequent_mistakes.length === 0 ? (
                <p className="p-5 text-sm text-slate-600">
                  No repeated mistakes recorded. Keep the consistency going.
                </p>
              ) : (
                <ol className="divide-y divide-slate-100">
                  {analytics.frequent_mistakes.map((mistake) => (
                    <li
                      key={mistake.question_id}
                      className="flex items-center justify-between gap-3 px-4 py-3.5 sm:px-5"
                    >
                      <span
                        className="min-w-0 truncate font-mono text-xs text-slate-600"
                        title={mistake.question_id}
                      >
                        {mistake.question_id}
                      </span>
                      <span className="shrink-0 border border-amber-200 bg-amber-50 px-2 py-1 text-xs font-semibold text-amber-900">
                        {mistake.incorrect_attempts} misses
                      </span>
                    </li>
                  ))}
                </ol>
              )}
            </div>
          </section>

          <section className="grid gap-5 lg:grid-cols-2">
            <PerformanceTable
              title="Subject accuracy"
              icon={<BookOpenCheck className="h-4 w-4 text-emerald-700" aria-hidden="true" />}
              rows={analytics.subject_performance.map((row) => ({
                id: row.subject_id,
                title: row.subject_title,
                total: row.total,
                accuracy: row.accuracy,
              }))}
            />
            <PerformanceTable
              title="Topic accuracy"
              icon={<BarChart3 className="h-4 w-4 text-violet-700" aria-hidden="true" />}
              rows={analytics.topic_performance.map((row) => ({
                id: row.topic_id,
                title: row.topic_title,
                total: row.total,
                accuracy: row.accuracy,
              }))}
            />
          </section>
          <p className="text-xs leading-5 text-slate-500">
            Analytics are based on graded attempts. Use each question review’s explanations to
            revise missed concepts; repeated questions are identified by stable question ID.
          </p>
        </>
      )}
    </div>
  );
}

function PerformanceTable({
  title,
  icon,
  rows,
}: {
  title: string;
  icon: ReactNode;
  rows: { id: string; title: string; total: number; accuracy: number }[];
}) {
  return (
    <section className="border border-slate-200 bg-white">
      <div className="flex items-center gap-2 border-b border-slate-200 px-4 py-4 sm:px-5">
        {icon}
        <h2 className="font-semibold text-slate-950">{title}</h2>
      </div>
      {rows.length === 0 ? (
        <p className="p-5 text-sm text-slate-600">No data to compare yet.</p>
      ) : (
        <ol className="divide-y divide-slate-100">
          {rows.map((row) => (
            <li
              key={row.id}
              className="grid grid-cols-[minmax(0,1fr)_70px] gap-3 px-4 py-3.5 sm:px-5"
            >
              <div className="min-w-0">
                <div className="flex items-center justify-between gap-3">
                  <p className="truncate text-sm font-medium text-slate-800">{row.title}</p>
                  <span className="shrink-0 text-xs text-slate-500">{row.total} Q</span>
                </div>
                <div className="mt-2 h-1.5 bg-slate-100">
                  <div
                    className={`h-full ${row.accuracy >= 70 ? 'bg-emerald-700' : row.accuracy >= 45 ? 'bg-amber-500' : 'bg-rose-600'} motion-reduce:transition-none`}
                    style={{ width: `${String(Math.min(100, Math.max(0, row.accuracy)))}%` }}
                  />
                </div>
              </div>
              <span className="self-center text-right text-sm font-bold tabular-nums text-slate-900">
                {row.accuracy}%
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
