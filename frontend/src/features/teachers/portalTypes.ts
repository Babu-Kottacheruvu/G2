export interface TeacherPortalDashboard {
  teacher_name?: string;
  workload?: Record<string, string | number | null>;
  metrics?: Record<string, string | number | null>;
  assignments?: Array<Record<string, unknown>>;
  upcoming_classes?: Array<Record<string, unknown>>;
  recent_lessons?: Array<Record<string, unknown>>;
  [key: string]: unknown;
}

export interface TeacherAssignment {
  id: string | number;
  subject_name?: string;
  topic_name?: string;
  title?: string;
  status?: string;
  due_at?: string;
  subject_id?: string;
  role?: string;
  academic_year?: string;
  cohort?: string;
  starts_on?: string | null;
  ends_on?: string | null;
  is_active?: boolean;
  [key: string]: unknown;
}
