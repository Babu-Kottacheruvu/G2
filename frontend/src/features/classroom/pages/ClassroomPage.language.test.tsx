import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ClassroomPage } from './ClassroomPage';
import { classroomService } from '../api/classroomService';
import { notificationService } from '@/services';
import type { ClassroomLesson, ClassroomSchedule } from '../types';
import type { ActiveSyllabusResponse } from '@/types';

vi.mock('../api/classroomService', () => ({
  classroomService: {
    getSchedule: vi.fn(),
    getLesson: vi.fn(),
    saveProgress: vi.fn(),
    completeLesson: vi.fn(),
    getQuiz: vi.fn(),
    submitQuiz: vi.fn(),
  },
}));

vi.mock('@/services', () => ({
  notificationService: { getActiveSyllabus: vi.fn() },
}));

const schedule: ClassroomSchedule = {
  schedule_id: 'schedule-1',
  syllabus_version_id: 'syllabus-1',
  entries: [
    {
      id: 'entry-1',
      topic_id: 'topic-1',
      title: 'The Indian Constitution',
      subject_id: 'subject-1',
      subject_title: 'Indian Polity',
      scheduled_date: '2026-12-28',
      duration_minutes: 45,
      is_locked: false,
      has_published_lesson: true,
      is_completed: false,
      lesson_id: 'lesson-1',
    },
  ],
};

const activeSyllabus: ActiveSyllabusResponse = {
  version: null,
  hierarchy: [],
  negative_marking_rules: [],
  published_at: null,
};

function makeLesson(language: 'en' | 'te', content: string): ClassroomLesson {
  return {
    schedule_entry_id: 'entry-1',
    syllabus_version_id: 'syllabus-1',
    scheduled_date: '2026-12-28',
    duration_minutes: 45,
    topic: {
      id: 'topic-1',
      title: 'The Indian Constitution',
      official_wording: 'Constitutional development.',
      source_pages: [12],
    },
    subject: { id: 'subject-1', title: 'Indian Polity' },
    teacher: null,
    lesson: {
      id: `lesson-${language}`,
      version_number: 1,
      content: {
        language,
        title: language === 'en' ? 'Constitution overview' : 'రాజ్యాంగ పరిచయం',
        summary: language === 'en' ? 'English lesson summary.' : 'తెలుగు పాఠం సారాంశం.',
        sections: [
          {
            section_key: 'context',
            title: language === 'en' ? 'Historical context' : 'చారిత్రక నేపథ్యం',
            content,
            covered_subtopic_ids: ['topic-1'],
            citations: [],
          },
        ],
        quiz_questions: [],
      },
      source_catalog: [],
    },
    progress: {
      reviewed_section_keys: [],
      completed_section_keys: [],
      bookmarked: false,
      bookmarked_section_keys: [],
      important_section_keys: [],
      personal_notes: {},
    },
    is_completed: false,
    required_section_keys: ['context'],
  };
}

describe('ClassroomPage language switching', () => {
  afterEach(() => {
    vi.clearAllMocks();
  });

  it('renders the requested language lesson after switching to Telugu', async () => {
    const english = makeLesson('en', 'The Constitution was adopted in 1949.');
    const telugu = makeLesson('te', 'రాజ్యాంగాన్ని 1949లో ఆమోదించారు.');
    vi.mocked(classroomService.getSchedule).mockResolvedValue(schedule);
    vi.mocked(classroomService.getLesson).mockImplementation((_entryId, language) =>
      Promise.resolve(language === 'te' ? telugu : english),
    );
    vi.mocked(notificationService.getActiveSyllabus).mockResolvedValue(activeSyllabus);

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={['/student/classroom?entryId=entry-1']}>
          <ClassroomPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByText('The Constitution was adopted in 1949.')).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: 'తెలుగు' }));

    expect(await screen.findByText('రాజ్యాంగాన్ని 1949లో ఆమోదించారు.')).toBeVisible();
    expect(classroomService.getLesson).toHaveBeenLastCalledWith('entry-1', 'te');
  });
});
