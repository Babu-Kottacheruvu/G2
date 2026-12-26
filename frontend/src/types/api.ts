export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
  };
  request_id?: string | null;
}

export interface ApiSuccessBody<T> {
  data: T;
  message?: string;
  request_id?: string | null;
}

export type UserRole = 'student' | 'teacher' | 'admin';

export interface User {
  id: number;
  supabase_uid: string;
  email: string;
  full_name: string | null;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface HealthStatus {
  status: 'ok' | 'degraded';
  app: string;
  version: string;
  environment: string;
  checks: Record<string, string>;
}
