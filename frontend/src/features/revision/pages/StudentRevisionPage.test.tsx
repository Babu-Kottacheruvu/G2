import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { StudentRevisionPage } from './StudentRevisionPage';
import { studentLearningService } from '@/features/dashboard/api/studentLearningService';
import type { RevisionTask } from '@/features/dashboard/types';

vi.mock('@/features/dashboard/api/studentLearningService', () => ({
  studentLearningService: {
    syncRevision: vi.fn(),
    listRevisionTasks: vi.fn(),
    getRevisionHistory: vi.fn(),
    getRevisionNotifications: vi.fn(),
    startRevision: vi.fn(),
    completeRevision: vi.fn(),
  },
}));

const task: RevisionTask = {
  id: 'revision-task-1',
  topic_id: 'topic-1',
  topic_title: 'Syllabus topic',
  review_number: 1,
  interval_days: 1,
  due_at: '2027-01-03T09:00:00+00:00',
  started_at: null,
  priority: 'medium',
  priority_score: 35,
  last_accuracy: null,
  reason: 'Scheduled spaced repetition',
  status: 'pending',
};

function renderRevisionPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <StudentRevisionPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('StudentRevisionPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(studentLearningService.syncRevision).mockResolvedValue({
      created: 0,
      tasks: [task],
    });
    vi.mocked(studentLearningService.listRevisionTasks).mockResolvedValue({ tasks: [task] });
    vi.mocked(studentLearningService.getRevisionHistory).mockResolvedValue({ reviews: [] });
    vi.mocked(studentLearningService.getRevisionNotifications).mockResolvedValue({
      notifications: [],
    });
    vi.mocked(studentLearningService.startRevision).mockResolvedValue({
      id: task.id,
      status: 'in_progress',
      started_at: new Date().toISOString(),
    });
    vi.mocked(studentLearningService.completeRevision).mockResolvedValue({
      review: {
        id: 'review-1',
        topic_id: task.topic_id,
        accuracy: null,
        duration_seconds: 12,
      },
      next_task: null,
    });
  });

  it('records a server-timed review only after starting it', async () => {
    renderRevisionPage();

    fireEvent.click(await screen.findByRole('button', { name: 'Start review' }));
    await waitFor(() => {
      expect(studentLearningService.startRevision).toHaveBeenCalled();
      expect(vi.mocked(studentLearningService.startRevision).mock.calls[0]?.[0]).toBe(task.id);
    });

    fireEvent.click(await screen.findByRole('button', { name: 'Mark reviewed' }));
    await waitFor(() => {
      expect(studentLearningService.completeRevision).toHaveBeenCalledWith(task.id);
    });
  });
});
