import { apiClient } from '@/services';
import type {
  SchedulePlan,
  SchedulePreviewPayload,
  StudentCalendar,
  TeacherPersona,
  TeacherPersonaPayload,
} from '../types';

export const schedulingService = {
  listTeachers: async (): Promise<TeacherPersona[]> => {
    const response = await apiClient.get<{ teachers: TeacherPersona[] }>('/admin/teachers');
    return response.teachers;
  },

  createTeacher: (
    payload: TeacherPersonaPayload & { subject_id: string },
  ): Promise<TeacherPersona> => apiClient.post<TeacherPersona>('/admin/teachers', payload),

  updateTeacher: (
    id: string,
    payload: TeacherPersonaPayload & { subject_id: string; is_active: boolean },
  ): Promise<TeacherPersona> =>
    apiClient.put<TeacherPersona>(`/admin/teachers/${encodeURIComponent(id)}`, payload),

  previewSchedule: (payload: SchedulePreviewPayload): Promise<SchedulePlan> =>
    apiClient.post<SchedulePlan>('/admin/scheduling/preview', payload),

  getPlan: (id: string): Promise<SchedulePlan> =>
    apiClient.get<SchedulePlan>(`/admin/scheduling/plans/${encodeURIComponent(id)}`),

  recalculatePlan: (id: string): Promise<SchedulePlan> =>
    apiClient.post<SchedulePlan>(`/admin/scheduling/plans/${encodeURIComponent(id)}/recalculate`),

  publishPlan: (id: string): Promise<SchedulePlan> =>
    apiClient.post<SchedulePlan>(`/admin/scheduling/plans/${encodeURIComponent(id)}/publish`),

  updateDependencies: (
    versionId: string,
    topicId: string,
    dependsOnTopicIds: string[],
  ): Promise<{ topic_id: string; depends_on_topic_ids: string[] }> =>
    apiClient.put<{ topic_id: string; depends_on_topic_ids: string[] }>(
      `/admin/scheduling/versions/${encodeURIComponent(versionId)}/topics/${encodeURIComponent(topicId)}/dependencies`,
      { depends_on_topic_ids: dependsOnTopicIds },
    ),

  getCalendar: (
    startDate: string,
    endDate: string,
    learningPath = 'group2',
    cohort = 'default',
  ): Promise<StudentCalendar> =>
    apiClient.get<StudentCalendar>('/scheduling/me/calendar', {
      params: {
        start_date: startDate,
        end_date: endDate,
        learning_path: learningPath,
        cohort,
      },
    }),

  updateCompletion: (
    entryId: string,
    completed: boolean,
  ): Promise<{ id: string; status: string }> =>
    apiClient.put<{ id: string; status: string }>(
      `/scheduling/me/calendar/${encodeURIComponent(entryId)}/completion`,
      { completed },
    ),
};
