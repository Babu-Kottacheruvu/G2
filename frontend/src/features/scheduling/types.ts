export type TeachingDepth = 'foundational' | 'intermediate' | 'comprehensive' | 'exam-focused';

export interface TeacherPersona {
  id: string;
  subject_id: string;
  name: string;
  teaching_specialization: string;
  teaching_methodology: string;
  communication_style: string;
  language_capabilities: ('en' | 'te')[];
  teaching_depth: TeachingDepth;
  recommended_lesson_minutes: number;
  exam_preparation_expertise: string;
  is_active: boolean;
}

export interface TeacherPersonaPayload {
  subject_id?: string;
  name: string;
  teaching_specialization: string;
  teaching_methodology: string;
  communication_style: string;
  language_capabilities: ('en' | 'te')[];
  teaching_depth: TeachingDepth;
  recommended_lesson_minutes: number;
  exam_preparation_expertise: string;
  is_active?: boolean;
}

export interface ScheduleEntry {
  id?: string;
  schedule_plan_id?: string | null;
  activity_type: 'topic' | 'revision' | 'mock_test';
  title: string;
  topic_id: string | null;
  subject_id: string | null;
  subject_name?: string | null;
  scheduled_date: string;
  duration_minutes: number;
  teacher_persona_id: string | null;
  teacher_persona_name?: string | null;
  preparation_due_date: string | null;
  status?: string;
  completed_at?: string | null;
}

export interface ScheduleFeasibility {
  feasible: boolean;
  entries: ScheduleEntry[];
  conflicts: ScheduleConflict[];
  available_teaching_days: number;
  required_topic_count: number;
  scheduled_topic_count: number;
  unscheduled_topic_ids: string[];
  revision_dates: string[];
}

export interface ScheduleConflict {
  code: string;
  message: string;
  topic_ids?: string[];
  subject_ids?: string[];
  dates?: string[];
  required_days?: number;
  available_days?: number;
  required_topics?: number;
  available_teaching_days?: number;
  unscheduled_topic_ids?: string[];
}

export interface SchedulePlan {
  id: string;
  syllabus_version_id: string;
  exam_date: string;
  learning_start_date: string;
  learning_path: string;
  cohort: string;
  subject_priorities: Record<string, number>;
  topic_overrides: unknown[];
  conflicts: ScheduleConflict[];
  status: string;
  is_current: boolean;
  revision_of_id: string | null;
  entries: ScheduleEntry[];
  feasibility?: ScheduleFeasibility;
}

export interface StudentCalendar {
  schedule_id: string | null;
  syllabus_version_id?: string;
  exam_date?: string;
  entries: ScheduleEntry[];
  completed_topics: number;
  pending_topics: number;
  syllabus_coverage_percent: number;
}

export interface SchedulePreviewPayload {
  syllabus_version_id: string;
  exam_date: string;
  learning_start_date: string;
  learning_path: string;
  cohort: string;
  replaces_schedule_id?: string;
  subject_priorities?: Record<string, number>;
  topic_overrides?: TopicOverride[];
}

export type TopicComplexity = 'easy' | 'medium' | 'hard';

export interface TopicOverride {
  topic_id: string;
  duration_minutes?: number;
  complexity?: TopicComplexity;
  importance?: number;
}
