import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { quizService } from '../api/quizService';
import type { Attempt } from '../types';
import { AssessmentAttemptPage } from './AssessmentAttemptPage';

vi.mock('../api/quizService', () => ({
  quizService: {
    getAttempt: vi.fn(),
    saveAnswers: vi.fn(),
    submitAttempt: vi.fn(),
  },
}));

function inProgressAttempt(): Attempt {
  const serverNow = new Date().toISOString();
  return {
    id: 'attempt-1',
    assessment: {
      assessment_id: 'assessment-1',
      kind: 'topic',
      title: 'Indian Polity practice',
      title_te: 'భారత రాజ్యాంగ సాధన',
      syllabus_version_id: 'syllabus-1',
      question_count: 1,
      duration_minutes: 30,
      marks_per_question: '1',
      negative_marking_numerator: 0,
      negative_marking_denominator: 4,
      difficulty_distribution: { easy: 30, medium: 50, hard: 20 },
      question_types: ['chronology'],
    },
    attempt_number: 1,
    status: 'in_progress',
    started_at: serverNow,
    expires_at: new Date(Date.now() + 30 * 60_000).toISOString(),
    submitted_at: null,
    time_spent_seconds: 0,
    server_now: serverNow,
    questions: [
      {
        id: 'attempt-item-1',
        question_id: 'stable-question-1',
        position: 1,
        question_type: 'chronology',
        difficulty: 'easy',
        prompt_en: 'Which institution interprets the Constitution?',
        prompt_te: 'రాజ్యాంగాన్ని ఏ సంస్థ వ్యాఖ్యానిస్తుంది?',
        options: [
          { option_id: 'A', text_en: 'The Supreme Court', text_te: 'సుప్రీంకోర్టు' },
          { option_id: 'B', text_en: 'The Election Commission', text_te: 'ఎన్నికల సంఘం' },
          { option_id: 'C', text_en: 'The Finance Commission', text_te: 'ఆర్థిక సంఘం' },
          { option_id: 'D', text_en: 'The Cabinet Secretariat', text_te: 'కేబినెట్ సచివాలయం' },
        ],
        selected_option_id: null,
        is_marked_for_review: false,
      },
    ],
  };
}

describe('assessment attempt', () => {
  it('shows only question choices before submission and allows language switching', async () => {
    vi.mocked(quizService.getAttempt).mockResolvedValue(inProgressAttempt());
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });

    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/student/examinations/attempt-1']}>
          <Routes>
            <Route path="/student/examinations/:attemptId" element={<AssessmentAttemptPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(
      await screen.findByText('Which institution interprets the Constitution?'),
    ).toBeInTheDocument();
    expect(screen.getByText('The Supreme Court')).toBeInTheDocument();
    expect(screen.getByText('Chronology')).toBeInTheDocument();
    expect(screen.queryByText(/^Correct$/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/explanation/i)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /switch language to telugu/i }));
    expect(screen.getByText('రాజ్యాంగాన్ని ఏ సంస్థ వ్యాఖ్యానిస్తుంది?')).toBeInTheDocument();
  });

  it('renders topic and difficulty performance after submission', async () => {
    vi.mocked(quizService.getAttempt).mockResolvedValue({
      ...inProgressAttempt(),
      status: 'submitted',
      submitted_at: new Date().toISOString(),
      result: {
        score: 2,
        maximum_score: 3,
        correct_count: 2,
        incorrect_count: 1,
        unanswered_count: 0,
        negative_marks: 0.25,
        attempted_count: 3,
        accuracy: 67,
        topic_performance: [
          {
            topic_id: 'topic-1',
            topic_title: 'Constitutional framework',
            total: 3,
            correct: 2,
            accuracy: 67,
          },
        ],
        difficulty_performance: [{ difficulty: 'medium', total: 6, correct: 4, accuracy: 67 }],
        review: [],
      },
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });

    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/student/examinations/attempt-1']}>
          <Routes>
            <Route path="/student/examinations/:attemptId" element={<AssessmentAttemptPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    expect(await screen.findByRole('heading', { name: 'Topic performance' })).toBeInTheDocument();
    expect(screen.getByText('Constitutional framework')).toBeInTheDocument();
    expect(screen.getByText('2 / 3 correct · 67%')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Difficulty performance' })).toBeInTheDocument();
    expect(screen.getByText('Medium')).toBeInTheDocument();
    expect(screen.getByText('4 / 6 correct · 67%')).toBeInTheDocument();
  });

  it('stops autosave retries after failure and retries the intact local answers on demand', async () => {
    vi.mocked(quizService.getAttempt).mockResolvedValue(inProgressAttempt());
    let saveCount = 0;
    vi.mocked(quizService.saveAnswers).mockImplementation(() => {
      saveCount += 1;
      if (saveCount === 1) return Promise.reject(new Error('offline'));
      return Promise.resolve(inProgressAttempt());
    });
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    });

    render(
      <QueryClientProvider client={client}>
        <MemoryRouter initialEntries={['/student/examinations/attempt-1']}>
          <Routes>
            <Route path="/student/examinations/:attemptId" element={<AssessmentAttemptPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    const answer = await screen.findByRole('radio', { name: /the supreme court/i });
    fireEvent.click(answer);
    await screen.findByRole('button', { name: 'Retry saving responses' });
    expect(answer).toBeChecked();
    expect(quizService.saveAnswers).toHaveBeenCalledTimes(1);

    await act(async () => {
      await new Promise<void>((resolve) => {
        window.setTimeout(() => {
          resolve();
        }, 800);
      });
    });
    expect(quizService.saveAnswers).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole('button', { name: 'Retry saving responses' }));

    await waitFor(() => {
      expect(quizService.saveAnswers).toHaveBeenCalledTimes(2);
    });
    expect(screen.getByRole('radio', { name: /the supreme court/i })).toBeChecked();
  });
});
