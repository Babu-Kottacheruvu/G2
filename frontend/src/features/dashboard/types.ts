export interface DashboardClass {
  id: string;
  title: string;
  activity_type: string;
  topic_id: string | null;
  subject_id: string | null;
  scheduled_date: string;
  start_time: string | null;
  duration_minutes: number | null;
  status: string;
  completed_at: string | null;
}

export interface DashboardSubject {
  subject_id: string;
  subject_title: string;
  topic_count: number;
  completed_topics: number;
  pending_topics: number;
  coverage_percent: number;
}

export interface RevisionTask {
  id: string;
  topic_id: string;
  topic_title: string;
  review_number: number;
  interval_days: number;
  due_at: string;
  started_at: string | null;
  priority: 'low' | 'medium' | 'high';
  priority_score: number;
  last_accuracy: number | null;
  reason: string;
  status: 'pending' | 'in_progress';
}

export interface LearningActivity {
  date: string;
  lessons_completed: number;
  assessments_completed: number;
  revision_reviews: number;
  study_time_seconds: number;
}

export interface WeakArea {
  topic_id?: string;
  topic_title?: string;
  subject_id?: string;
  subject_title?: string;
  total: number;
  correct: number;
  incorrect: number;
  accuracy: number;
  assessment_count: number;
  repeated_incorrect_answers: number;
  weak_status: 'weak' | 'steady' | 'insufficient_data';
  evidence_confidence: number;
}

export interface QuizResultSummary {
  attempt_id: string;
  assessment_title: string;
  kind: string | null;
  submitted_at: string | null;
  score: number;
  maximum_score: number;
  accuracy: number;
  correct_count: number;
  incorrect_count: number;
}

export interface StudentDashboard {
  student_name: string | null;
  exam: { date: string | null; days_remaining: number | null };
  metrics: {
    completed_topics: number;
    pending_topics: number;
    syllabus_topic_count: number;
    syllabus_coverage_percent: number;
    assessment_count: number;
    average_quiz_score_percent: number | null;
    correct_answers: number;
    incorrect_answers: number;
    unanswered_questions: number;
    answered_questions: number;
    average_mock_score_percent: number | null;
    study_time_seconds: number;
    learning_streak_days: number;
  };
  subjects: DashboardSubject[];
  weekly_activity: LearningActivity[];
  today_classes: DashboardClass[];
  upcoming_classes: DashboardClass[];
  continue_learning: DashboardClass | null;
  recent_quiz_results: QuizResultSummary[];
  weak_areas: WeakArea[];
  revision_tasks: RevisionTask[];
  achievements: { id: string; title: string }[];
}

export interface LearningAnalytics {
  metrics: StudentDashboard['metrics'];
  subjects: DashboardSubject[];
  topic_performance: WeakArea[];
  subject_performance: WeakArea[];
  weak_areas: WeakArea[];
  insufficient_evidence: WeakArea[];
  improvement_over_time: QuizResultSummary[];
  weekly_activity: LearningActivity[];
  mock_performance: (QuizResultSummary & { score_percent: number })[];
  revision_history: {
    id: string;
    topic_id: string;
    topic_title: string;
    review_number: number;
    accuracy: number | null;
    duration_seconds: number;
    reviewed_at: string;
  }[];
  weak_area_thresholds: {
    minimum_answered_questions: number;
    minimum_assessments: number;
    minimum_evidence_confidence: number;
    weak_accuracy_threshold: number;
  };
}
