import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { currentAffairsService } from '../api/currentAffairsService';
import type { CurrentAffairEntry } from '../types';
import { StudentCurrentAffairsPage } from './StudentCurrentAffairsPage';

vi.mock('../api/currentAffairsService', () => ({
  currentAffairsService: {
    list: vi.fn(),
    get: vi.fn(),
    bookmarks: vi.fn(),
    saveBookmark: vi.fn(),
    submitQuiz: vi.fn(),
  },
}));

const article: CurrentAffairEntry = {
  id: 'article-1',
  title: 'Civic policy',
  title_te: 'పౌర విధానం',
  summary: 'A policy summary with enough detail.',
  summary_te: 'వివరాలతో కూడిన విధాన సారాంశం.',
  content: 'The detailed article content.',
  content_te: 'వివరణాత్మక వ్యాసం.',
  published_on: '2026-12-30',
  category: 'andhra_pradesh',
  appsc_relevance: 'Relevant to state governance and policy.',
  subject_id: null,
  topic_id: null,
  source_published_on: '2026-12-30',
  sources: [],
  workflow_state: 'PUBLISHED',
  questions: [
    {
      id: 'question-1',
      question: 'Which option is correct for question one?',
      question_te: 'మొదటి ప్రశ్నకు సరైన ఎంపిక ఏది?',
      options: { A: 'First A', B: 'First B', C: 'First C', D: 'First D' },
    },
    {
      id: 'question-2',
      question: 'Which option is correct for question two?',
      question_te: 'రెండవ ప్రశ్నకు సరైన ఎంపిక ఏది?',
      options: { A: 'Second A', B: 'Second B', C: 'Second C', D: 'Second D' },
    },
  ],
};

describe('StudentCurrentAffairsPage quiz submission', () => {
  afterEach(() => {
    vi.clearAllMocks();
  });

  it('requires an answer for every question before enabling submission', async () => {
    vi.mocked(currentAffairsService.list).mockResolvedValue({
      items: [article],
      page: 1,
      page_size: 20,
      total: 1,
    });
    vi.mocked(currentAffairsService.get).mockResolvedValue(article);

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <StudentCurrentAffairsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    fireEvent.click(await screen.findByText('Civic policy'));
    const submit = await screen.findByRole('button', { name: 'Submit answers' });
    const choices = screen.getAllByRole('radio');
    expect(choices).toHaveLength(8);
    const firstChoice = choices[0];
    const secondQuestionFirstChoice = choices[4];
    if (!firstChoice || !secondQuestionFirstChoice) {
      throw new Error('Expected choices for both practice questions');
    }
    expect(submit).toBeDisabled();

    fireEvent.click(firstChoice);
    expect(submit).toBeDisabled();

    fireEvent.click(secondQuestionFirstChoice);
    expect(submit).toBeEnabled();
  });
});
