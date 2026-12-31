import { apiClient } from '@/services';
import type { TeacherAssignment, TeacherPortalDashboard } from './portalTypes';

export const teacherPortalService = {
  getDashboard: () => apiClient.get<TeacherPortalDashboard>('/teacher/portal/dashboard'),
  listAssignments: () =>
    apiClient.get<{ assignments: TeacherAssignment[] } | TeacherAssignment[]>(
      '/teacher/portal/assignments',
    ),
};
