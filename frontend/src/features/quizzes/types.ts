export type OptionId = 'A' | 'B' | 'C' | 'D';
export type Difficulty = 'easy' | 'medium' | 'hard';
export type QuestionType =
  | 'single_choice'
  | 'match_the_following'
  | 'statement_based'
  | 'assertion_reason'
  | 'chronology'
  | 'data_calculation';
export type VerificationStatus = 'draft' | 'pending_review' | 'verified' | 'rejected';
export type AssessmentKind =
  'topic' | 'unit' | 'subject' | 'cumulative' | 'screening' | 'mains_paper_i' | 'mains_paper_ii';

export const QUESTION_TYPE_OPTIONS = [
  { value: 'single_choice', label: 'Single choice' },
  { value: 'match_the_following', label: 'Match the following' },
  { value: 'statement_based', label: 'Statement based' },
  { value: 'assertion_reason', label: 'Assertion–reason' },
  { value: 'chronology', label: 'Chronology' },
  { value: 'data_calculation', label: 'Data / calculation' },
] as const satisfies readonly { value: QuestionType; label: string }[];

export interface QuestionOption {
  option_id: OptionId;
  text_en: string;
  text_te: string;
}

export interface QuestionSource {
  title: string;
  reference_ids: string[];
  url: string | null;
  pages: number[];
  excerpt: string;
}

export interface QuestionDraft {
  syllabus_version_id: string;
  stage_node_id: string | null;
  paper_node_id: string | null;
  subject_node_id: string;
  unit_node_id: string;
  topic_node_id: string;
  question_type: QuestionType;
  difficulty: Difficulty;
  prompt_en: string;
  prompt_te: string;
  options: QuestionOption[];
  correct_option_id: OptionId;
  explanation_en: string;
  explanation_te: string;
  option_explanations_en: Record<OptionId, string>;
  option_explanations_te: Record<OptionId, string>;
  source_title: string;
  source_reference_ids: string[];
  source_url: string | null;
  source_pages: number[];
  source_excerpt: string;
}

export interface AdminQuestion extends QuestionDraft {
  id: string;
  version_id: string;
  version_number: number;
  prior_version_id: string | null;
  topic_title: string;
  explanations: {
    en: string;
    te: string;
    options_en: Record<OptionId, string>;
    options_te: Record<OptionId, string>;
  };
  source: QuestionSource;
  is_ai_generated: boolean;
  verification_status: VerificationStatus;
  reviewer_note: string | null;
  created_at: string;
  reviewed_at: string | null;
}

export interface Assessment {
  id: string;
  syllabus_version_id: string;
  kind: AssessmentKind;
  title: string;
  title_te: string;
  stage_node_id: string | null;
  paper_node_id: string | null;
  subject_node_id: string | null;
  unit_node_id: string | null;
  topic_node_id: string | null;
  question_count: number;
  question_bands: {
    minimum_topics: number;
    maximum_topics: number | null;
    question_count: number;
  }[];
  duration_minutes: number;
  marks_per_question: number;
  negative_marking_numerator: number;
  negative_marking_denominator: number;
  difficulty_distribution: Record<Difficulty, number>;
  question_types: QuestionType[];
  max_attempts: number;
  status: 'draft' | 'published' | 'archived';
  workflow_state?:
    | 'DRAFT'
    | 'GENERATING'
    | 'GENERATED'
    | 'UNDER_REVIEW'
    | 'NEEDS_REVISION'
    | 'APPROVED'
    | 'PUBLISHED'
    | 'ARCHIVED';
  created_by?: string;
  review_note?: string | null;
  published_at: string | null;
}

export interface AttemptQuestion {
  id: string;
  question_id: string;
  position: number;
  question_type: QuestionType;
  difficulty: Difficulty;
  topic?: {
    id: string;
    title: string;
    unit_id: string;
    unit_title: string;
    subject_id: string;
    subject_title: string;
  };
  prompt_en: string;
  prompt_te: string;
  options: QuestionOption[];
  selected_option_id: OptionId | null;
  is_marked_for_review: boolean;
}

export interface AttemptReviewQuestion {
  question_id: string;
  question_version_id: string;
  question_type: QuestionType;
  difficulty: Difficulty;
  topic: NonNullable<AttemptQuestion['topic']>;
  prompt_en: string;
  prompt_te: string;
  options: QuestionOption[];
  selected_option_id: OptionId | null;
  correct_option_id: OptionId;
  is_correct: boolean;
  marks_awarded: number;
  explanation_en: string;
  explanation_te: string;
  option_explanations_en: Record<OptionId, string>;
  option_explanations_te: Record<OptionId, string>;
  source: QuestionSource;
}

export interface AttemptResult {
  score: number;
  maximum_score: number;
  correct_count: number;
  incorrect_count: number;
  unanswered_count: number;
  negative_marks: number;
  attempted_count: number;
  accuracy: number;
  topic_performance: {
    topic_id: string;
    topic_title: string;
    total: number;
    correct: number;
    accuracy: number;
  }[];
  difficulty_performance: {
    difficulty: Difficulty;
    total: number;
    correct: number;
    accuracy: number;
  }[];
  review: AttemptReviewQuestion[];
}

export interface Attempt {
  id: string;
  assessment: {
    assessment_id: string;
    kind: AssessmentKind;
    title: string;
    title_te: string;
    syllabus_version_id: string;
    question_count: number;
    duration_minutes: number;
    marks_per_question: string;
    negative_marking_numerator: number;
    negative_marking_denominator: number;
    difficulty_distribution: Record<Difficulty, number>;
    question_types: QuestionType[];
  };
  attempt_number: number;
  status: 'in_progress' | 'submitted' | 'expired';
  started_at: string;
  expires_at: string;
  submitted_at: string | null;
  time_spent_seconds: number;
  server_now: string;
  questions?: AttemptQuestion[];
  result?: AttemptResult;
}

export type AttemptSummary = Omit<Attempt, 'questions'>;

export interface StudentAnalytics {
  attempt_count: number;
  topic_performance: {
    topic_id: string;
    topic_title: string;
    total: number;
    correct: number;
    accuracy: number;
  }[];
  subject_performance: {
    subject_id: string;
    subject_title: string;
    total: number;
    correct: number;
    accuracy: number;
  }[];
  frequent_mistakes: { question_id: string; incorrect_attempts: number }[];
  improvement_over_time: {
    attempt_id: string;
    assessment_title: string;
    submitted_at: string | null;
    score: number;
    maximum_score: number;
    accuracy: number;
  }[];
}

export interface AssessmentCreatePayload {
  syllabus_version_id: string;
  kind: AssessmentKind;
  title: string;
  title_te: string;
  stage_node_id: string | null;
  paper_node_id: string | null;
  subject_node_id: string | null;
  unit_node_id: string | null;
  topic_node_id: string | null;
  question_count: number;
  question_bands: {
    minimum_topics: number;
    maximum_topics: number | null;
    question_count: number;
  }[];
  duration_minutes: number;
  marks_per_question: number;
  negative_marking_numerator: number;
  negative_marking_denominator: number;
  difficulty_distribution: Record<Difficulty, number>;
  question_types: QuestionType[];
  max_attempts: number;
}
