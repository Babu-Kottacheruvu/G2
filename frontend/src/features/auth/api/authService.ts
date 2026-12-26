import { apiClient } from '@/services';
import type { User } from '@/types';

export const authService = {
  getCurrentUser: (): Promise<User> => apiClient.get<User>('/auth/me'),
};
