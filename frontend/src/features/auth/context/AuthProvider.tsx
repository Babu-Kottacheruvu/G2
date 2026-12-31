import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useAuthStore } from '@/stores/authStore';
import { authService } from '@/features/auth/api/authService';
import { AuthContext } from '@/features/auth/hooks/useAuthContext';
import { normalizeError } from '@/utils/errors';
import { offlineStore } from '@/pwa/offlineStore';

function tokenSubject(token: string): string | null {
  try {
    const encoded = token.split('.')[1];
    if (!encoded) return null;
    const normalized = encoded.replace(/-/g, '+').replace(/_/g, '/');
    const payload = JSON.parse(atob(normalized)) as { sub?: unknown; exp?: unknown };
    if (typeof payload.sub !== 'string' || typeof payload.exp !== 'number') return null;
    if (payload.exp * 1000 <= Date.now()) return null;
    return payload.sub;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const setSession = useAuthStore((s) => s.setSession);
  const setUser = useAuthStore((s) => s.setUser);
  const clearSession = useAuthStore((s) => s.clearSession);
  const setInitialized = useAuthStore((s) => s.setInitialized);
  const [isReady, setIsReady] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const previousUserId = useRef<string | null>(null);

  useEffect(() => {
    let mounted = true;
    const token = window.sessionStorage.getItem('g2aa.access_token');

    async function syncUser(accessToken: string | null) {
      if (!accessToken) {
        clearSession();
        previousUserId.current = null;
        queryClient.clear();
        return;
      }

      setSession(accessToken);
      try {
        const user = await authService.getCurrentUser();
        if (!mounted) return;
        if (previousUserId.current && previousUserId.current !== String(user.id)) {
          queryClient.clear();
        }
        previousUserId.current = String(user.id);
        setUser(user);
        setAuthError(null);
        void offlineStore.saveUserSnapshot(user).catch((error: unknown) => {
          if (mounted) {
            setAuthError(
              error instanceof Error
                ? `Offline profile could not be saved: ${error.message}`
                : 'Offline profile could not be saved.',
            );
          }
        });
      } catch (err) {
        if (!mounted) return;
        const normalized = normalizeError(err);
        const subject = tokenSubject(accessToken);
        if (normalized.status === null && subject) {
          try {
            const cachedUser = await offlineStore.getUserSnapshot(subject);
            if (cachedUser?.is_active) {
              previousUserId.current = String(cachedUser.id);
              setUser(cachedUser);
              setAuthError(null);
              return;
            }
          } catch (storageError) {
            setAuthError(
              storageError instanceof Error
                ? `Offline profile unavailable: ${storageError.message}`
                : 'Offline profile unavailable.',
            );
          }
        }
        setAuthError(normalized.message);
        clearSession();
        previousUserId.current = null;
        queryClient.clear();
      }
    }

    void syncUser(token).finally(() => {
      if (mounted) {
        setInitialized(true);
        setIsReady(true);
      }
    });

    const reconnect = () => {
      const currentToken = useAuthStore.getState().accessToken;
      if (currentToken) void syncUser(currentToken);
    };
    window.addEventListener('online', reconnect);

    return () => {
      mounted = false;
      window.removeEventListener('online', reconnect);
    };
  }, [clearSession, queryClient, setInitialized, setSession, setUser]);

  const value = useMemo(() => ({ isConfigured: true, isReady, authError }), [isReady, authError]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
