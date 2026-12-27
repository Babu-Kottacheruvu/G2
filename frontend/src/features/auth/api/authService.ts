import { apiClient } from '@/services';
import type { User } from '@/types';

export const authService = {
  getCurrentUser: (): Promise<User> => apiClient.get<User>('/auth/me'),
  logout: (): Promise<{ logged_out: boolean }> => apiClient.post<{ logged_out: boolean }>('/auth/logout'),
};
