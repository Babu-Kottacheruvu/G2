import { apiClient } from '@/services';
import type { CurrentAffairEntry, CurrentAffairFilters } from '../types';

const STUDENT_BASE = '/current-affairs';
const ADMIN_BASE = '/admin/current-affairs';

export interface CurrentAffairPayload {
  title: string;
  title_te: string;
  published_on: string;
  category: string;
  summary: string;
  summary_te: string;
  content: string;
  content_te: string;
  appsc_relevance: string;
  source_published_on: string;
  sources: { publication_name: string; original_url: string; source_published_on: string }[];
  subject_id?: string | null;
  topic_id?: string | null;
  questions: Omit<NonNullable<CurrentAffairEntry['questions']>[number], 'id'>[];
}

export const currentAffairsService = {
  list: (filters: CurrentAffairFilters = {}) =>
    apiClient.get<{ items: CurrentAffairEntry[]; page: number; page_size: number; total: number }>(
      STUDENT_BASE,
      { params: filters },
    ),
  get: (id: string) => apiClient.get<CurrentAffairEntry>(`${STUDENT_BASE}/${id}`),
  bookmarks: () => apiClient.get<{ items: CurrentAffairEntry[] }>(`${STUDENT_BASE}/bookmarks`),
  saveBookmark: (id: string, saved: boolean) =>
    apiClient.put(`${STUDENT_BASE}/${id}/bookmark`, { saved }),
  submitQuiz: (id: string, answers: Record<string, 'A' | 'B' | 'C' | 'D'>) =>
    apiClient.post<{
      score: number;
      total: number;
      results: {
        question_id: string;
        selected_option_id: string | null;
        correct_option_id: string;
        is_correct: boolean;
        explanation_en: string;
        explanation_te: string;
      }[];
    }>(`${STUDENT_BASE}/${id}/quiz`, { answers }),
  listAdmin: (params: { q?: string; state?: string; category?: string } = {}) =>
    apiClient.get<{ entries: CurrentAffairEntry[] }>(ADMIN_BASE, { params }),
  syllabusOptions: () =>
    apiClient.get<{
      subjects: { id: string; title: string }[];
      topics: { id: string; title: string; subject_id: string | null }[];
    }>(`${ADMIN_BASE}/syllabus-options`),
  create: (payload: CurrentAffairPayload) =>
    apiClient.post<CurrentAffairEntry>(ADMIN_BASE, payload),
  update: (id: string, payload: CurrentAffairPayload) =>
    apiClient.put<CurrentAffairEntry>(`${ADMIN_BASE}/${id}`, payload),
  generate: (entry_id: string, source_material: string) =>
    apiClient.post<CurrentAffairEntry>(`${ADMIN_BASE}/generate`, { entry_id, source_material }),
  transition: (id: string, action: 'submit' | 'verify' | 'publish' | 'archive', comments?: string) =>
    apiClient.post<CurrentAffairEntry>(`${ADMIN_BASE}/${id}/${action}`, { comments }),
  history: (id: string) =>
    apiClient.get<{
      versions: {
        version: number;
        workflow_state: string;
        actor_id: string;
        action: string;
        comments: string | null;
        created_at: string;
      }[];
    }>(`${ADMIN_BASE}/${id}/history`),
};
