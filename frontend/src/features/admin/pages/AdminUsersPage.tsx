import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { Search } from 'lucide-react';
import { EmptyState, ErrorState, LoadingState } from '@/components/ui';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { portalService } from '../api/portalService';
import type { AdminPortalUser } from '../types';

export function AdminUsersPage() {
  useDocumentTitle('Users');
  const [q, setQ] = useState('');
  const [role, setRole] = useState('');
  const [active, setActive] = useState('');
  const [page, setPage] = useState(1);
  const [invite, setInvite] = useState({ email: '', full_name: '', role: 'student' as 'student' | 'teacher' });
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: ['admin', 'portal', 'users', { q, role, active, page }],
    queryFn: () =>
      portalService.listUsers({
        ...(q ? { q } : {}),
        ...(role ? { role } : {}),
        ...(active ? { active } : {}),
        page,
        page_size: 20,
      }),
  });
  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string | number; payload: { role?: AdminPortalUser['role']; is_active?: boolean; full_name?: string } }) =>
      portalService.updateUser(id, payload),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['admin', 'portal', 'users'] }),
  });
  const inviteMutation = useMutation({
    mutationFn: portalService.inviteUser,
    onSuccess: () => {
      setInvite({ email: '', full_name: '', role: 'student' });
      void queryClient.invalidateQueries({ queryKey: ['admin', 'portal', 'users'] });
    },
  });

  const users = query.data ? (query.data.users ?? query.data.items ?? []) : [];
  const pagination = query.data?.pagination;
  const total = pagination?.total ?? query.data?.total ?? users.length;
  const pages = pagination?.pages ?? Math.ceil(total / 20);

  return (
    <div className="space-y-5">
      <header><h1 className="text-2xl font-bold text-slate-900">Users</h1><p className="mt-1 text-sm text-slate-600">Search accounts and manage trusted role and access settings.</p></header>

      <form
        onSubmit={(event) => {
          event.preventDefault();
          inviteMutation.mutate(invite);
        }}
        className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 sm:grid-cols-2 lg:grid-cols-[1fr_1fr_150px_auto]"
      >
        <label className="text-xs font-semibold text-slate-600">
          Full name
          <input
            required
            value={invite.full_name}
            onChange={(event) => setInvite({ ...invite, full_name: event.target.value })}
            className="mt-1 h-9 w-full rounded-lg border border-slate-300 px-3 text-sm font-normal"
          />
        </label>
        <label className="text-xs font-semibold text-slate-600">
          Email invitation
          <input
            required
            type="email"
            value={invite.email}
            onChange={(event) => setInvite({ ...invite, email: event.target.value })}
            className="mt-1 h-9 w-full rounded-lg border border-slate-300 px-3 text-sm font-normal"
          />
        </label>
        <label className="text-xs font-semibold text-slate-600">
          Initial role
          <select
            value={invite.role}
            onChange={(event) => setInvite({ ...invite, role: event.target.value as 'student' | 'teacher' })}
            className="mt-1 h-9 w-full rounded-lg border border-slate-300 px-3 text-sm font-normal"
          >
            <option value="student">Student</option>
            <option value="teacher">Teacher</option>
          </select>
        </label>
        <button
          type="submit"
          disabled={inviteMutation.isPending || !invite.email || !invite.full_name}
          className="self-end rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
        >
          {inviteMutation.isPending ? 'Sending…' : 'Invite user'}
        </button>
        {inviteMutation.isError ? <p role="alert" className="text-sm text-red-700 sm:col-span-2 lg:col-span-4">{inviteMutation.error.message}</p> : null}
        {inviteMutation.isSuccess ? <p role="status" className="text-sm text-emerald-700 sm:col-span-2 lg:col-span-4">Invitation sent. The account will appear after the user accepts it.</p> : null}
      </form>

      <div className="flex flex-col gap-3 rounded-xl border border-slate-200 bg-white p-4 sm:flex-row">
        <label className="relative flex-1">
          <span className="sr-only">Search users</span>
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input value={q} onChange={(event) => { setPage(1); setQ(event.target.value); }} placeholder="Search name or email" className="h-9 w-full rounded-lg border border-slate-300 pl-9 pr-3 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100" />
        </label>
        <select aria-label="Filter by role" value={role} onChange={(event) => { setPage(1); setRole(event.target.value); }} className="h-9 rounded-lg border border-slate-300 px-3 text-sm">
          <option value="">All roles</option><option value="student">Student</option><option value="teacher">Teacher</option><option value="admin">Admin</option>
        </select>
        <select aria-label="Filter by status" value={active} onChange={(event) => { setPage(1); setActive(event.target.value); }} className="h-9 rounded-lg border border-slate-300 px-3 text-sm">
          <option value="">All statuses</option><option value="true">Active</option><option value="false">Inactive</option>
        </select>
      </div>

      {query.isPending ? <LoadingState label="Loading users…" /> : query.isError ? (
        <ErrorState message={query.error.message} onRetry={() => void query.refetch()} />
      ) : users.length ? (
        <>
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
            <div className="overflow-x-auto">
              <table className="w-full text-left">
                <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-500"><tr><th className="px-4 py-3">User</th><th className="px-4 py-3">Role</th><th className="px-4 py-3">Status</th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {users.map((user) => (
                    <tr key={String(user.id)}>
                      <td className="px-4 py-3"><p className="text-sm font-semibold text-slate-800">{user.full_name || 'Unnamed user'}</p><p className="text-xs text-slate-500">{user.email}</p></td>
                      <td className="px-4 py-3"><select aria-label={`Role for ${user.email}`} value={user.role} disabled={updateMutation.isPending} onChange={(event) => updateMutation.mutate({ id: user.id, payload: { role: event.target.value as AdminPortalUser['role'] } })} className="rounded-md border border-slate-300 px-2 py-1.5 text-sm"><option value="student">Student</option><option value="teacher">Teacher</option><option value="admin">Admin</option></select></td>
                      <td className="px-4 py-3"><button type="button" disabled={updateMutation.isPending} onClick={() => updateMutation.mutate({ id: user.id, payload: { is_active: !user.is_active } })} className={user.is_active ? 'rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700' : 'rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-600'}>{user.is_active ? 'Active' : 'Inactive'}</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          <div className="flex items-center justify-between text-sm text-slate-600"><span>{total} user{total === 1 ? '' : 's'}</span><div className="flex gap-2"><button type="button" disabled={page === 1} onClick={() => setPage((value) => value - 1)} className="rounded-md border border-slate-300 px-3 py-1.5 disabled:opacity-40">Previous</button><span className="px-2 py-1.5">Page {page} of {Math.max(1, pages)}</span><button type="button" disabled={page >= pages} onClick={() => setPage((value) => value + 1)} className="rounded-md border border-slate-300 px-3 py-1.5 disabled:opacity-40">Next</button></div></div>
        </>
      ) : <EmptyState title="No users found" description="Try changing the search or filters." />}
      {updateMutation.isError ? <p role="alert" className="text-sm text-red-700">{updateMutation.error.message}</p> : null}
    </div>
  );
}
