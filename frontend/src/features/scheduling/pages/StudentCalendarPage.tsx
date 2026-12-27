import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  CalendarDays,
  Check,
  ChevronLeft,
  ChevronRight,
  Circle,
  Clock3,
  GraduationCap,
} from 'lucide-react';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { notificationService } from '@/services';
import { schedulingService } from '../api/schedulingService';
import type { ScheduleEntry } from '../types';
import { addDays, getSubjects, localDateString } from '../utils';

type CalendarView = 'today' | 'upcoming' | 'week';

const views: { id: CalendarView; label: string }[] = [
  { id: 'today', label: 'Today' },
  { id: 'upcoming', label: 'Upcoming' },
  { id: 'week', label: 'This week' },
];

function mondayOf(date: Date): Date {
  const monday = new Date(date);
  const offset = (monday.getDay() + 6) % 7;
  monday.setDate(monday.getDate() - offset);
  return monday;
}

function formatDate(date: string, options?: Intl.DateTimeFormatOptions): string {
  return new Intl.DateTimeFormat('en-IN', options ?? { day: 'numeric', month: 'short' }).format(
    new Date(`${date}T00:00:00`),
  );
}

function formatRange(start: string, end: string): string {
  if (start === end) return formatDate(start, { weekday: 'long', day: 'numeric', month: 'long' });
  return `${formatDate(start, { day: 'numeric', month: 'short' })} — ${formatDate(end, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  })}`;
}

export function StudentCalendarPage() {
  useDocumentTitle('Study calendar');
  const queryClient = useQueryClient();
  const [view, setView] = useState<CalendarView>('week');
  const [anchorDate, setAnchorDate] = useState(() => new Date());
  const [today] = useState(() => new Date());
  const syllabusQuery = useQuery({
    queryKey: ['syllabus', 'active'],
    queryFn: notificationService.getActiveSyllabus,
  });
  const range = useMemo(() => {
    if (view === 'today') {
      const date = localDateString(today);
      return { start: date, end: date, days: [today] };
    }
    if (view === 'upcoming') {
      const startDate = addDays(anchorDate, 1);
      const endDate = addDays(anchorDate, 7);
      return {
        start: localDateString(startDate),
        end: localDateString(endDate),
        days: Array.from({ length: 7 }, (_, index) => addDays(startDate, index)),
      };
    }
    const startDate = mondayOf(anchorDate);
    const days = Array.from({ length: 7 }, (_, index) => addDays(startDate, index));
    return {
      start: localDateString(days[0] ?? startDate),
      end: localDateString(days[6] ?? startDate),
      days,
    };
  }, [anchorDate, today, view]);
  const calendarQuery = useQuery({
    queryKey: ['scheduling', 'calendar', range.start, range.end],
    queryFn: () => schedulingService.getCalendar(range.start, range.end),
  });
  const completionMutation = useMutation({
    mutationFn: ({ entryId, completed }: { entryId: string; completed: boolean }) =>
      schedulingService.updateCompletion(entryId, completed),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['scheduling', 'calendar'] });
    },
  });

  function moveRange(direction: -1 | 1) {
    setAnchorDate((date) => addDays(date, direction * 7));
  }

  const entriesByDate = useMemo(() => {
    const grouped = new Map<string, ScheduleEntry[]>();
    for (const entry of calendarQuery.data?.entries ?? []) {
      grouped.set(entry.scheduled_date, [...(grouped.get(entry.scheduled_date) ?? []), entry]);
    }
    return grouped;
  }, [calendarQuery.data?.entries]);
  const subjectTitles = useMemo(
    () =>
      new Map(
        getSubjects(syllabusQuery.data?.hierarchy ?? []).map((subject) => [
          subject.id,
          subject.title,
        ]),
      ),
    [syllabusQuery.data?.hierarchy],
  );
  const isTodayRange = view === 'today' && range.start === localDateString(new Date());

  return (
    <div className="space-y-7">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-brand-700">
            Your study rhythm
          </p>
          <h1 className="mt-1 text-3xl font-semibold leading-tight tracking-tight text-slate-900 sm:text-4xl">
            Study calendar
          </h1>
          <p className="mt-2 max-w-2xl text-base leading-6 text-slate-600">
            Work through the official syllabus one class at a time. Mark a topic complete when you
            have studied it.
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs font-medium text-slate-500">
          <CalendarDays className="h-4 w-4 text-brand-700" aria-hidden="true" />
          <span>APPSC Group 2 · Personal progress</span>
        </div>
      </header>

      {calendarQuery.isPending ? (
        <LoadingState label="Loading your study calendar…" />
      ) : calendarQuery.isError ? (
        <ErrorState
          title="Could not load your calendar"
          message={calendarQuery.error.message}
          onRetry={() => void calendarQuery.refetch()}
        />
      ) : !calendarQuery.data.schedule_id ? (
        <EmptyState
          title="Your plan is not published yet"
          description="When your learning team publishes an official syllabus plan, your topic lessons and exam revision sessions will appear here."
        />
      ) : (
        <>
          <section className="grid gap-0 border-y border-slate-200 bg-white sm:grid-cols-[1.1fr_1fr_1.2fr]">
            <div className="border-b border-slate-200 px-4 py-4 sm:border-b-0 sm:border-r sm:px-5">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Syllabus covered
              </p>
              <div className="mt-1 flex items-baseline gap-2">
                <span className="text-3xl font-bold tabular-nums tracking-tight text-slate-900">
                  {Math.round(calendarQuery.data.syllabus_coverage_percent)}%
                </span>
                <span className="text-xs text-slate-500">of planned topics</span>
              </div>
              <div
                className="mt-3 h-1.5 w-full overflow-hidden bg-slate-100"
                role="progressbar"
                aria-label="Syllabus coverage"
                aria-valuenow={calendarQuery.data.syllabus_coverage_percent}
                aria-valuemin={0}
                aria-valuemax={100}
              >
                <div
                  className="h-full bg-brand-600 transition-[width] duration-500"
                  style={{
                    width: `${String(Math.max(0, Math.min(100, calendarQuery.data.syllabus_coverage_percent)))}%`,
                  }}
                />
              </div>
            </div>
            <div className="grid grid-cols-2 border-b border-slate-200 sm:border-b-0 sm:border-r">
              <div className="px-4 py-4 sm:px-5">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Completed
                </p>
                <p className="mt-1 text-2xl font-semibold tabular-nums text-emerald-800">
                  {calendarQuery.data.completed_topics}
                </p>
                <p className="mt-0.5 text-xs text-slate-500">topics studied</p>
              </div>
              <div className="border-l border-slate-200 px-4 py-4 sm:px-5">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Remaining
                </p>
                <p className="mt-1 text-2xl font-semibold tabular-nums text-slate-900">
                  {calendarQuery.data.pending_topics}
                </p>
                <p className="mt-0.5 text-xs text-slate-500">topics to study</p>
              </div>
            </div>
            <div className="flex items-center gap-3 px-4 py-4 sm:px-5">
              <div className="grid h-10 w-10 shrink-0 place-items-center border border-amber-100 bg-amber-50 text-amber-800">
                <GraduationCap className="h-5 w-5" aria-hidden="true" />
              </div>
              <div>
                <p className="text-xs font-semibold text-slate-800">
                  {calendarQuery.data.exam_date
                    ? `Exam · ${formatDate(calendarQuery.data.exam_date, {
                        day: 'numeric',
                        month: 'long',
                        year: 'numeric',
                      })}`
                    : 'Your current learning plan'}
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  Five days before the exam are reserved for revision.
                </p>
              </div>
            </div>
          </section>

          <section className="border-y border-slate-200 bg-white">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 px-4 py-3 sm:px-5">
              <div>
                <h2 className="text-sm font-bold text-slate-900">
                  {view === 'today' && isTodayRange
                    ? 'Today’s plan'
                    : view === 'upcoming'
                      ? 'Coming up'
                      : 'Weekly plan'}
                </h2>
                <p className="mt-1 text-xs text-slate-500">{formatRange(range.start, range.end)}</p>
              </div>
              <div className="flex items-center gap-3">
                <div
                  role="group"
                  aria-label="Calendar view"
                  className="flex border border-slate-200 p-0.5"
                >
                  {views.map((item) => (
                    <button
                      type="button"
                      key={item.id}
                      aria-pressed={view === item.id}
                      onClick={() => {
                        setView(item.id);
                        setAnchorDate(new Date());
                      }}
                      className={`px-2.5 py-1.5 text-xs font-semibold transition ${
                        view === item.id
                          ? 'bg-brand-700 text-white'
                          : 'text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      {item.label}
                    </button>
                  ))}
                </div>
                {view !== 'today' && (
                  <div className="flex">
                    <button
                      type="button"
                      onClick={() => {
                        moveRange(-1);
                      }}
                      aria-label="Previous calendar range"
                      className="rounded-l-md border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50"
                    >
                      <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        moveRange(1);
                      }}
                      aria-label="Next calendar range"
                      className="-ml-px rounded-r-md border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50"
                    >
                      <ChevronRight className="h-4 w-4" aria-hidden="true" />
                    </button>
                  </div>
                )}
              </div>
            </div>
            {calendarQuery.data.entries.length === 0 ? (
              <div className="px-4 py-12 text-center sm:px-5">
                <p className="text-sm font-semibold text-slate-800">No sessions in this range</p>
                <p className="mt-1 text-xs text-slate-500">
                  Choose another view or browse a different week.
                </p>
              </div>
            ) : (
              <div
                className={
                  view === 'week'
                    ? 'grid divide-y divide-slate-200 md:grid-cols-2 md:divide-y-0 xl:grid-cols-3'
                    : ''
                }
              >
                {range.days.map((day) => {
                  const dateKey = localDateString(day);
                  const entries = entriesByDate.get(dateKey) ?? [];
                  return (
                    <DayColumn
                      key={dateKey}
                      date={dateKey}
                      entries={entries}
                      subjectTitles={subjectTitles}
                      isToday={dateKey === localDateString(today)}
                      onToggle={(entry, completed) => {
                        if (entry.id) completionMutation.mutate({ entryId: entry.id, completed });
                      }}
                      {...(completionMutation.isPending && completionMutation.variables
                        ? { pendingEntryId: completionMutation.variables.entryId }
                        : {})}
                    />
                  );
                })}
              </div>
            )}
          </section>
          {completionMutation.isError && (
            <p role="alert" className="text-sm text-red-700">
              Progress could not be saved: {completionMutation.error.message}
            </p>
          )}
        </>
      )}
    </div>
  );
}

interface DayColumnProps {
  date: string;
  entries: ScheduleEntry[];
  subjectTitles: Map<string, string>;
  isToday: boolean;
  pendingEntryId?: string;
  onToggle: (entry: ScheduleEntry, completed: boolean) => void;
}

function DayColumn({
  date,
  entries,
  subjectTitles,
  isToday,
  pendingEntryId,
  onToggle,
}: DayColumnProps) {
  return (
    <section className="min-w-0 border-b border-slate-200 last:border-b-0 md:border-r md:last:border-r-0">
      <div className="flex items-center justify-between gap-2 bg-slate-50/70 px-4 py-2.5">
        <h3 className={`text-xs font-bold ${isToday ? 'text-brand-800' : 'text-slate-700'}`}>
          {formatDate(date, { weekday: 'short', day: 'numeric', month: 'short' })}
        </h3>
        {isToday && (
          <span className="bg-brand-100 px-1.5 py-0.5 text-[10px] font-semibold text-brand-800">
            Today
          </span>
        )}
      </div>
      {entries.length === 0 ? (
        <p className="px-4 py-4 text-xs text-slate-400">No sessions scheduled</p>
      ) : (
        <ul className="divide-y divide-slate-100">
          {entries.map((entry) => {
            const isTopic = entry.activity_type === 'topic';
            const completed = entry.status === 'completed';
            const isPending = pendingEntryId === entry.id;
            return (
              <li
                key={entry.id ?? `${date}-${entry.title}`}
                className={`flex gap-3 px-4 py-3 ${completed ? 'bg-emerald-50/40' : 'bg-white'}`}
              >
                {isTopic ? (
                  <button
                    type="button"
                    onClick={() => {
                      onToggle(entry, !completed);
                    }}
                    disabled={!entry.id || isPending}
                    aria-label={`${completed ? 'Mark as not complete' : 'Mark complete'}: ${entry.title}`}
                    aria-pressed={completed}
                    className={`mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full border transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand-600 disabled:cursor-wait ${
                      completed
                        ? 'border-emerald-700 bg-emerald-700 text-white'
                        : 'border-slate-300 text-transparent hover:border-brand-600'
                    }`}
                  >
                    {completed ? (
                      <Check className="h-3 w-3" aria-hidden="true" />
                    ) : (
                      <Circle className="h-2 w-2" aria-hidden="true" />
                    )}
                  </button>
                ) : (
                  <span className="mt-0.5 grid h-5 w-5 shrink-0 place-items-center text-amber-700">
                    <Clock3 className="h-4 w-4" aria-hidden="true" />
                  </span>
                )}
                <div className="min-w-0 flex-1">
                  <p
                    className={`text-xs font-semibold leading-5 ${completed ? 'text-emerald-900' : 'text-slate-900'}`}
                  >
                    {entry.title}
                  </p>
                  <p className="mt-0.5 text-xs capitalize text-slate-500">
                    {entry.activity_type === 'topic' && entry.subject_id
                      ? (entry.subject_name ??
                        subjectTitles.get(entry.subject_id) ??
                        'Official syllabus subject')
                      : entry.activity_type.replace('_', ' ')}
                    {' · '}
                    {entry.duration_minutes} min
                  </p>
                  {entry.teacher_persona_id && (
                    <p className="mt-1 text-xs font-medium text-brand-700">
                      AI teacher · {entry.teacher_persona_name ?? 'Assigned persona'}
                    </p>
                  )}
                  {entry.preparation_due_date && (
                    <p className="mt-1 text-xs text-slate-500">
                      Prep due{' '}
                      {formatDate(entry.preparation_due_date, { day: 'numeric', month: 'short' })}
                    </p>
                  )}
                  {completed && (
                    <p className="mt-1 text-xs font-medium text-emerald-800">Completed</p>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
