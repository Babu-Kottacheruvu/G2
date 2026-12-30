import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { apiClient } from '@/services';
import { classroomService } from '../api/classroomService';
import { ClassroomQuizQuestionView, ClassroomQuizResultView } from '../components/ClassroomQuiz';
import {
  canCompleteLesson,
  canConfirmCompletion,
  comparisonLanguages,
  countWords,
  formatQuizScore,
  getReadingPosition,
  getSectionScrollRatio,
  isEntryAvailable,
  preserveActiveSection,
  restoreSectionScrollTop,
  toggleSectionProgress,
} from '../utils';
import type { ClassroomQuizQuestion } from '../types';

vi.mock('@/services', () => ({
  apiClient: {
    get: vi.fn(),
    put: vi.fn(),
    post: vi.fn(),
  },
}));

const progress = {
  reviewed_section_keys: ['intro', 'laws'],
  completed_section_keys: ['intro', 'laws'],
  bookmarked: false,
  bookmarked_section_keys: [],
  important_section_keys: [],
  personal_notes: {},
};

describe('classroom helpers and API', () => {
  it('keeps locked and pending topics unavailable', () => {
    expect(isEntryAvailable({ is_locked: true, has_published_lesson: true })).toBe(false);
    expect(isEntryAvailable({ is_locked: false, has_published_lesson: false })).toBe(false);
    expect(isEntryAvailable({ is_locked: false, has_published_lesson: true })).toBe(true);
  });

  it('preserves the active section key across language changes', () => {
    const sections = [{ section_key: 'intro' }, { section_key: 'laws' }];
    expect(preserveActiveSection('laws', sections)).toBe('laws');
    expect(preserveActiveSection('missing', sections)).toBe('intro');
  });

  it('orders comparison columns from the selected language', () => {
    expect(comparisonLanguages('en')).toEqual(['en', 'te']);
    expect(comparisonLanguages('te')).toEqual(['te', 'en']);
  });

  it('measures reading position against the reader scroll container', () => {
    expect(getReadingPosition(1000, 2500, 500)).toBe(50);
    expect(getReadingPosition(0, 500, 500)).toBe(0);
  });

  it('maps the normalized position inside the active section across translations', () => {
    const ratio = getSectionScrollRatio(400, 280, 400);
    expect(ratio).toBeCloseTo(0.3);
    expect(restoreSectionScrollTop(250, 300, ratio)).toBeCloseTo(340);
  });

  it('estimates reading from lesson text word count', () => {
    expect(countWords('The syllabus covers history, law, and geography.')).toBe(7);
  });

  it('requires reviewed and completed declarations for every required section', () => {
    expect(canCompleteLesson(progress, ['intro', 'laws'])).toBe(true);
    expect(
      canCompleteLesson({ ...progress, completed_section_keys: ['intro'] }, ['intro', 'laws']),
    ).toBe(false);
  });

  it('blocks lesson confirmation while progress is saving or notes are unsaved', () => {
    expect(canConfirmCompletion(progress, ['intro', 'laws'], true, false)).toBe(false);
    expect(canConfirmCompletion(progress, ['intro', 'laws'], false, true)).toBe(false);
    expect(canConfirmCompletion(progress, ['intro', 'laws'], false, false)).toBe(true);
  });

  it('clears section completion when the learner unmarks reviewed', () => {
    const updated = toggleSectionProgress(progress, 'reviewed_section_keys', 'laws');
    expect(updated.reviewed_section_keys).not.toContain('laws');
    expect(updated.completed_section_keys).not.toContain('laws');
  });

  it('renders backend quiz option objects and submits their option IDs', () => {
    const question: ClassroomQuizQuestion = {
      id: '0',
      question: 'Which option is correct?',
      options: [
        { option_id: 'A', text: 'First answer' },
        { option_id: 'B', text: 'Second answer' },
        { option_id: 'C', text: 'Third answer' },
        { option_id: 'D', text: 'Fourth answer' },
      ],
    };
    const onAnswer = vi.fn();

    render(
      <ClassroomQuizQuestionView
        question={question}
        index={0}
        answer={undefined}
        onAnswer={onAnswer}
      />,
    );

    expect(screen.getByText('First answer')).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText('Second answer'));
    expect(onAnswer).toHaveBeenCalledWith('B');
  });

  it('renders raw score counts with their total instead of a percentage', () => {
    const result = {
      score: 2,
      total: 5,
      results: [
        { id: '0', is_correct: true, correct_option_id: 'A' as const, explanation: 'Well done.' },
      ],
    };
    render(<ClassroomQuizResultView result={result} />);

    expect(screen.getByText('Score: 2 of 5')).toBeInTheDocument();
    expect(formatQuizScore(result)).toBe('2 of 5');
  });

  it('uses the progress mutation and explicit completion endpoint', async () => {
    vi.mocked(apiClient.put).mockResolvedValue(progress);
    vi.mocked(apiClient.post).mockResolvedValue({ quiz_unlocked: true });

    await classroomService.saveProgress('entry-1', progress);
    await classroomService.completeLesson('entry-1');

    expect(apiClient.put).toHaveBeenCalledWith('/lessons/classroom/entry-1/progress', progress);
    expect(apiClient.post).toHaveBeenCalledWith('/lessons/classroom/entry-1/complete', {
      confirmed: true,
    });
  });

  it('does not fetch quiz until completion unlock is called', async () => {
    vi.mocked(apiClient.post).mockResolvedValue({ quiz_unlocked: false });
    vi.mocked(apiClient.get).mockResolvedValue({ questions: [] });

    await classroomService.completeLesson('entry-2');
    expect(apiClient.get).not.toHaveBeenCalled();
  });
});
