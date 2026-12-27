import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { isSupabaseConfigured } from '@/lib/env';
import { useAuthStore } from '@/stores/authStore';
import { authService } from '@/features/auth/api/authService';
import { supabaseAuth } from '@/features/auth/api/supabaseAuth';
import { AuthContext } from '@/features/auth/hooks/useAuthContext';
import { normalizeError } from '@/utils/errors';

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const setSession = useAuthStore((s) => s.setSession);
  const setUser = useAuthStore((s) => s.setUser);
  const clearSession = useAuthStore((s) => s.clearSession);
  const setInitialized = useAuthStore((s) => s.setInitialized);
  const [isReady, setIsReady] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;

    async function syncUser(accessToken: string | null) {
      if (!accessToken) {
        clearSession();
        queryClient.removeQueries({ queryKey: ['auth'] });
        return;
      }
      setSession(accessToken);
      try {
        const user = await authService.getCurrentUser();
        if (!mounted) return;
        setUser(user);
        setAuthError(null);
      } catch (err) {
        if (!mounted) return;
        const normalized = normalizeError(err);
        setAuthError(normalized.message);
        clearSession();
        queryClient.removeQueries({ queryKey: ['auth'] });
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
        await syncUser(session?.access_token ?? null);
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
        await syncUser(session?.access_token ?? null);
      });

      return () => {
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
