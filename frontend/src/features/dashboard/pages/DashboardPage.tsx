import { useQuery } from '@tanstack/react-query';
import { Activity, CheckCircle2, AlertTriangle } from 'lucide-react';
import { ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { healthService } from '@/services';
import { useAuthStore } from '@/stores/authStore';
import type { UserRole } from '@/types';

const ROLE_TITLES: Record<UserRole, string> = {
  student: 'Student dashboard',
  teacher: 'Teacher dashboard',
  admin: 'Administrator dashboard',
};

const ROLE_DESCRIPTIONS: Record<UserRole, string> = {
  student: 'Track your APPSC Group 2 syllabus progress, mock tests, and revision plan.',
  teacher: 'Manage classes, lessons, quizzes, and learner performance.',
  admin: 'Oversee users, curriculum, schedules, and platform health.',
};

interface DashboardPageProps {
  role: UserRole;
}

export function DashboardPage({ role }: DashboardPageProps) {
  useDocumentTitle(ROLE_TITLES[role]);
  const user = useAuthStore((state) => state.user);
  const healthQuery = useQuery({ queryKey: ['health'], queryFn: healthService.getHealth });

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold text-slate-900">
          {ROLE_TITLES[role]}
          {user?.full_name ? `, ${user.full_name}` : ''}
        </h1>
        <p className="mt-1 text-sm text-slate-600">{ROLE_DESCRIPTIONS[role]}</p>
      </header>

      <section
        aria-label="System status"
        className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
      >
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-800">
          <Activity className="h-4 w-4 text-brand-600" aria-hidden="true" />
          API health
        </div>
        {healthQuery.isPending ? (
          <div className="mt-4">
            <LoadingState label="Checking API health…" />
          </div>
        ) : healthQuery.isError ? (
          <div className="mt-4">
            <ErrorState
              title="API unavailable"
              message={healthQuery.error.message}
              onRetry={() => void healthQuery.refetch()}
            />
          </div>
        ) : (
          <div className="mt-4 flex flex-wrap items-center gap-3">
            {healthQuery.data.status === 'ok' ? (
              <CheckCircle2 className="h-5 w-5 text-emerald-600" aria-hidden="true" />
            ) : (
              <AlertTriangle className="h-5 w-5 text-amber-500" aria-hidden="true" />
            )}
            <span className="text-sm font-medium capitalize text-slate-800">
              {healthQuery.data.status}
            </span>
            <span className="text-xs text-slate-500">
              v{healthQuery.data.version} · {healthQuery.data.environment} · DB:{' '}
              {healthQuery.data.checks.database ?? 'unknown'}
            </span>
          </div>
        )}
      </section>

      <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {['Syllabus coverage', 'Practice quizzes', 'Revision schedule'].map((card) => (
          <div key={card} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-800">{card}</h2>
            <p className="mt-2 text-xs text-slate-500">
              Available when this feature ships in the next phase.
            </p>
          </div>
        ))}
      </section>
    </div>
  );
}
