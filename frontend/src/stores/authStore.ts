import { create } from 'zustand';
import type { User } from '@/types';

const TOKEN_KEY = 'g2aa.access_token';

function readStoredToken(): string | null {
  try {
    return sessionStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

interface AuthState {
  accessToken: string | null;
  user: User | null;
  setSession: (accessToken: string, user?: User) => void;
  setUser: (user: User) => void;
  clearSession: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  accessToken: readStoredToken(),
  user: null,
  setSession: (accessToken, user) => {
    try {
      sessionStorage.setItem(TOKEN_KEY, accessToken);
    } catch {
      // Storage may be blocked (private browsing); keep token in memory only.
    }
    set((state) => ({ accessToken, user: user ?? state.user }));
  },
  setUser: (user) => {
    set({ user });
  },
  clearSession: () => {
    try {
      sessionStorage.removeItem(TOKEN_KEY);
    } catch {
      // Ignore storage errors.
    }
    set({ accessToken: null, user: null });
  },
}));

export const selectIsAuthenticated = (state: AuthState): boolean => state.accessToken !== null;
