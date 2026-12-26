import type { HealthStatus } from '@/types';
import { apiClient } from './apiClient';

export const healthService = {
  getHealth: (): Promise<HealthStatus> => apiClient.get<HealthStatus>('/health'),
  getLiveness: (): Promise<{ status: string }> => apiClient.get<{ status: string }>('/health/live'),
};
