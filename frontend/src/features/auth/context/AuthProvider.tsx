import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { isSupabaseConfigured } from '@/lib/env';
import { useAuthStore } from '@/stores/authStore';
import { authService } from '@/features/auth/api/authService';
import { supabaseAuth } from '@/features/auth/api/supabaseAuth';
import { AuthContext } from '@/features/auth/hooks/useAuthContext';
import { normalizeError } from '@/utils/errors';
import { offlineStore } from '@/pwa/offlineStore';

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const setSession = useAuthStore((s) => s.setSession);
  const setUser = useAuthStore((s) => s.setUser);
  const clearSession = useAuthStore((s) => s.clearSession);
  const setInitialized = useAuthStore((s) => s.setInitialized);
  const [isReady, setIsReady] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const previousUserId = useRef<string | null>(null);
  const supabaseUserId = useRef<string | null>(null);

  useEffect(() => {
    let mounted = true;

    async function syncUser(accessToken: string | null, authUserId: string | null = null) {
      if (!accessToken) {
        clearSession();
        previousUserId.current = null;
        supabaseUserId.current = null;
        queryClient.clear();
        return;
      }
      supabaseUserId.current = authUserId;
      setSession(accessToken);
      try {
        const user = await authService.getCurrentUser();
        if (!mounted) return;
        if (previousUserId.current && previousUserId.current !== user.id) {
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
        if (normalized.status === null && authUserId) {
          try {
            const cachedUser = await offlineStore.getUserSnapshot(authUserId);
            if (cachedUser?.is_active) {
              if (previousUserId.current && previousUserId.current !== String(cachedUser.id)) {
                queryClient.clear();
              }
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
        // A disabled or revoked account must not keep restoring from Supabase storage.
        if (normalized.status === 403) {
          queueMicrotask(() => {
            void supabaseAuth.signOut().catch(() => undefined);
          });
        }
      }
    }

    async function init() {
      if (!isSupabaseConfigured) {
        if (mounted) {
          clearSession();
          setInitialized(true);
          setIsReady(true);
        }
        return undefined;
      }

      try {
        const session = await supabaseAuth.getSession();
        await syncUser(session?.access_token ?? null, session?.user.id ?? null);
      } catch (err) {
        if (!mounted) return undefined;
        setAuthError(normalizeError(err).message);
        clearSession();
      } finally {
        if (mounted) {
          setInitialized(true);
          setIsReady(true);
        }
      }

      const { data } = supabaseAuth.onAuthStateChange(async (_event, session) => {
        await syncUser(session?.access_token ?? null, session?.user.id ?? null);
      });
      const reconnect = () => {
        const accessToken = useAuthStore.getState().accessToken;
        if (accessToken && supabaseUserId.current) {
          void syncUser(accessToken, supabaseUserId.current);
        }
      };
      window.addEventListener('online', reconnect);

      return () => {
        window.removeEventListener('online', reconnect);
        data.subscription.unsubscribe();
      };
    }

    let cancelled = false;
    let unsubscribe: (() => void) | undefined;
    void init().then((cleanup) => {
      if (cancelled) {
        cleanup?.();
      } else {
        unsubscribe = cleanup;
      }
    });
    return () => {
      cancelled = true;
      mounted = false;
      unsubscribe?.();
    };
  }, [clearSession, queryClient, setInitialized, setSession, setUser]);

  const value = useMemo(
    () => ({ isConfigured: isSupabaseConfigured, isReady, authError }),
    [isReady, authError],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
