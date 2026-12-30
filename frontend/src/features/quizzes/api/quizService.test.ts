import { describe, expect, it, vi } from 'vitest';
import { apiClient } from '@/services';
import { quizService } from './quizService';

vi.mock('@/services', () => ({
  apiClient: {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
  },
}));

describe('quiz service routes', () => {
  it('uses the admin question-bank routes and passes verification filters', async () => {
    vi.mocked(apiClient.get).mockResolvedValue({ questions: [] });
    await quizService.listQuestions({
      verification_status: 'pending_review',
      syllabus_version_id: 'active-version',
      limit: 200,
    });

    expect(apiClient.get).toHaveBeenCalledWith('/admin/question-bank/questions', {
      params: {
        verification_status: 'pending_review',
        syllabus_version_id: 'active-version',
        limit: 200,
      },
    });
  });

  it('sends the stable idempotency key and attempt-item answer IDs to the backend', async () => {
    vi.mocked(apiClient.post).mockResolvedValue({ id: 'attempt-1' });
    vi.mocked(apiClient.put).mockResolvedValue({ id: 'attempt-1' });

    await quizService.startAttempt('assessment/one', 'start-key-12345678');
    await quizService.saveAnswers('attempt-1', [
      {
        question_id: 'attempt-item-1',
        selected_option_id: 'C',
        is_marked_for_review: true,
      },
    ]);

    expect(apiClient.post).toHaveBeenCalledWith('/assessments/assessment%2Fone/attempts', {
      idempotency_key: 'start-key-12345678',
    });
    expect(apiClient.put).toHaveBeenCalledWith('/assessments/attempts/attempt-1/answers', {
      answers: [
        {
          question_id: 'attempt-item-1',
          selected_option_id: 'C',
          is_marked_for_review: true,
        },
      ],
    });
  });

  it('passes the authored format to source-grounded question generation', async () => {
    vi.mocked(apiClient.post).mockResolvedValue({
      id: 'question-1',
      question_type: 'chronology',
    });

    const payload = {
      syllabus_version_id: 'syllabus-1',
      stage_node_id: null,
      paper_node_id: null,
      subject_node_id: 'subject-1',
      unit_node_id: 'unit-1',
      topic_node_id: 'topic-1',
      question_type: 'chronology' as const,
      difficulty: 'medium' as const,
      approved_reference_ids: ['reference-1'],
    };
    await quizService.generateQuestion(payload);

    expect(apiClient.post).toHaveBeenCalledWith('/admin/question-bank/questions/generate', payload);
  });
});
