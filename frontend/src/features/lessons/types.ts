export type LessonLanguage = 'en' | 'te';
export type LessonPreference = LessonLanguage | 'both';
export type LessonStatus = 'pending_review' | 'approved' | 'published' | 'rejected' | 'archived';

export interface LessonCitation {
  reference_id: string;
  page_numbers: number[];
  note: string;
}

export interface LessonSection {
  section_key: string;
  title: string;
  content: string;
  covered_subtopic_ids: string[];
  citations: LessonCitation[];
}

export interface LessonQuizOption {
  option_id: 'A' | 'B' | 'C' | 'D';
  text: string;
}

export interface LessonQuizQuestion {
  question: string;
  options: LessonQuizOption[];
  correct_option_id: 'A' | 'B' | 'C' | 'D';
  explanation: string;
  covered_subtopic_ids: string[];
  citations: LessonCitation[];
}

export interface LessonLanguageContent {
  language: LessonLanguage;
  title: string;
  summary: string;
  sections: LessonSection[];
  quiz_questions: LessonQuizQuestion[];
}

export interface BilingualLessonContent {
  english: LessonLanguageContent;
  telugu: LessonLanguageContent;
}

export interface LessonTraceability {
  required_subtopic_ids: string[];
  covered_subtopic_ids: string[];
  missing_subtopic_ids: string[];
  invalid_citations: Record<string, unknown>[];
  findings: Record<string, unknown>[];
  score: number;
  publishable: boolean;
}

export interface GeneratedLesson {
  id: string;
  syllabus_version_id: string;
  topic_id: string;
  subject_id: string;
  teacher_persona_id: string | null;
  generation_job_id: string | null;
  version_number: number;
  content: BilingualLessonContent;
  traceability: LessonTraceability;
  source_catalog: {
    id: string;
    title: string;
    source_type: string;
    url?: string | null;
    pages?: Record<string, string>;
    content?: string;
    authors?: string | null;
  }[];
  status: LessonStatus;
  workflow_state:
    | 'DRAFT'
    | 'GENERATING'
    | 'GENERATED'
    | 'UNDER_REVIEW'
    | 'NEEDS_REVISION'
    | 'APPROVED'
    | 'PUBLISHED'
    | 'ARCHIVED';
  is_current: boolean;
  model_name: string;
  prompt_tokens: number;
  completion_tokens: number;
  estimated_cost_usd: number | null;
  review_note: string | null;
  approved_by: string | null;
  approved_at: string | null;
  published_at: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface LessonGenerationJob {
  id: string;
  status: 'queued' | 'running' | 'completed' | 'failed';
  generated_lesson_id: string | null;
  lesson?: GeneratedLesson | null;
  error_code: string | null;
  error_message: string | null;
  prompt_tokens: number;
  completion_tokens: number;
  estimated_cost_usd: number | null;
  attempt_count: number;
  cached: boolean;
}

export interface LessonReference {
  id: string;
  title: string;
  source_type: string;
  authors: string | null;
  url: string | null;
  pages: Record<string, string>;
  language_code: LessonLanguage | null;
  is_approved: boolean;
}
