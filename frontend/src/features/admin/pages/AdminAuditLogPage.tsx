import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { portalService } from '../api/portalService';

export function AdminAuditLogPage() {
  useDocumentTitle('Audit log');
  const [action, setAction] = useState('');
  const [page, setPage] = useState(1);
  const query = useQuery({
    queryKey: ['admin', 'portal', 'audit-logs', { action, page }],
    queryFn: () =>
      portalService.listAuditLogs({
        ...(action ? { action } : {}),
        page,
        page_size: 25,
      }),
  });
  const logs = query.data ? (query.data.logs ?? query.data.items ?? []) : [];

  return (
    <div className="space-y-5">
      <header><h1 className="text-2xl font-bold text-slate-900">Audit log</h1><p className="mt-1 text-sm text-slate-600">Review administrative actions and configuration changes.</p></header>
      <div className="rounded-xl border border-slate-200 bg-white p-4">
        <label className="text-xs font-semibold text-slate-600">Action filter
          <input value={action} onChange={(event) => { setPage(1); setAction(event.target.value); }} placeholder="Exact action, e.g. user.role.updated" className="mt-1 block h-9 w-full rounded-lg border border-slate-300 px-3 text-sm sm:max-w-md" />
        </label>
      </div>
      {query.isPending ? <LoadingState label="Loading audit records…" /> : query.isError ? (
        <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />
      ) : logs.length ? (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
          <div className="overflow-x-auto"><table className="w-full text-left"><thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-4 py-3">Action</th><th className="px-4 py-3">Actor</th><th className="px-4 py-3">Target</th><th className="px-4 py-3">Time</th></tr></thead><tbody className="divide-y divide-slate-100">{logs.map((log) => (
            <tr key={String(log.id)}><td className="px-4 py-3 text-sm font-semibold text-slate-800">{log.action}</td><td className="px-4 py-3 text-sm text-slate-600">{log.actor_name ?? log.actor_email ?? log.actor_id ?? '—'}</td><td className="px-4 py-3 text-sm text-slate-600">{log.entity_type ? `${log.entity_type} ${log.entity_id ?? ''}` : '—'}</td><td className="whitespace-nowrap px-4 py-3 text-xs text-slate-500">{(log.occurred_at ?? log.created_at) ? new Date(String(log.occurred_at ?? log.created_at)).toLocaleString() : '—'}</td></tr>
          ))}</tbody></table></div>
          <div className="flex justify-between border-t border-slate-200 px-4 py-3 text-sm"><button type="button" disabled={page === 1} onClick={() => setPage((value) => value - 1)} className="rounded-md border px-3 py-1.5 disabled:opacity-40">Previous</button><span>Page {page} of {Math.max(1, query.data?.pagination?.pages ?? 1)}</span><button type="button" disabled={page >= (query.data?.pagination?.pages ?? 1)} onClick={() => setPage((value) => value + 1)} className="rounded-md border px-3 py-1.5 disabled:opacity-40">Next</button></div>
        </div>
      ) : <EmptyState title="No audit records" description="No records match this filter." />}
    </div>
  );
}
