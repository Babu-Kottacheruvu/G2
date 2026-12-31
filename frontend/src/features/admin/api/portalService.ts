import { apiClient } from '@/services';
import type {
  AdminPortalDashboard,
  AdminPortalUsersResponse,
  AdminPortalUser,
  AdminRole,
  AdminAuditLogsResponse,
} from '../types';

export const portalService = {
  getAdminDashboard: () => apiClient.get<AdminPortalDashboard>('/admin/portal/dashboard'),

  listUsers: (params: { q?: string; role?: string; active?: string; page: number; page_size: number }) =>
    apiClient.get<AdminPortalUsersResponse>('/admin/portal/users', { params }),

  updateUser: (userId: string | number, payload: {
    role?: 'student' | 'teacher' | 'admin';
    is_active?: boolean;
    full_name?: string;
  }) => apiClient.patch<AdminPortalUser>(`/admin/portal/users/${encodeURIComponent(String(userId))}`, payload),

  inviteUser: (payload: { email: string; full_name: string; role: 'student' | 'teacher' }) =>
    apiClient.post<AdminPortalUser>('/admin/portal/users', payload),

  listRoles: () => apiClient.get<{ roles: AdminRole[] } | AdminRole[]>('/admin/portal/roles'),

  updateRolePermissions: (
    roleId: string | number,
    permissions: AdminRole['permissions'],
  ) => apiClient.put<AdminRole>(
    `/admin/portal/roles/${encodeURIComponent(String(roleId))}/permissions`,
    permissions,
  ),

  listAuditLogs: (params: { page: number; page_size: number; action?: string }) =>
    apiClient.get<AdminAuditLogsResponse>('/admin/portal/audit-logs', { params }),

  getSettings: () => apiClient.get<{ settings: Record<string, unknown> }>('/admin/portal/settings'),

  updateSettings: (settings: Record<string, unknown>) =>
    apiClient.put<{ settings: Record<string, unknown> }>('/admin/portal/settings', settings),
};
