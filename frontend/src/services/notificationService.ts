import { env } from '@/lib/env';
import type {
  ActiveSyllabusResponse,
  ApprovalResponse,
  ApprovalRequest,
  NotificationListResponse,
  NotificationPreview,
  OfficialNotification,
  SyllabusEditRequest,
} from '@/types';
import { apiClient, axiosInstance } from './apiClient';

const BASE = '/admin/notifications';
const EXTRACTION_TIMEOUT_MS = 180_000;

export interface ExtractionResponse {
  notification: OfficialNotification;
  run: {
    id: string;
    status: string;
    stage: string;
    progress_percent: number;
    pages_processed: number;
    error_message: string | null;
  };
}

export const notificationService = {
  list: (): Promise<NotificationListResponse> =>
    apiClient.get<NotificationListResponse>(BASE),

  upload: (file: File, revisionOfId?: string | null): Promise<OfficialNotification> => {
    const form = new FormData();
    form.append('file', file);
    if (revisionOfId) {
      form.append('revision_of_id', revisionOfId);
    }
    return apiClient.post<OfficialNotification>(`${BASE}/upload`, form);
  },

  extract: (notificationId: string): Promise<ExtractionResponse> =>
    apiClient.post<ExtractionResponse>(`${BASE}/${encodeURIComponent(notificationId)}/extract`, undefined, {
      timeout: EXTRACTION_TIMEOUT_MS,
    }),

  getPreview: (notificationId: string): Promise<NotificationPreview> =>
    apiClient.get<NotificationPreview>(`${BASE}/${encodeURIComponent(notificationId)}/preview`),

  getDocumentUrl: (notificationId: string): string =>
    `${env.VITE_API_BASE_URL.replace(/\/$/, '')}${BASE}/${encodeURIComponent(notificationId)}/document`,

  fetchDocumentBlob: async (notificationId: string): Promise<Blob> => {
    const response = await axiosInstance.get<Blob>(
      `${BASE}/${encodeURIComponent(notificationId)}/document`,
      { responseType: 'blob' },
    );
    return response.data;
  },

  saveSyllabus: (
    notificationId: string,
    payload: SyllabusEditRequest,
  ): Promise<NotificationPreview> =>
    apiClient.put<NotificationPreview>(
      `${BASE}/${encodeURIComponent(notificationId)}/syllabus`,
      payload,
    ),

  approve: (
    notificationId: string,
    payload: ApprovalRequest,
  ): Promise<ApprovalResponse> =>
    apiClient.post<ApprovalResponse>(
      `${BASE}/${encodeURIComponent(notificationId)}/approve`,
      payload,
    ),

  reject: (notificationId: string, reason: string): Promise<OfficialNotification> =>
    apiClient.post<OfficialNotification>(
      `${BASE}/${encodeURIComponent(notificationId)}/reject`,
      { reason },
    ),

  getActiveSyllabus: (): Promise<ActiveSyllabusResponse> =>
    apiClient.get<ActiveSyllabusResponse>('/syllabus/active'),
};
