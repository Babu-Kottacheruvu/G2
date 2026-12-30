import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { StudentDashboardPage } from './StudentDashboardPage';
import { studentLearningService } from '../api/studentLearningService';
import type { StudentDashboard } from '../types';

vi.mock('../api/studentLearningService', () => ({
  studentLearningService: {
    getDashboard: vi.fn(),
  },
}));

const dashboard: StudentDashboard = {
  student_name: 'Saved Student',
  exam: { date: '2027-06-15', days_remaining: 167 },
  metrics: {
    completed_topics: 2,
    pending_topics: 8,
    syllabus_topic_count: 10,
    syllabus_coverage_percent: 20,
    assessment_count: 1,
    average_quiz_score_percent: 72,
    correct_answers: 8,
    incorrect_answers: 3,
    unanswered_questions: 1,
    answered_questions: 11,
    average_mock_score_percent: null,
    study_time_seconds: 900,
    learning_streak_days: 2,
  },
  subjects: [],
  weekly_activity: Array.from({ length: 7 }, (_, index) => ({
    date: `2026-12-${String(index + 1).padStart(2, '0')}`,
    lessons_completed: 0,
    assessments_completed: 0,
    revision_reviews: 0,
    study_time_seconds: 0,
  })),
  today_classes: [],
  upcoming_classes: [],
  continue_learning: null,
  recent_quiz_results: [],
  weak_areas: [],
  revision_tasks: [],
  achievements: [],
};

function renderDashboard() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <StudentDashboardPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('StudentDashboardPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders metrics and recent activity from the dashboard API response', async () => {
    vi.mocked(studentLearningService.getDashboard).mockResolvedValue(dashboard);
    renderDashboard();

    expect(await screen.findByText('Welcome, Saved Student')).toBeInTheDocument();
    expect(screen.getByText('20%')).toBeInTheDocument();
    expect(screen.getByText('2 of 10 topics')).toBeInTheDocument();
    expect(screen.getByText('72%')).toBeInTheDocument();
    expect(screen.getByText('No learning activity recorded this week yet.')).toBeInTheDocument();
    expect(studentLearningService.getDashboard).toHaveBeenCalledOnce();
  });
});
