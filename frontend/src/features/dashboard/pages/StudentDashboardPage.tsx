import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import type { ReactNode } from 'react';
import {
  ArrowRight,
  Award,
  BookOpen,
  CalendarDays,
  Clock3,
  Flame,
  Target,
  TrendingUp,
} from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { ErrorState, LoadingState } from '@/components/ui';
import { LearningConstellation } from '@/components/brand/LearningConstellation';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { paths } from '@/routes/paths';
import { studentLearningService } from '../api/studentLearningService';
import type { DashboardClass } from '../types';

function formatTime(seconds: number): string {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return hours ? `${String(hours)}h ${String(minutes)}m` : `${String(minutes)}m`;
}

function formatDate(value: string | null): string {
  if (!value) return 'Exam date not configured';
  return new Intl.DateTimeFormat('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  }).format(new Date(`${value}T00:00:00`));
}

function localDateKey(value: Date): string {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, '0');
  const day = String(value.getDate()).padStart(2, '0');
  return `${String(year)}-${month}-${day}`;
}

export function StudentDashboardPage() {
  useDocumentTitle('Student dashboard');
  const query = useQuery({
    queryKey: ['learning', 'dashboard'],
    queryFn: studentLearningService.getDashboard,
  });

  if (query.isPending) return <LoadingState label="Loading your learning dashboard..." />;
  if (query.isError) {
    return (
      <ErrorState
        title="Dashboard data unavailable"
        message={query.error.message}
        onRetry={() => void query.refetch()}
      />
    );
  }
  const data = query.data;
  const hasLearningHistory = data.metrics.assessment_count > 0 || data.metrics.completed_topics > 0;

  return (
    <div className="space-y-7">
      <header className="flex flex-wrap items-end justify-between gap-5">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.17em] text-violet-700">
            Your preparation, in focus
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">
            Welcome{data.student_name ? `, ${data.student_name}` : ' back'}
          </h1>
          <p className="mt-2 text-sm leading-6 text-slate-600">
            Your progress is updated from completed classes, revision reviews, and server-graded
            assessments.
          </p>
        </div>
        <div className="flex items-center gap-3 border border-amber-200 bg-amber-50 px-4 py-3">
          <CalendarDays className="h-5 w-5 text-amber-800" aria-hidden="true" />
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-amber-900">
              {data.exam.days_remaining === null
                ? 'Examination'
                : `${String(data.exam.days_remaining)} days to exam`}
            </p>
            <p className="mt-0.5 text-sm font-medium text-slate-800">
              {formatDate(data.exam.date)}
            </p>
          </div>
        </div>
      </header>

      <section aria-label="Learning summary" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          icon={<Target className="h-4 w-4" aria-hidden="true" />}
          label="Syllabus coverage"
          value={`${String(data.metrics.syllabus_coverage_percent)}%`}
          detail={`${String(data.metrics.completed_topics)} of ${String(data.metrics.syllabus_topic_count)} topics`}
          color="violet"
        />
        <MetricCard
          icon={<TrendingUp className="h-4 w-4" aria-hidden="true" />}
          label="Average assessment score"
          value={
            data.metrics.average_quiz_score_percent === null
              ? '—'
              : `${String(data.metrics.average_quiz_score_percent)}%`
          }
          detail={`${String(data.metrics.assessment_count)} completed assessments`}
          color="emerald"
        />
        <MetricCard
          icon={<Clock3 className="h-4 w-4" aria-hidden="true" />}
          label="Recorded study time"
          value={formatTime(data.metrics.study_time_seconds)}
          detail="Timed assessments and revision reviews"
          color="blue"
        />
        <MetricCard
          icon={<Flame className="h-4 w-4" aria-hidden="true" />}
          label="Learning streak"
          value={`${String(data.metrics.learning_streak_days)} days`}
          detail={`${String(data.metrics.correct_answers)} correct · ${String(data.metrics.incorrect_answers)} incorrect`}
          color="amber"
        />
      </section>

      {!hasLearningHistory && (
        <section className="grid overflow-hidden border border-violet-200/80 bg-[linear-gradient(112deg,#fff_10%,#f4f1ff_100%)] sm:grid-cols-[minmax(0,1fr)_13rem]">
          <div className="flex flex-col justify-center p-5 sm:p-7">
            <p className="text-[10px] font-bold uppercase tracking-[0.16em] text-violet-800">
              Your next chapter
            </p>
            <h2 className="mt-2 text-lg font-semibold tracking-tight text-slate-950">
              Your learning record starts with your first class
            </h2>
            <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">
              Open today’s class or your next scheduled topic. Completed classes and graded
              assessments will appear here automatically.
            </p>
          </div>
          <div className="hidden items-center justify-center border-l border-violet-100 bg-white/40 sm:flex">
            <div className="scale-[0.78]">
              <LearningConstellation />
            </div>
          </div>
        </section>
      )}

      <section className="grid gap-5 xl:grid-cols-[minmax(0,1.35fr)_minmax(300px,0.65fr)]">
        <div className="border border-slate-200 bg-white">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-4 sm:px-5">
            <div>
              <h2 className="font-semibold text-slate-950">Learning activity</h2>
              <p className="mt-1 text-xs text-slate-500">
                Completed classes, assessments, and revision from your records
              </p>
            </div>
            <Link
              to={paths.student.analytics}
              className="inline-flex items-center gap-1 text-xs font-semibold text-violet-800 hover:text-violet-950"
            >
              Full analytics <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
          {data.weekly_activity.every(
            (day) =>
              day.lessons_completed === 0 &&
              day.assessments_completed === 0 &&
              day.revision_reviews === 0,
          ) ? (
            <p className="px-5 py-12 text-center text-sm text-slate-500">
              No learning activity recorded this week yet.
            </p>
          ) : (
            <div className="h-64 px-2 py-4" role="img" aria-label="Weekly learning activity chart">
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
                    tick={{ fill: '#64748b', fontSize: 11 }}
                  />
                  <YAxis allowDecimals={false} tickLine={false} axisLine={false} />
                  <Tooltip
                    labelFormatter={(value) => formatDate(String(value))}
                    contentStyle={{ borderColor: '#cbd5e1', borderRadius: 4, fontSize: 12 }}
                  />
                  <Bar
                    dataKey="lessons_completed"
                    name="Classes"
                    fill="#6d28d9"
                    radius={[3, 3, 0, 0]}
                  />
                  <Bar
                    dataKey="assessments_completed"
                    name="Assessments"
                    fill="#059669"
                    radius={[3, 3, 0, 0]}
                  />
                  <Bar
                    dataKey="revision_reviews"
                    name="Revision"
                    fill="#d97706"
                    radius={[3, 3, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
        <div className="border border-slate-200 bg-white">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-4 sm:px-5">
            <div>
              <h2 className="font-semibold text-slate-950">Continue learning</h2>
              <p className="mt-1 text-xs text-slate-500">Your next topic in the published plan</p>
            </div>
            <BookOpen className="h-4 w-4 text-violet-700" aria-hidden="true" />
          </div>
          {data.continue_learning ? (
            <ClassLink entry={data.continue_learning} />
          ) : (
            <p className="px-5 py-8 text-sm text-slate-600">
              No pending topic is available in your current published schedule.
            </p>
          )}
          <div className="border-t border-slate-200 px-4 py-4 sm:px-5">
            <h3 className="text-sm font-semibold text-slate-900">Today’s classes</h3>
            {data.today_classes.length ? (
              <ul className="mt-2 divide-y divide-slate-100">
                {data.today_classes.map((entry) => (
                  <li key={entry.id}>
                    <ClassLink entry={entry} compact />
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-2 text-sm text-slate-500">Nothing scheduled today.</p>
            )}
          </div>
        </div>
      </section>

      <section className="grid gap-5 lg:grid-cols-2">
        <div className="border border-slate-200 bg-white">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-4 sm:px-5">
            <div>
              <h2 className="font-semibold text-slate-950">Subject progress</h2>
              <p className="mt-1 text-xs text-slate-500">
                Completed topics against the active syllabus
              </p>
            </div>
            <Link to={paths.student.syllabus} className="text-xs font-semibold text-violet-800">
              View syllabus
            </Link>
          </div>
          {data.subjects.length === 0 ? (
            <p className="p-5 text-sm text-slate-500">An approved syllabus is not available yet.</p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {data.subjects.map((subject) => (
                <li key={subject.subject_id} className="px-4 py-3.5 sm:px-5">
                  <div className="flex items-center justify-between gap-3">
                    <span className="truncate text-sm font-medium text-slate-800">
                      {subject.subject_title}
                    </span>
                    <span className="shrink-0 text-xs tabular-nums text-slate-600">
                      {subject.completed_topics}/{subject.topic_count} · {subject.coverage_percent}%
                    </span>
                  </div>
                  <div
                    className="mt-2 h-1.5 bg-slate-100"
                    role="progressbar"
                    aria-label={`${subject.subject_title} syllabus progress`}
                    aria-valuenow={subject.coverage_percent}
                    aria-valuemin={0}
                    aria-valuemax={100}
                  >
                    <div
                      className="h-full bg-violet-700"
                      style={{ width: `${String(subject.coverage_percent)}%` }}
                    />
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="border border-slate-200 bg-white">
          <div className="flex items-center justify-between border-b border-slate-200 px-4 py-4 sm:px-5">
            <div>
              <h2 className="font-semibold text-slate-950">Priority revision</h2>
              <p className="mt-1 text-xs text-slate-500">
                Spaced reviews, prioritized using performance
              </p>
            </div>
            <Link to={paths.student.revision} className="text-xs font-semibold text-violet-800">
              Revision calendar
            </Link>
          </div>
          {data.revision_tasks.length === 0 ? (
            <p className="p-5 text-sm text-slate-500">
              Revision tasks appear after you complete a scheduled lesson.
            </p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {data.revision_tasks.map((task) => (
                <li
                  key={task.id}
                  className="flex items-center justify-between gap-3 px-4 py-3.5 sm:px-5"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-slate-900">
                      {task.topic_title}
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      Review {task.review_number} · Due {formatDate(task.due_at.slice(0, 10))}
                    </p>
                  </div>
                  <span
                    className={`shrink-0 px-2 py-1 text-[11px] font-bold uppercase ${
                      task.priority === 'high'
                        ? 'bg-rose-50 text-rose-800'
                        : task.priority === 'medium'
                          ? 'bg-amber-50 text-amber-800'
                          : 'bg-slate-100 text-slate-600'
                    }`}
                  >
                    {task.priority}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      <section className="grid gap-5 lg:grid-cols-3">
        <div className="border border-slate-200 bg-white lg:col-span-2">
          <div className="border-b border-slate-200 px-4 py-4 sm:px-5">
            <h2 className="font-semibold text-slate-950">Recent assessment results</h2>
          </div>
          {data.recent_quiz_results.length === 0 ? (
            <p className="p-5 text-sm text-slate-500">No completed assessment results yet.</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {data.recent_quiz_results.map((result) => (
                <div
                  key={result.attempt_id}
                  className="grid gap-2 px-4 py-3.5 sm:grid-cols-[minmax(0,1fr)_auto_auto] sm:items-center sm:px-5"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-slate-900">
                      {result.assessment_title}
                    </p>
                    <p className="mt-0.5 text-xs capitalize text-slate-500">
                      {result.kind?.replaceAll('_', ' ') ?? 'Assessment'} ·{' '}
                      {formatDate(result.submitted_at?.slice(0, 10) ?? null)}
                    </p>
                  </div>
                  <span className="text-sm font-semibold tabular-nums text-slate-800">
                    {result.score} / {result.maximum_score}
                  </span>
                  <span className="text-sm font-bold tabular-nums text-violet-800">
                    {result.accuracy}% accuracy
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
        <div className="border border-slate-200 bg-white">
          <div className="border-b border-slate-200 px-4 py-4">
            <h2 className="font-semibold text-slate-950">Weak areas</h2>
            <p className="mt-1 text-xs text-slate-500">
              Repeated evidence only; not inferred from one question
            </p>
          </div>
          {data.weak_areas.length === 0 ? (
            <p className="p-4 text-sm text-slate-500">
              {data.metrics.assessment_count
                ? 'No topics meet the configured weak-area evidence threshold.'
                : 'Complete assessments to build topic performance evidence.'}
            </p>
          ) : (
            <ul className="divide-y divide-slate-100">
              {data.weak_areas.map((area) => (
                <li key={area.topic_id ?? area.subject_id} className="px-4 py-3">
                  <div className="flex items-center justify-between gap-3">
                    <span className="truncate text-sm font-medium text-slate-800">
                      {area.topic_title ?? area.subject_title}
                    </span>
                    <span className="text-sm font-bold text-rose-800">{area.accuracy}%</span>
                  </div>
                  <p className="mt-1 text-xs text-slate-500">
                    {area.total} answered · {area.assessment_count} assessments
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      {data.achievements.length > 0 && (
        <section className="border border-slate-200 bg-white p-4 sm:p-5">
          <div className="flex items-center gap-2">
            <Award className="h-4 w-4 text-amber-700" aria-hidden="true" />
            <h2 className="font-semibold text-slate-950">Achievements</h2>
          </div>
          <ul className="mt-3 flex flex-wrap gap-2">
            {data.achievements.map((achievement) => (
              <li
                key={achievement.id}
                className="border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-950"
              >
                {achievement.title}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function MetricCard({
  icon,
  label,
  value,
  detail,
  color,
}: {
  icon: ReactNode;
  label: string;
  value: string;
  detail: string;
  color: 'violet' | 'emerald' | 'blue' | 'amber';
}) {
  const palette = {
    violet: 'bg-violet-50 text-violet-800',
    emerald: 'bg-emerald-50 text-emerald-800',
    blue: 'bg-blue-50 text-blue-800',
    amber: 'bg-amber-50 text-amber-800',
  }[color];
  return (
    <div className="border border-slate-200 bg-white p-4 sm:p-5">
      <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wide text-slate-500">
        <span className={`grid h-7 w-7 place-items-center ${palette}`}>{icon}</span>
        {label}
      </div>
      <p className="mt-3 text-2xl font-bold tabular-nums tracking-tight text-slate-950">{value}</p>
      <p className="mt-1 text-xs text-slate-500">{detail}</p>
    </div>
  );
}

function ClassLink({
  entry,
  label,
  compact = false,
}: {
  entry: DashboardClass;
  label?: string;
  compact?: boolean;
}) {
  const future = entry.scheduled_date > localDateKey(new Date());
  return (
    <Link
      to={
        future
          ? paths.student.calendar
          : `${paths.student.classroom}?entryId=${encodeURIComponent(entry.id)}`
      }
      className={`flex items-center justify-between gap-3 hover:bg-violet-50 ${
        compact ? 'px-0 py-3' : 'px-4 py-5 sm:px-5'
      }`}
    >
      <div className="min-w-0">
        <p className="truncate text-sm font-semibold text-slate-900">{entry.title}</p>
        <p className="mt-1 text-xs text-slate-500">
          {entry.activity_type.replaceAll('_', ' ')} · {entry.duration_minutes ?? '—'} min
          {entry.scheduled_date ? ` · ${formatDate(entry.scheduled_date)}` : ''}
        </p>
      </div>
      <span className="inline-flex shrink-0 items-center gap-1 text-xs font-semibold text-violet-800">
        {label ?? (future ? 'View schedule' : entry.status === 'completed' ? 'Review' : 'Open')}
        <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
      </span>
    </Link>
  );
}
