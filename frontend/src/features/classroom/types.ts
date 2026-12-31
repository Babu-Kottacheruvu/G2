export type ClassroomLanguage = 'en' | 'te';

export interface ClassroomScheduleEntry {
  id: string;
  topic_id: string;
  title: string;
  subject_id: string | null;
  subject_title: string | null;
  scheduled_date: string;
  duration_minutes: number | null;
  is_locked: boolean;
  has_published_lesson: boolean;
  is_completed: boolean;
  lesson_id: string | null;
}

export interface ClassroomSchedule {
  schedule_id: string | null;
  syllabus_version_id: string | null;
  entries: ClassroomScheduleEntry[];
  is_offline_snapshot?: boolean;
}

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

export interface QuizQuestionContent {
  id?: string;
  question: string;
  options: { option_id: 'A' | 'B' | 'C' | 'D'; text: string }[];
}

export interface ClassroomLessonContent {
  language: ClassroomLanguage;
  title: string;
  summary: string;
  sections: LessonSection[];
  quiz_questions: QuizQuestionContent[];
}

export interface ClassroomProgress {
  reviewed_section_keys: string[];
  completed_section_keys: string[];
  bookmarked: boolean;
  bookmarked_section_keys: string[];
  important_section_keys: string[];
  personal_notes: Record<string, string>;
}

export interface ClassroomLesson {
  schedule_entry_id: string;
  syllabus_version_id: string;
  scheduled_date: string;
  duration_minutes: number | null;
  topic: {
    id: string;
    title: string;
    official_wording: string;
    source_pages: number[];
  };
  subject: { id: string; title: string };
  teacher: { name: string; specialization: string; methodology: string } | null;
  lesson: {
    id: string;
    version_number: number;
    content: ClassroomLessonContent;
    source_catalog: {
      id: string;
      title: string;
      source_type: string;
      pages?: Record<string, string>;
      url?: string | null;
    }[];
  };
  progress: ClassroomProgress;
  is_completed: boolean;
  required_section_keys: string[];
}

export interface ClassroomQuizQuestion {
  id: string;
  question: string;
  options: { option_id: 'A' | 'B' | 'C' | 'D'; text: string }[];
}

export interface ClassroomQuizResult {
  score: number;
  total: number;
  results: {
    id: string;
    is_correct: boolean;
    correct_option_id: 'A' | 'B' | 'C' | 'D';
    explanation: string;
  }[];
}
