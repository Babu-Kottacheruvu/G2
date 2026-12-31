import { apiClient } from '@/services';
import type { TeacherPersona } from '@/features/scheduling/types';
import type {
  BilingualLessonContent,
  GeneratedLesson,
  LessonGenerationJob,
  LessonPreference,
  LessonReference,
} from '../types';

export interface GenerateLessonPayload {
  syllabus_version_id: string;
  topic_id: string;
  teacher_persona_id: string;
  language: LessonPreference;
  approved_reference_ids: string[];
  previous_lesson_context?: string;
}

export const lessonService = {
  listLessons: async (): Promise<GeneratedLesson[]> => {
    const response = await apiClient.get<{ lessons: GeneratedLesson[] }>('/admin/lessons');
    return response.lessons;
  },

  getLesson: (id: string): Promise<GeneratedLesson> =>
    apiClient.get<GeneratedLesson>(`/admin/lessons/${encodeURIComponent(id)}`),

  generate: (payload: GenerateLessonPayload): Promise<LessonGenerationJob> =>
    apiClient.post<LessonGenerationJob>('/admin/lessons/generations', payload),

  getGeneration: (id: string): Promise<LessonGenerationJob> =>
    apiClient.get<LessonGenerationJob>(`/admin/lessons/generations/${encodeURIComponent(id)}`),

  updateLesson: (
    id: string,
    content: BilingualLessonContent,
    reviewer_note: string,
  ): Promise<GeneratedLesson> =>
    apiClient.put<GeneratedLesson>(`/admin/lessons/${encodeURIComponent(id)}`, {
      content,
      reviewer_note,
    }),

  submitLesson: (id: string): Promise<GeneratedLesson> =>
    apiClient.post<GeneratedLesson>(`/admin/lessons/${encodeURIComponent(id)}/submit`),

  approveLesson: (id: string, reviewer_note: string): Promise<GeneratedLesson> =>
    apiClient.post<GeneratedLesson>(`/admin/lessons/${encodeURIComponent(id)}/approve`, {
      reviewer_note,
    }),

  rejectLesson: (id: string, reviewer_note: string): Promise<GeneratedLesson> =>
    apiClient.post<GeneratedLesson>(`/admin/lessons/${encodeURIComponent(id)}/reject`, {
      reviewer_note,
    }),

  publishLesson: (id: string): Promise<GeneratedLesson> =>
    apiClient.post<GeneratedLesson>(`/admin/lessons/${encodeURIComponent(id)}/publish`),

  listReferences: async (): Promise<LessonReference[]> => {
    const response = await apiClient.get<{ references: LessonReference[] }>(
      '/admin/lessons/references',
    );
    return response.references;
  },

  listTeacherPersonas: async (): Promise<TeacherPersona[]> => {
    const response = await apiClient.get<{ teachers: TeacherPersona[] }>(
      '/admin/lessons/teacher-personas',
    );
    return response.teachers;
  },

  createReference: (payload: {
    title: string;
    source_type: 'book' | 'government_doc' | 'website' | 'other';
    content: string;
    url?: string;
    pages?: Record<string, string>;
  }): Promise<LessonReference> =>
    apiClient.post<LessonReference>('/admin/lessons/references', payload),

  approveReference: (id: string): Promise<LessonReference> =>
    apiClient.post<LessonReference>(`/admin/lessons/references/${encodeURIComponent(id)}/approve`),
};
