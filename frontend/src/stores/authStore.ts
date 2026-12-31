import { create } from 'zustand';
import type { User } from '@/types';

interface AuthState {
  accessToken: string | null;
  user: User | null;
  isInitialized: boolean;
  setSession: (accessToken: string | null, user?: User | null) => void;
  setUser: (user: User | null) => void;
  setInitialized: (value: boolean) => void;
  clearSession: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  accessToken: null,
  user: null,
  isInitialized: false,
  setSession: (accessToken, user) => {
    if (typeof window !== 'undefined') {
      if (accessToken) window.sessionStorage.setItem('g2aa.access_token', accessToken);
      else window.sessionStorage.removeItem('g2aa.access_token');
    }
    set((state) => ({
      accessToken,
      user: user === undefined ? state.user : user,
    }));
  },
  setUser: (user) => {
    set({ user });
  },
  setInitialized: (value) => {
    set({ isInitialized: value });
  },
  clearSession: () => {
    if (typeof window !== 'undefined') window.sessionStorage.removeItem('g2aa.access_token');
    set({ accessToken: null, user: null });
  },
}));

export const selectIsAuthenticated = (state: AuthState): boolean => state.accessToken !== null;
