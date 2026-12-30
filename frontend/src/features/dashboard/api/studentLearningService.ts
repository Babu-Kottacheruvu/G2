import { apiClient } from '@/services';
import type { LearningAnalytics, RevisionTask, StudentDashboard } from '../types';

const BASE = '/learning';

export const studentLearningService = {
  getDashboard: (): Promise<StudentDashboard> =>
    apiClient.get<StudentDashboard>(`${BASE}/dashboard`),
  getAnalytics: (): Promise<LearningAnalytics> =>
    apiClient.get<LearningAnalytics>(`${BASE}/analytics`),
  syncRevision: (): Promise<{ created: number; tasks: RevisionTask[] }> =>
    apiClient.post<{ created: number; tasks: RevisionTask[] }>(`${BASE}/revision/sync`),
  listRevisionTasks: (startDate?: string, endDate?: string): Promise<{ tasks: RevisionTask[] }> =>
    apiClient.get<{ tasks: RevisionTask[] }>(`${BASE}/revision/tasks`, {
      params: {
        ...(startDate ? { start_date: startDate } : {}),
        ...(endDate ? { end_date: endDate } : {}),
      },
    }),
  startRevision: (taskId: string): Promise<{ id: string; status: string; started_at: string }> =>
    apiClient.post(`${BASE}/revision/tasks/${encodeURIComponent(taskId)}/start`),
  completeRevision: (
    taskId: string,
  ): Promise<{
    review: { id: string; topic_id: string; accuracy: number | null; duration_seconds: number };
    next_task: RevisionTask | null;
  }> => apiClient.post(`${BASE}/revision/tasks/${encodeURIComponent(taskId)}/complete`, {}),
  getRevisionHistory: () =>
    apiClient.get<{
      reviews: {
        id: string;
        topic_id: string;
        topic_title: string;
        review_number: number;
        accuracy: number | null;
        duration_seconds: number;
        reviewed_at: string;
      }[];
    }>(`${BASE}/revision/history`),
  getRevisionNotifications: () =>
    apiClient.get<{
      notifications: {
        id: string;
        task_id: string;
        title: string;
        body: string;
        scheduled_for: string;
        is_read: boolean;
      }[];
    }>(`${BASE}/revision/notifications`),
};
