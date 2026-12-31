import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { portalService } from '../api/portalService';
import type { AdminRole } from '../types';

const permissionLabels: Array<[keyof AdminRole['permissions'], string]> = [
  ['can_approve_content', 'Approve content'],
  ['can_publish_content', 'Publish content'],
  ['can_manage_users', 'Manage users'],
  ['can_manage_syllabus', 'Manage syllabus'],
  ['can_review_ai_lessons', 'Review AI lessons'],
];

export function AdminRolesPage() {
  useDocumentTitle('Roles and permissions');
  const [draft, setDraft] = useState<AdminRole['permissions'] | null>(null);
  const [roleId, setRoleId] = useState<string | number | null>(null);
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ['admin', 'portal', 'roles'], queryFn: portalService.listRoles });
  const mutation = useMutation({
    mutationFn: ({ id, permissions }: { id: string | number; permissions: AdminRole['permissions'] }) =>
      portalService.updateRolePermissions(id, permissions),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['admin', 'portal', 'roles'] }),
  });
  const response = query.data;
  const roles = Array.isArray(response) ? response : response?.roles ?? [];

  useEffect(() => {
    const firstRole = roles[0];
    if (!roleId && firstRole) {
      setRoleId(firstRole.id);
      setDraft({ ...firstRole.permissions });
    }
  }, [roles, roleId]);

  if (query.isPending) return <LoadingState label="Loading roles…" />;
  if (query.isError) return <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />;
  if (!roles.length) return <EmptyState title="No roles available" description="The roles API returned no role definitions." />;

  const selected = roles.find((role) => String(role.id) === String(roleId)) ?? roles[0];
  if (!selected) return <EmptyState title="No role selected" description="The roles API returned no selectable role." />;

  return (
    <div className="space-y-5">
      <header><h1 className="text-2xl font-bold text-slate-900">Roles and permissions</h1><p className="mt-1 text-sm text-slate-600">Configure explicit portal capabilities.</p></header>
      <div className="grid gap-5 lg:grid-cols-[240px_1fr]">
        <nav aria-label="Roles" className="rounded-xl border border-slate-200 bg-white p-2">
          {roles.map((role) => (
            <button key={String(role.id)} type="button" onClick={() => { setRoleId(role.id); setDraft({ ...role.permissions }); }} className={`w-full rounded-lg px-3 py-2 text-left text-sm ${String(role.id) === String(selected.id) ? 'bg-brand-50 font-semibold text-brand-700' : 'text-slate-600 hover:bg-slate-50'}`}>{role.name}</button>
          ))}
        </nav>
        {draft ? (
          <section className="rounded-xl border border-slate-200 bg-white p-5">
            <h2 className="text-base font-bold text-slate-900">{selected.name} permissions</h2>
            <div className="mt-4 divide-y divide-slate-100">
              {permissionLabels.map(([key, label]) => (
                <label key={key} className={`flex items-center justify-between py-3 text-sm ${selected.editable === false ? 'text-slate-400' : 'text-slate-700'}`}><span>{label}</span><input type="checkbox" checked={draft[key]} disabled={selected.editable === false} onChange={(event) => setDraft({ ...draft, [key]: event.target.checked })} className="h-4 w-4 accent-brand-600 disabled:opacity-50" /></label>
              ))}
            </div>
            {selected.editable === false ? <p className="mt-3 text-sm text-slate-500">This built-in role is protected and cannot be changed.</p> : null}
            <button type="button" disabled={mutation.isPending || selected.editable === false} onClick={() => mutation.mutate({ id: selected.id, permissions: draft })} className="mt-4 rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60">{mutation.isPending ? 'Saving…' : 'Save permissions'}</button>
            {mutation.isError ? <p role="alert" className="mt-3 text-sm text-red-700">{mutation.error.message}</p> : null}
          </section>
        ) : null}
      </div>
    </div>
  );
}
