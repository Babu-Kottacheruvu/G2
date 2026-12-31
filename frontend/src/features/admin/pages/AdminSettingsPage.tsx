import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { portalService } from '../api/portalService';

export function AdminSettingsPage() {
  useDocumentTitle('Application settings');
  const [draft, setDraft] = useState<Record<string, unknown> | null>(null);
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ['admin', 'portal', 'settings'], queryFn: portalService.getSettings });
  const mutation = useMutation({
    mutationFn: (settings: Record<string, unknown>) => portalService.updateSettings(settings),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['admin', 'portal', 'settings'] }),
  });

  useEffect(() => {
    if (query.data && draft === null) setDraft({ ...query.data.settings });
  }, [query.data, draft]);

  if (query.isPending) return <LoadingState label="Loading application settings…" />;
  if (query.isError) return <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />;
  if (!draft || !Object.keys(draft).length) return <EmptyState title="No settings available" description="The server returned no configured settings." />;

  return (
    <div className="space-y-5">
      <header><h1 className="text-2xl font-bold text-slate-900">Application settings</h1><p className="mt-1 text-sm text-slate-600">Editable allowlisted server settings.</p></header>
      <form onSubmit={(event) => { event.preventDefault(); mutation.mutate(draft); }} className="max-w-3xl rounded-xl border border-slate-200 bg-white p-5">
        <div className="divide-y divide-slate-100">
          {Object.entries(draft).map(([key, value]) => (
            <label key={key} className="flex flex-col gap-1.5 py-3 text-sm font-semibold text-slate-700 sm:flex-row sm:items-center sm:justify-between">
              <span>{key.replace(/_/g, ' ')}</span>
              {typeof value === 'boolean' ? (
                <input type="checkbox" checked={value} onChange={(event) => setDraft({ ...draft, [key]: event.target.checked })} className="h-4 w-4 accent-brand-600" />
              ) : typeof value === 'number' ? (
                <input type="number" value={value} onChange={(event) => setDraft({ ...draft, [key]: Number(event.target.value) })} className="h-9 rounded-lg border border-slate-300 px-3 font-normal sm:w-64" />
              ) : (
                <input type="text" value={typeof value === 'string' ? value : JSON.stringify(value)} onChange={(event) => setDraft({ ...draft, [key]: event.target.value })} className="h-9 rounded-lg border border-slate-300 px-3 font-normal sm:w-64" />
              )}
            </label>
          ))}
        </div>
        <button type="submit" disabled={mutation.isPending} className="mt-4 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60">{mutation.isPending ? 'Saving…' : 'Save settings'}</button>
        {mutation.isError ? <p role="alert" className="mt-3 text-sm text-red-700">{mutation.error.message}</p> : null}
        {mutation.isSuccess ? <p role="status" className="mt-3 text-sm font-medium text-emerald-700">Settings saved.</p> : null}
      </form>
    </div>
  );
}
