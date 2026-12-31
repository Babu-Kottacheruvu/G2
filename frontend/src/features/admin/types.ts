export interface AdminPortalMetric {
  label: string;
  value: string | number;
}

export interface AdminPortalDashboard {
  statistics?: Record<string, string | number | null>;
  metrics?: Record<string, string | number | null>;
  recent_activity?: Array<Record<string, unknown>>;
  review_queues?: Record<string, Array<Record<string, unknown>>>;
  content_status?: Record<string, Record<string, number>>;
  [key: string]: unknown;
}

export interface AdminPortalUser {
  id: string | number;
  email: string;
  full_name: string | null;
  role: 'student' | 'teacher' | 'admin';
  is_active: boolean;
  created_at?: string;
  [key: string]: unknown;
}

export interface AdminPortalUsersResponse {
  users?: AdminPortalUser[];
  items?: AdminPortalUser[];
  total?: number;
  page?: number;
  page_size?: number;
  pagination?: {
    page: number;
    page_size: number;
    total: number;
    pages: number;
  };
  [key: string]: unknown;
}

export interface AdminRole {
  id: string | number;
  name: string;
  editable?: boolean;
  permissions: {
    can_approve_content: boolean;
    can_publish_content: boolean;
    can_manage_users: boolean;
    can_manage_syllabus: boolean;
    can_review_ai_lessons: boolean;
  };
  [key: string]: unknown;
}

export interface AdminAuditLog {
  id: string | number;
  action: string;
  created_at?: string;
  occurred_at?: string;
  actor_email?: string;
  actor_name?: string;
  target_type?: string;
  target_id?: string | number;
  actor_id?: string | null;
  entity_type?: string | null;
  entity_id?: string | null;
  old_values?: Record<string, unknown> | null;
  new_values?: Record<string, unknown> | null;
  details?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface AdminAuditLogsResponse {
  logs?: AdminAuditLog[];
  items?: AdminAuditLog[];
  total?: number;
  page?: number;
  page_size?: number;
  pagination?: {
    page: number;
    page_size: number;
    total: number;
    pages: number;
  };
  [key: string]: unknown;
}
