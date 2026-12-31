import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { ArrowRight } from 'lucide-react';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { paths } from '@/routes/paths';
import { teacherPortalService } from '../portalService';

export function TeacherAssignmentsPage() {
  useDocumentTitle('Assigned work');
  const query = useQuery({
    queryKey: ['teacher', 'portal', 'assignments'],
    queryFn: teacherPortalService.listAssignments,
  });
  const response = query.data;
  const assignments = Array.isArray(response) ? response : response?.assignments ?? [];

  if (query.isPending) return <LoadingState label="Loading assigned work…" />;
  if (query.isError) return <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />;

  return (
    <div className="space-y-5">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div><h1 className="text-2xl font-bold text-slate-900">Assigned work</h1><p className="mt-1 text-sm text-slate-600">Topics and records assigned to you.</p></div>
        <Link to={paths.teacher.lessons} className="inline-flex items-center text-sm font-semibold text-brand-700">Open bilingual Lesson Studio <ArrowRight className="ml-1 h-4 w-4" /></Link>
      </header>
      {assignments.length ? (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
          <ul className="divide-y divide-slate-100">
            {assignments.map((assignment) => (
              <li key={String(assignment.id)} className="flex items-center justify-between gap-4 px-5 py-4">
                <div>
                  <p className="text-sm font-semibold text-slate-800">{assignment.subject_name ?? 'Assigned subject'}</p>
                  <p className="mt-1 text-xs text-slate-500">
                    {assignment.role ?? 'Teacher'} · {assignment.academic_year ?? 'Current academic year'}
                    {assignment.cohort ? ` · ${assignment.cohort}` : ''}
                  </p>
                </div>
                <span className="whitespace-nowrap text-xs text-slate-500">
                  {assignment.starts_on || assignment.ends_on
                    ? `${assignment.starts_on ?? 'Ongoing'} — ${assignment.ends_on ?? 'Ongoing'}`
                    : 'Active assignment'}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : <EmptyState title="No assigned work" description="The portal API has no assignments for this account." />}
    </div>
  );
}
