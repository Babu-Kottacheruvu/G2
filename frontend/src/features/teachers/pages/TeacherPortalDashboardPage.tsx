import { useQuery } from '@tanstack/react-query';
import { ArrowRight, BookOpen, CalendarDays } from 'lucide-react';
import { Link } from 'react-router-dom';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { paths } from '@/routes/paths';
import { teacherPortalService } from '../portalService';

export function TeacherPortalDashboardPage() {
  useDocumentTitle('Teacher dashboard');
  const query = useQuery({
    queryKey: ['teacher', 'portal', 'dashboard'],
    queryFn: teacherPortalService.getDashboard,
  });

  if (query.isPending) return <LoadingState label="Loading teaching workload…" />;
  if (query.isError) {
    return <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />;
  }

  const metrics = query.data.workload ?? query.data.metrics ?? {};
  const assignments = query.data.assignments ?? [];
  const lessons = query.data.recent_lessons ?? [];
  const schedule = query.data.upcoming_classes ?? [];

  return (
    <div className="space-y-6">
      <header>
        <p className="text-xs font-semibold uppercase tracking-wide text-brand-600">Assigned workspace</p>
        <h1 className="mt-1 text-2xl font-bold text-slate-900">
          {query.data.teacher_name ? `Welcome, ${query.data.teacher_name}` : 'Teacher dashboard'}
        </h1>
        <p className="mt-1 text-sm text-slate-600">Your current subject assignments, upcoming classes and lesson workflow.</p>
      </header>

      {Object.keys(metrics).length ? (
        <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-label="Teaching metrics">
          {Object.entries(metrics).map(([key, value]) => (
            <article key={key} className="rounded-xl border border-slate-200 bg-white p-4">
              <p className="text-xs font-medium text-slate-500">{key.replace(/_/g, ' ')}</p>
              <p className="mt-2 text-2xl font-bold text-slate-900">{value ?? '—'}</p>
            </article>
          ))}
        </section>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-slate-200 bg-white">
          <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
            <div className="flex items-center gap-2"><BookOpen className="h-4 w-4 text-brand-600" /><h2 className="text-sm font-bold">Assigned subjects</h2></div>
            <Link to={paths.teacher.lessons} className="text-xs font-semibold text-brand-700">Open Lesson Studio <ArrowRight className="ml-1 inline h-3.5 w-3.5" /></Link>
          </div>
          {assignments.length ? (
            <ul className="divide-y divide-slate-100">
              {assignments.map((assignment, index) => (
                <li key={String(assignment.id ?? index)} className="px-5 py-4">
                  <p className="text-sm font-semibold text-slate-800">{String(assignment.subject_name ?? 'Assigned subject')}</p>
                  <p className="mt-1 text-xs text-slate-500">{String(assignment.role ?? 'Teacher')} · {String(assignment.academic_year ?? '')}</p>
                </li>
              ))}
            </ul>
          ) : <EmptyState title="No assigned subjects" description="No assigned subjects were returned by the portal API." />}
        </section>

        <section className="rounded-xl border border-slate-200 bg-white">
          <div className="flex items-center gap-2 border-b border-slate-200 px-5 py-4"><CalendarDays className="h-4 w-4 text-brand-600" /><h2 className="text-sm font-bold">Schedule and owned work</h2></div>
          {schedule.length || lessons.length ? (
            <ul className="divide-y divide-slate-100">
              {schedule.slice(0, 4).map((entry, index) => (
                <li key={String(entry.id ?? index)} className="px-5 py-3">
                  <p className="text-sm font-medium text-slate-800">{String(entry.title ?? 'Scheduled teaching session')}</p>
                  {typeof entry.scheduled_date === 'string' ? <p className="text-xs text-slate-500">{new Date(entry.scheduled_date).toLocaleDateString()} · {String(entry.status ?? 'scheduled')}</p> : null}
                </li>
              ))}
              {lessons.slice(0, 4).map((lesson, index) => (
                <li key={String(lesson.id ?? index)} className="px-5 py-3">
                  <p className="text-sm font-medium text-slate-800">Lesson · {String(lesson.topic_id ?? 'Topic')}</p>
                  <p className="text-xs text-slate-500">{String(lesson.workflow_state ?? 'Draft')} · updated {typeof lesson.updated_at === 'string' ? new Date(lesson.updated_at).toLocaleDateString() : '—'}</p>
                </li>
              ))}
            </ul>
          ) : <EmptyState title="No upcoming work" description="No schedule or owned lesson records are available." />}
        </section>
      </div>
    </div>
  );
}
