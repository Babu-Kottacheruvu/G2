import { apiClient } from '@/services';
import type {
  ClassroomLesson,
  ClassroomLanguage,
  ClassroomProgress,
  ClassroomQuizQuestion,
  ClassroomQuizResult,
  ClassroomSchedule,
} from '../types';

export const classroomService = {
  getSchedule: (): Promise<ClassroomSchedule> =>
    apiClient.get<ClassroomSchedule>('/lessons/classroom'),

  getLesson: (scheduleEntryId: string, language: ClassroomLanguage): Promise<ClassroomLesson> =>
    apiClient.get<ClassroomLesson>(
      `/lessons/classroom/${encodeURIComponent(scheduleEntryId)}?language=${language}`,
    ),

  saveProgress: (
    scheduleEntryId: string,
    progress: ClassroomProgress,
  ): Promise<ClassroomProgress> =>
    apiClient.put<ClassroomProgress>(
      `/lessons/classroom/${encodeURIComponent(scheduleEntryId)}/progress`,
      progress,
    ),

  completeLesson: (scheduleEntryId: string): Promise<{ quiz_unlocked: boolean }> =>
    apiClient.post<{ quiz_unlocked: boolean }>(
      `/lessons/classroom/${encodeURIComponent(scheduleEntryId)}/complete`,
      { confirmed: true },
    ),

  getQuiz: (scheduleEntryId: string): Promise<{ questions: ClassroomQuizQuestion[] }> =>
    apiClient.get<{ questions: ClassroomQuizQuestion[] }>(
      `/lessons/classroom/${encodeURIComponent(scheduleEntryId)}/quiz`,
    ),

  submitQuiz: (
    scheduleEntryId: string,
    answers: Record<string, 'A' | 'B' | 'C' | 'D'>,
  ): Promise<ClassroomQuizResult> =>
    apiClient.post<ClassroomQuizResult>(
      `/lessons/classroom/${encodeURIComponent(scheduleEntryId)}/quiz`,
      { answers },
    ),
};
