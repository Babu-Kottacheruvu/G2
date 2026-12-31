import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { AlertCircle, ArrowRight, BarChart3, Users } from 'lucide-react';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { paths } from '@/routes/paths';
import { portalService } from '../api/portalService';

function humanize(value: string) {
  return value.replace(/_/g, ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function AdminPortalDashboardPage() {
  useDocumentTitle('Administrator dashboard');
  const query = useQuery({
    queryKey: ['admin', 'portal', 'dashboard'],
    queryFn: portalService.getAdminDashboard,
  });

  if (query.isPending) return <LoadingState label="Loading platform dashboard…" />;
  if (query.isError) {
    return <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />;
  }

  const metrics = query.data.statistics ?? query.data.metrics ?? {};
  const activity = query.data.recent_activity ?? [];
  const statusGroups = query.data.content_status ?? {};
  const queues = query.data.review_queues ?? {
    lessons_awaiting_review: [
      ...Array(Number(metrics.lessons_awaiting_review ?? 0)).fill({}),
    ],
    assessments_awaiting_review: [
      ...Array(Number(metrics.assessments_awaiting_review ?? 0)).fill({}),
    ],
    questions_awaiting_review: [
      ...Array(Number(metrics.questions_awaiting_review ?? 0)).fill({}),
    ],
  };
  const activeQueues = Object.entries(queues).filter(([, items]) => items.length > 0);

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold text-slate-900">Administrator dashboard</h1>
        <p className="mt-1 text-sm text-slate-600">Platform operations and content review.</p>
      </header>

      {Object.keys(metrics).length ? (
        <section aria-label="Platform metrics" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {Object.entries(metrics).map(([key, value]) => (
            <article key={key} className="border-l-2 border-brand-500 bg-white px-5 py-4 shadow-sm">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{humanize(key)}</p>
              <p className="mt-2 text-2xl font-bold text-slate-900">{value ?? '—'}</p>
            </article>
          ))}
        </section>
      ) : (
        <EmptyState title="No platform metrics" description="The dashboard returned no metric data." />
      )}

      <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
        <section className="rounded-xl border border-slate-200 bg-white">
          <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
            <div className="flex items-center gap-2">
              <BarChart3 className="h-4 w-4 text-brand-600" />
              <h2 className="text-sm font-bold text-slate-900">Review queues</h2>
            </div>
            <Link to={paths.admin.lessons} className="text-xs font-semibold text-brand-700 hover:text-brand-800">
              Open review
              <ArrowRight className="ml-1 inline h-3.5 w-3.5" />
            </Link>
          </div>
          {activeQueues.length ? (
            <div className="divide-y divide-slate-100">
              {activeQueues.map(([name, items]) => (
                <div key={name} className="flex items-center justify-between px-5 py-4">
                  <div>
                    <p className="text-sm font-semibold text-slate-800">{humanize(name)}</p>
                    <p className="mt-0.5 text-xs text-slate-500">{items.length} item{items.length === 1 ? '' : 's'} awaiting review</p>
                  </div>
                  <AlertCircle className="h-4 w-4 text-amber-500" />
                </div>
              ))}
            </div>
          ) : (
            <EmptyState title="No review queue data" description="There are no queued review items in the response." />
          )}
          {Object.keys(statusGroups).length ? (
            <div className="border-t border-slate-200 px-5 py-4">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Content status
              </h3>
              <div className="mt-3 space-y-3">
                {Object.entries(statusGroups).map(([group, states]) => (
                  <div key={group}>
                    <p className="text-xs font-semibold text-slate-700">{humanize(group)}</p>
                    <div className="mt-1 flex flex-wrap gap-2">
                      {Object.entries(states).map(([state, count]) => (
                        <span
                          key={state}
                          className="rounded-full bg-slate-100 px-2 py-1 text-[11px] text-slate-600"
                        >
                          {humanize(state)}: {count}
                        </span>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </section>

        <section className="rounded-xl border border-slate-200 bg-white">
          <div className="flex items-center gap-2 border-b border-slate-200 px-5 py-4">
            <Users className="h-4 w-4 text-brand-600" />
            <h2 className="text-sm font-bold text-slate-900">Recent activity</h2>
          </div>
          {activity.length ? (
            <ul className="divide-y divide-slate-100">
              {activity.slice(0, 8).map((item, index) => (
                <li key={String(item.id ?? index)} className="px-5 py-3">
                  <p className="text-sm font-medium text-slate-800">
                    {String(item.action ?? item.title ?? item.event ?? 'Activity')}
                  </p>
                  {typeof (item.occurred_at ?? item.created_at) === 'string' ? (
                    <time className="mt-1 block text-xs text-slate-500">{new Date(String(item.occurred_at ?? item.created_at)).toLocaleString()}</time>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title="No recent activity" description="The activity log is currently empty." />
          )}
        </section>
      </div>
    </div>
  );
}
