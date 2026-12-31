import { apiClient } from '@/services';
import { useAuthStore } from '@/stores/authStore';
import type { User } from '@/types';

export interface AuthSession {
  access_token: string;
  token_type: 'Bearer';
  expires_in: number;
  user: User;
}

function persistToken(token: string | null): void {
  if (typeof window === 'undefined') return;
  if (token) window.sessionStorage.setItem('g2aa.access_token', token);
  else window.sessionStorage.removeItem('g2aa.access_token');
}

async function establishSession(request: Promise<AuthSession>): Promise<User> {
  const session = await request;
  persistToken(session.access_token);
  useAuthStore.getState().setSession(session.access_token, session.user);
  return session.user;
}

export const authService = {
  getCurrentUser: (): Promise<User> => apiClient.get<User>('/auth/me'),

  createGoogleChallenge: (): Promise<{ nonce: string }> =>
    apiClient.get<{ nonce: string }>('/auth/google/challenge'),

  login: (email: string, password: string): Promise<User> =>
    establishSession(apiClient.post<AuthSession>('/auth/login', { email, password })),

  googleLogin: (credential: string, nonce: string): Promise<User> =>
    establishSession(apiClient.post<AuthSession>('/auth/google', { credential, nonce })),

  register: (fullName: string, email: string, password: string) =>
    apiClient.post<{ verification_required: boolean }>('/auth/register', {
      full_name: fullName,
      email,
      password,
    }),

  verifyEmail: (token: string) =>
    apiClient.post<{ verified: boolean }>('/auth/verify-email', { token }),

  resendVerification: (email: string) =>
    apiClient.post<{ accepted: boolean }>('/auth/resend-verification', { email }),

  requestPasswordReset: (email: string) =>
    apiClient.post<{ accepted: boolean }>('/auth/forgot-password', { email }),

  resetPassword: (token: string, password: string) =>
    apiClient.post<{ password_reset: boolean }>('/auth/reset-password', { token, password }),

  persistAccessToken: (token: string | null) => {
    persistToken(token);
  },

  logout: async (): Promise<{ logged_out: boolean }> => {
    try {
      return await apiClient.post<{ logged_out: boolean }>('/auth/logout');
    } finally {
      persistToken(null);
    }
  },
};
