import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CalendarClock, CheckCircle2, Clock3, RotateCcw } from 'lucide-react';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { studentLearningService } from '@/features/dashboard/api/studentLearningService';
import type { RevisionTask } from '@/features/dashboard/types';

function dateKey(value: Date): string {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, '0');
  const day = String(value.getDate()).padStart(2, '0');
  return `${String(year)}-${month}-${day}`;
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat('en-IN', {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
  }).format(new Date(value));
}

export function StudentRevisionPage() {
  useDocumentTitle('Revision plan');
  const queryClient = useQueryClient();
  const [startedTasks, setStartedTasks] = useState<Record<string, boolean>>({});
  const query = useQuery({
    queryKey: ['learning', 'revision'],
    queryFn: async () => {
      await studentLearningService.syncRevision();
      const [tasksResponse, historyResponse, notificationsResponse] = await Promise.all([
        studentLearningService.listRevisionTasks(),
        studentLearningService.getRevisionHistory(),
        studentLearningService.getRevisionNotifications(),
      ]);
      return {
        tasks: tasksResponse.tasks,
        reviews: historyResponse.reviews,
        notifications: notificationsResponse.notifications,
      };
    },
  });
  const completion = useMutation({
    mutationFn: (task: RevisionTask) => studentLearningService.completeRevision(task.id),
    onSuccess: async () => {
      setStartedTasks({});
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['learning', 'revision'] }),
        queryClient.invalidateQueries({ queryKey: ['learning', 'dashboard'] }),
        queryClient.invalidateQueries({ queryKey: ['learning', 'analytics'] }),
      ]);
    },
  });
  const start = useMutation({
    mutationFn: studentLearningService.startRevision,
    onSuccess: (started) => {
      setStartedTasks((current) => ({ ...current, [started.id]: true }));
    },
  });

  const today = new Date();
  const calendarDays = Array.from({ length: 14 }, (_, index) => {
    const day = new Date(today);
    day.setDate(day.getDate() + index);
    return day;
  });

  if (query.isPending) return <LoadingState label="Loading your revision plan..." />;
  if (query.isError) {
    return (
      <ErrorState
        title="Revision plan unavailable"
        message={query.error.message}
        onRetry={() => void query.refetch()}
      />
    );
  }
  const { tasks, reviews, notifications } = query.data;
  const todayKey = dateKey(today);
  const overdue = tasks.filter((task) => task.due_at.slice(0, 10) < todayKey);
  const taskMap = new Map<string, RevisionTask[]>();
  for (const task of tasks) {
    const key = task.due_at.slice(0, 10);
    taskMap.set(key, [...(taskMap.get(key) ?? []), task]);
  }

  return (
    <div className="space-y-7">
      <header className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.17em] text-violet-700">
            Spaced repetition
          </p>
          <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-950">
            Revision plan
          </h1>
          <p className="mt-2 max-w-2xl text-sm leading-6 text-slate-600">
            Review completed syllabus topics at increasing intervals. Performance and exam timing
            affect priority and the next due date.
          </p>
        </div>
        <div className="flex items-center gap-2 border border-slate-200 bg-white px-3 py-2 text-xs text-slate-600">
          <RotateCcw className="h-4 w-4 text-violet-700" aria-hidden="true" />
          Default intervals: 1, 3, 7, 14, 30 days
        </div>
      </header>

      {overdue.length > 0 && (
        <section className="border border-rose-200 bg-rose-50 p-4">
          <h2 className="text-sm font-bold text-rose-950">Overdue reviews</h2>
          <p className="mt-1 text-xs text-rose-900">
            These tasks are still pending. Complete them to update the next interval.
          </p>
          <div className="mt-3 grid gap-2 md:grid-cols-2">
            {overdue.map((task) => (
              <TaskCard
                key={task.id}
                task={task}
                started={startedTasks[task.id] ?? task.status === 'in_progress'}
                isStarting={start.isPending && start.variables === task.id}
                isPending={completion.isPending && completion.variables?.id === task.id}
                errorMessage={
                  completion.isError && completion.variables?.id === task.id
                    ? completion.error.message
                    : null
                }
                startErrorMessage={
                  start.isError && start.variables === task.id ? start.error.message : null
                }
                onStart={() => {
                  start.mutate(task.id);
                }}
                onComplete={() => {
                  completion.mutate(task);
                }}
              />
            ))}
          </div>
        </section>
      )}

      <section className="border border-slate-200 bg-white">
        <div className="flex items-center gap-2 border-b border-slate-200 px-4 py-4 sm:px-5">
          <CalendarClock className="h-4 w-4 text-violet-700" aria-hidden="true" />
          <div>
            <h2 className="font-semibold text-slate-950">Revision calendar</h2>
            <p className="mt-1 text-xs text-slate-500">
              Upcoming tasks based on your saved schedule
            </p>
          </div>
        </div>
        <div className="grid divide-y divide-slate-200 sm:grid-cols-2 sm:divide-x sm:divide-y-0 lg:grid-cols-4 xl:grid-cols-7">
          {calendarDays.map((day) => {
            const key = dateKey(day);
            const dayTasks = taskMap.get(key) ?? [];
            return (
              <div key={key} className="min-h-28 p-3">
                <p
                  className={`text-xs font-bold ${key === todayKey ? 'text-violet-800' : 'text-slate-600'}`}
                >
                  {formatDate(key)}
                  {key === todayKey ? ' · Today' : ''}
                </p>
                <ul className="mt-2 space-y-1.5">
                  {dayTasks.map((task) => (
                    <li
                      key={task.id}
                      className={`truncate border-l-2 px-2 py-1 text-[11px] font-medium ${
                        task.priority === 'high'
                          ? 'border-rose-500 bg-rose-50 text-rose-900'
                          : 'border-violet-500 bg-violet-50 text-violet-900'
                      }`}
                      title={`${task.topic_title} · ${task.reason}`}
                    >
                      {task.topic_title}
                    </li>
                  ))}
                  {dayTasks.length === 0 && (
                    <li className="text-[11px] text-slate-400">No reviews</li>
                  )}
                </ul>
              </div>
            );
          })}
        </div>
      </section>

      <section className="grid gap-5 lg:grid-cols-[minmax(0,1.3fr)_minmax(280px,0.7fr)]">
        <div className="border border-slate-200 bg-white">
          <div className="border-b border-slate-200 px-4 py-4 sm:px-5">
            <h2 className="font-semibold text-slate-950">Pending revision tasks</h2>
            <p className="mt-1 text-xs text-slate-500">
              Starting a review tracks elapsed time until you mark it complete.
            </p>
          </div>
          {tasks.length === 0 ? (
            <EmptyState
              title="No revision tasks yet"
              description="Complete a scheduled classroom topic to create its first spaced-repetition review."
            />
          ) : (
            <ul className="divide-y divide-slate-100">
              {tasks
                .filter((task) => task.due_at.slice(0, 10) >= todayKey)
                .map((task) => (
                  <li key={task.id} className="p-4 sm:px-5">
                    <TaskCard
                      task={task}
                      started={startedTasks[task.id] ?? task.status === 'in_progress'}
                      isStarting={start.isPending && start.variables === task.id}
                      isPending={completion.isPending && completion.variables?.id === task.id}
                      errorMessage={
                        completion.isError && completion.variables?.id === task.id
                          ? completion.error.message
                          : null
                      }
                      startErrorMessage={
                        start.isError && start.variables === task.id ? start.error.message : null
                      }
                      onStart={() => {
                        start.mutate(task.id);
                      }}
                      onComplete={() => {
                        completion.mutate(task);
                      }}
                    />
                  </li>
                ))}
            </ul>
          )}
        </div>
        <div className="space-y-5">
          <section className="border border-slate-200 bg-white">
            <div className="flex items-center gap-2 border-b border-slate-200 px-4 py-4">
              <Clock3 className="h-4 w-4 text-amber-700" aria-hidden="true" />
              <h2 className="font-semibold text-slate-950">Revision reminders</h2>
            </div>
            {notifications.length === 0 ? (
              <p className="p-4 text-sm text-slate-500">No revision reminders are due yet.</p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {notifications.slice(0, 5).map((notification) => (
                  <li key={notification.id} className="px-4 py-3">
                    <p className="text-sm font-semibold text-slate-900">{notification.title}</p>
                    <p className="mt-1 text-xs text-slate-600">{notification.body}</p>
                    <p className="mt-1 text-[11px] text-slate-500">
                      Due {formatDate(notification.scheduled_for.slice(0, 10))}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <section className="border border-slate-200 bg-white">
            <div className="flex items-center gap-2 border-b border-slate-200 px-4 py-4">
              <CheckCircle2 className="h-4 w-4 text-emerald-700" aria-hidden="true" />
              <h2 className="font-semibold text-slate-950">Review history</h2>
            </div>
            {reviews.length === 0 ? (
              <p className="p-4 text-sm text-slate-500">
                Completed revision reviews will appear here.
              </p>
            ) : (
              <ul className="divide-y divide-slate-100">
                {reviews.slice(0, 6).map((review) => (
                  <li key={review.id} className="px-4 py-3">
                    <div className="flex items-center justify-between gap-2">
                      <p className="truncate text-sm font-medium text-slate-800">
                        {review.topic_title}
                      </p>
                      <span className="shrink-0 text-xs font-semibold text-emerald-800">
                        {review.accuracy === null ? 'No quiz score' : `${String(review.accuracy)}%`}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      Review {review.review_number} · {Math.round(review.duration_seconds / 60)} min
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </section>
    </div>
  );
}

function TaskCard({
  task,
  started,
  isStarting,
  isPending,
  errorMessage,
  startErrorMessage,
  onStart,
  onComplete,
}: {
  task: RevisionTask;
  started: boolean;
  isStarting: boolean;
  isPending: boolean;
  errorMessage: string | null;
  startErrorMessage: string | null;
  onStart: () => void;
  onComplete: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-sm font-semibold text-slate-900">{task.topic_title}</p>
          <span
            className={`px-2 py-0.5 text-[10px] font-bold uppercase ${
              task.priority === 'high'
                ? 'bg-rose-50 text-rose-800'
                : task.priority === 'medium'
                  ? 'bg-amber-50 text-amber-800'
                  : 'bg-slate-100 text-slate-700'
            }`}
          >
            {task.priority} priority
          </span>
        </div>
        <p className="mt-1 text-xs text-slate-500">
          Review {task.review_number} · {task.interval_days}-day interval · Due{' '}
          {formatDate(task.due_at.slice(0, 10))}
        </p>
        <p className="mt-1 text-xs text-slate-600">{task.reason}</p>
        {errorMessage && (
          <p role="alert" className="mt-1 text-xs text-rose-700">
            {errorMessage}
          </p>
        )}
        {startErrorMessage && (
          <p role="alert" className="mt-1 text-xs text-rose-700">
            {startErrorMessage}
          </p>
        )}
      </div>
      {started ? (
        <button
          type="button"
          disabled={isPending}
          onClick={onComplete}
          className="min-h-10 border border-emerald-700 bg-emerald-700 px-3 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-60"
        >
          {isPending ? 'Saving…' : 'Mark reviewed'}
        </button>
      ) : (
        <button
          type="button"
          disabled={isStarting}
          onClick={onStart}
          className="min-h-10 border border-violet-300 bg-white px-3 text-xs font-semibold text-violet-900 hover:bg-violet-50"
        >
          {isStarting ? 'Starting…' : 'Start review'}
        </button>
      )}
    </div>
  );
}
