import { useQuery } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AlertCircle, BarChart3, Clock3, Target, TrendingUp } from 'lucide-react';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { studentLearningService } from '@/features/dashboard/api/studentLearningService';

function formatDate(value: string | null): string {
  if (!value) return '—';
  return new Intl.DateTimeFormat('en-IN', { month: 'short', day: 'numeric' }).format(
    new Date(value),
  );
}

function formatStudyTime(seconds: number): string {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return hours ? `${String(hours)}h ${String(minutes)}m` : `${String(minutes)}m`;
}

export function StudentAnalyticsPage() {
  useDocumentTitle('Learning analytics');
  const query = useQuery({
    queryKey: ['learning', 'analytics'],
    queryFn: studentLearningService.getAnalytics,
  });
  if (query.isPending) return <LoadingState label="Loading your learning analytics..." />;
  if (query.isError) {
    return (
      <ErrorState
        title="Learning analytics unavailable"
        message={query.error.message}
        onRetry={() => void query.refetch()}
      />
    );
  }

  const data = query.data;
  const metrics = data.metrics;
  const trend = data.improvement_over_time
    .slice()
    .reverse()
    .map((item) => ({
      ...item,
      date_label: formatDate(item.submitted_at?.slice(0, 10) ?? null),
    }));
  const hasAttemptHistory = metrics.assessment_count > 0;

  return (
    <div className="space-y-7">
      <header className="border-b border-slate-200 pb-5">
        <p className="text-xs font-bold uppercase tracking-[0.17em] text-violet-700">
          Evidence-based progress
        </p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">
          Learning analytics
        </h1>
        <p className="mt-2 max-w-3xl text-sm leading-6 text-slate-600">
          Metrics are calculated from your completed assessments, confirmed lesson completions, and
          saved revision reviews. In-progress assessments are not included.
        </p>
      </header>

      <section
        aria-label="Performance summary"
        className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5"
      >
        <Metric
          icon={<Target className="h-4 w-4" aria-hidden="true" />}
          label="Syllabus coverage"
          value={`${String(metrics.syllabus_coverage_percent)}%`}
          detail={`${String(metrics.completed_topics)} / ${String(metrics.syllabus_topic_count)} topics`}
        />
        <Metric
          icon={<TrendingUp className="h-4 w-4" aria-hidden="true" />}
          label="Average score"
          value={
            metrics.average_quiz_score_percent === null
              ? '—'
              : `${String(metrics.average_quiz_score_percent)}%`
          }
          detail={`${String(metrics.assessment_count)} completed assessments`}
        />
        <Metric
          icon={<BarChart3 className="h-4 w-4" aria-hidden="true" />}
          label="Answer accuracy"
          value={
            metrics.answered_questions
              ? `${String(Math.round((metrics.correct_answers * 100) / metrics.answered_questions))}%`
              : '—'
          }
          detail={`${String(metrics.correct_answers)} correct · ${String(metrics.incorrect_answers)} incorrect`}
        />
        <Metric
          icon={<Clock3 className="h-4 w-4" aria-hidden="true" />}
          label="Recorded study time"
          value={formatStudyTime(metrics.study_time_seconds)}
          detail="Assessment and revision time"
        />
        <Metric
          icon={<TrendingUp className="h-4 w-4" aria-hidden="true" />}
          label="Mock average"
          value={
            metrics.average_mock_score_percent === null
              ? '—'
              : `${String(metrics.average_mock_score_percent)}%`
          }
          detail="Published mock examination attempts"
        />
      </section>

      {!hasAttemptHistory && (
        <EmptyState
          title="No completed assessments yet"
          description="After your first submitted quiz or mock exam, score trends, answer accuracy, and evidence-based weak areas will be available."
        />
      )}

      <section className="grid gap-5 xl:grid-cols-2">
        <div className="border border-slate-200 bg-white">
          <div className="border-b border-slate-200 px-4 py-4 sm:px-5">
            <h2 className="font-semibold text-slate-950">Assessment performance over time</h2>
            <p className="mt-1 text-xs text-slate-500">
              Score and maximum marks from server-graded submissions
            </p>
          </div>
          {trend.length === 0 ? (
            <p className="p-5 text-sm text-slate-500">No completed assessment scores to chart.</p>
          ) : (
            <div className="h-72 px-2 py-4" role="img" aria-label="Assessment score trend">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trend} margin={{ top: 8, right: 12, left: -18 }}>
                  <CartesianGrid stroke="#e2e8f0" vertical={false} />
                  <XAxis
                    dataKey="date_label"
                    tickLine={false}
                    axisLine={false}
                    tick={{ fontSize: 11 }}
                  />
                  <YAxis allowDecimals={false} tickLine={false} axisLine={false} />
                  <Tooltip
                    labelFormatter={(value) => String(value)}
                    formatter={(value, name) => [value, String(name)]}
                  />
                  <Line
                    type="monotone"
                    dataKey="score"
                    name="Score"
                    stroke="#6d28d9"
                    strokeWidth={2.5}
                    dot={{ r: 3 }}
                    activeDot={{ r: 5 }}
                  />
                  <Line
                    type="monotone"
                    dataKey="maximum_score"
                    name="Maximum marks"
                    stroke="#94a3b8"
                    strokeDasharray="4 4"
                    dot={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>

        <div className="border border-slate-200 bg-white">
          <div className="border-b border-slate-200 px-4 py-4 sm:px-5">
            <h2 className="font-semibold text-slate-950">Weekly learning activity</h2>
            <p className="mt-1 text-xs text-slate-500">
              Activities and time recorded during the last seven days
            </p>
          </div>
          {data.weekly_activity.every(
            (day) =>
              day.lessons_completed === 0 &&
              day.assessments_completed === 0 &&
              day.revision_reviews === 0,
          ) ? (
            <p className="p-5 text-sm text-slate-500">No activity recorded this week.</p>
          ) : (
            <div className="h-72 px-2 py-4" role="img" aria-label="Weekly learning activity">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.weekly_activity} margin={{ top: 8, right: 12, left: -18 }}>
                  <CartesianGrid stroke="#e2e8f0" vertical={false} />
                  <XAxis
                    dataKey="date"
                    tickFormatter={(value: string) =>
                      new Intl.DateTimeFormat('en-IN', { weekday: 'short' }).format(
                        new Date(`${value}T00:00:00`),
                      )
                    }
                    tickLine={false}
                    axisLine={false}
                    tick={{ fontSize: 11 }}
                  />
                  <YAxis allowDecimals={false} tickLine={false} axisLine={false} />
                  <Tooltip labelFormatter={(value) => formatDate(String(value))} />
                  <Bar dataKey="lessons_completed" name="Classes" fill="#6d28d9" />
                  <Bar dataKey="assessments_completed" name="Assessments" fill="#059669" />
                  <Bar dataKey="revision_reviews" name="Revision" fill="#d97706" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      </section>

      <section className="grid gap-5 lg:grid-cols-2">
        <PerformanceList
          title="Subject performance"
          rows={data.subject_performance.map((row) => ({
            id: row.subject_id ?? '',
            title: row.subject_title ?? 'Subject',
            accuracy: row.accuracy,
            answered: row.total,
            assessments: row.assessment_count,
            status: row.weak_status,
          }))}
        />
        <PerformanceList
          title="Topic performance"
          rows={data.topic_performance.map((row) => ({
            id: row.topic_id ?? '',
            title: row.topic_title ?? 'Topic',
            accuracy: row.accuracy,
            answered: row.total,
            assessments: row.assessment_count,
            status: row.weak_status,
          }))}
        />
      </section>

      <section className="grid gap-5 xl:grid-cols-[minmax(0,1.1fr)_minmax(300px,0.9fr)]">
        <div className="border border-slate-200 bg-white">
          <div className="border-b border-slate-200 px-4 py-4 sm:px-5">
            <h2 className="font-semibold text-slate-950">Mock examination history</h2>
          </div>
          {data.mock_performance.length === 0 ? (
            <p className="p-5 text-sm text-slate-500">
              No submitted mock examinations are recorded.
            </p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {data.mock_performance
                .slice()
                .reverse()
                .map((attempt) => (
                  <li
                    key={attempt.attempt_id}
                    className="grid gap-1 px-4 py-3 sm:grid-cols-[minmax(0,1fr)_auto_auto] sm:items-center sm:px-5"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-slate-800">
                        {attempt.assessment_title}
                      </p>
                      <p className="text-xs capitalize text-slate-500">
                        {attempt.kind?.replaceAll('_', ' ')} · {formatDate(attempt.submitted_at)}
                      </p>
                    </div>
                    <span className="text-sm tabular-nums text-slate-700">
                      {attempt.score} / {attempt.maximum_score}
                    </span>
                    <span className="text-sm font-bold tabular-nums text-violet-800">
                      {attempt.score_percent}%
                    </span>
                  </li>
                ))}
            </ul>
          )}
        </div>
        <div className="border border-slate-200 bg-white">
          <div className="flex items-center gap-2 border-b border-slate-200 px-4 py-4">
            <AlertCircle className="h-4 w-4 text-amber-700" aria-hidden="true" />
            <div>
              <h2 className="font-semibold text-slate-950">Weak-area evidence</h2>
              <p className="mt-1 text-xs text-slate-500">
                Weak requires accuracy under {data.weak_area_thresholds.weak_accuracy_threshold}%,
                at least {data.weak_area_thresholds.minimum_answered_questions} answered questions
                over {data.weak_area_thresholds.minimum_assessments} assessments.
              </p>
            </div>
          </div>
          {data.weak_areas.length === 0 ? (
            <p className="p-4 text-sm text-slate-600">
              No area currently meets all evidence thresholds. Items with too little evidence remain
              unclassified rather than being marked weak.
            </p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {data.weak_areas.map((area) => (
                <li
                  key={area.topic_id ?? area.subject_id}
                  className="flex items-center justify-between gap-3 px-4 py-3"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-slate-800">
                      {area.topic_title ?? area.subject_title}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      {area.total} answers · evidence confidence{' '}
                      {Math.round(area.evidence_confidence * 100)}%
                    </p>
                  </div>
                  <span className="text-sm font-bold text-rose-800">{area.accuracy}%</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      <p className="text-xs leading-5 text-slate-500">
        Study time sums server-recorded assessment duration and revision-review duration saved with
        each completed review. Lesson completion counts require the classroom’s explicit completion
        confirmation.
      </p>
    </div>
  );
}

function Metric({
  icon,
  label,
  value,
  detail,
}: {
  icon: ReactNode;
  label: string;
  value: string;
  detail: string;
}) {
  return (
    <div className="border border-slate-200 bg-white p-4">
      <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-slate-500">
        <span className="text-violet-700">{icon}</span>
        {label}
      </div>
      <p className="mt-3 text-2xl font-bold tabular-nums text-slate-950">{value}</p>
      <p className="mt-1 text-xs text-slate-500">{detail}</p>
    </div>
  );
}

function PerformanceList({
  title,
  rows,
}: {
  title: string;
  rows: {
    id: string;
    title: string;
    accuracy: number;
    answered: number;
    assessments: number;
    status: 'weak' | 'steady' | 'insufficient_data';
  }[];
}) {
  return (
    <section className="border border-slate-200 bg-white">
      <div className="border-b border-slate-200 px-4 py-4 sm:px-5">
        <h2 className="font-semibold text-slate-950">{title}</h2>
      </div>
      {rows.length === 0 ? (
        <p className="p-5 text-sm text-slate-500">No completed assessment answers recorded yet.</p>
      ) : (
        <ul className="divide-y divide-slate-100">
          {rows.map((row) => (
            <li key={row.id} className="px-4 py-3.5 sm:px-5">
              <div className="flex items-center justify-between gap-3">
                <p className="truncate text-sm font-medium text-slate-800">{row.title}</p>
                <span className="shrink-0 text-sm font-bold tabular-nums text-slate-900">
                  {row.accuracy}%
                </span>
              </div>
              <div className="mt-2 h-1.5 bg-slate-100">
                <div
                  className={`h-full ${
                    row.status === 'weak'
                      ? 'bg-rose-600'
                      : row.status === 'steady'
                        ? 'bg-emerald-600'
                        : 'bg-slate-400'
                  }`}
                  style={{ width: `${String(Math.max(0, Math.min(100, row.accuracy)))}%` }}
                />
              </div>
              <p className="mt-1.5 text-xs text-slate-500">
                {row.answered} answers · {row.assessments} assessments ·{' '}
                {row.status === 'insufficient_data' ? 'insufficient evidence' : row.status}
              </p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
