export type SyllabusNodeType = 'stage' | 'paper' | 'subject' | 'unit' | 'topic' | 'subtopic';

export type NotificationStatus =
  | 'uploaded'
  | 'extracting'
  | 'extracted'
  | 'needs_review'
  | 'approved'
  | 'rejected';

export type WarningSeverity = 'info' | 'warning' | 'critical';

export interface SyllabusNode {
  id: string;
  parent_id: string | null;
  node_type: SyllabusNodeType;
  code: string;
  title: string;
  official_wording: string;
  source_pages: number[];
  source_excerpt: string;
  display_order: number;
  marks: number | null;
  duration_minutes: number | null;
  negative_marking: string | null;
  metadata: Record<string, unknown> | null;
  is_ambiguous: boolean;
  ambiguity_note: string | null;
}

export interface SyllabusTreeNode extends SyllabusNode {
  children: SyllabusTreeNode[];
}

export interface EditableSyllabusNode {
  id: string | null;
  parent_id: string | null;
  node_type: SyllabusNodeType;
  code: string;
  title: string;
  official_wording: string;
  source_pages: number[];
  source_excerpt: string;
  display_order: number;
  marks: number | null;
  duration_minutes: number | null;
  negative_marking: string | null;
  metadata: Record<string, unknown> | null;
  is_ambiguous: boolean;
  ambiguity_note: string | null;
}

export interface OfficialNotification {
  id: string;
  notification_number: string | null;
  notification_date: string | null;
  examination_name: string | null;
  exam_year: number | null;
  issuing_authority: string;
  title: string;
  original_filename: string;
  file_size_bytes: number;
  file_sha256: string;
  page_count: number;
  status: NotificationStatus;
  revision_of_id: string | null;
  rejection_reason: string | null;
  uploaded_by: string;
  reviewed_by: string | null;
  reviewed_at: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface ExtractionPage {
  page_number: number;
  extraction_method: string;
  is_readable: boolean;
  is_manually_transcribed: boolean;
  char_count: number;
  warnings: string[];
  text: string;
}

export interface ExtractionWarning {
  id: string;
  severity: WarningSeverity;
  code: string;
  message: string;
  page_numbers: number[];
  node_id: string | null;
  is_resolved: boolean;
  resolved_by: string | null;
}

export interface ExtractionRun {
  id: string;
  status: string;
  stage: string;
  progress_percent: number;
  classifier_model: string | null;
  pages_processed: number;
  error_message: string | null;
  summary: Record<string, unknown> | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface SyllabusVersion {
  id: string;
  version_code: string;
  notification_id: string;
  title: string;
  notification_number: string | null;
  notification_date: string | null;
  examination_name: string | null;
  exam_year: number | null;
  negative_marking_rules: unknown[];
  status: string;
  is_current: boolean;
  approved_by: string;
  approved_at: string | null;
  published_at: string | null;
}

export interface NotificationPreview {
  notification: OfficialNotification;
  document_url: string;
  pages: ExtractionPage[];
  nodes: SyllabusNode[];
  hierarchy: SyllabusTreeNode[];
  warnings: ExtractionWarning[];
  extraction_runs: ExtractionRun[];
  version_history: SyllabusVersion[];
}

export interface NotificationListResponse {
  notifications: OfficialNotification[];
  versions: SyllabusVersion[];
}

export interface SyllabusEditRequest {
  nodes: EditableSyllabusNode[];
  notification_number: string | null;
  notification_date: string | null;
  examination_name: string | null;
  exam_year: number | null;
  acknowledge_warning_ids: string[];
  manual_transcriptions?: { page_number: number; text: string }[];
}

export interface ApprovalRequest {
  verified: true;
  reviewer_note: string | null;
}

export interface ApprovalResponse {
  version: SyllabusVersion;
  notification: OfficialNotification;
  published_node_count: number;
}

export interface ActiveSyllabusResponse {
  version: SyllabusVersion | null;
  hierarchy: SyllabusTreeNode[];
  negative_marking_rules: unknown[];
  published_at: string | null;
}
