import { createClient, type SupabaseClient } from '@supabase/supabase-js';
import { env, isSupabaseConfigured } from '@/lib/env';

let client: SupabaseClient | null = null;
const memoryStorage = new Map<string, string>();

// Session persistence for the tab lifetime only. Sensitive Supabase tokens are
// never written to localStorage; memory is used as a fallback if storage is blocked.
const tabStorage = {
  getItem(key: string): string | null {
    try {
      return sessionStorage.getItem(key) ?? memoryStorage.get(key) ?? null;
    } catch {
      return memoryStorage.get(key) ?? null;
    }
  },
  setItem(key: string, value: string): void {
    memoryStorage.set(key, value);
    try {
      sessionStorage.setItem(key, value);
    } catch {
      // Storage may be blocked; keep session in memory for the current page.
    }
  },
  removeItem(key: string): void {
    memoryStorage.delete(key);
    try {
      sessionStorage.removeItem(key);
    } catch {
      // Ignore storage errors.
    }
  },
};

export function getSupabaseClient(): SupabaseClient | null {
  if (!isSupabaseConfigured || !env.VITE_SUPABASE_URL || !env.VITE_SUPABASE_ANON_KEY) {
    return null;
  }
  client ??= createClient(env.VITE_SUPABASE_URL, env.VITE_SUPABASE_ANON_KEY, {
    auth: {
      autoRefreshToken: true,
      detectSessionInUrl: true,
      flowType: 'pkce',
      persistSession: true,
      storage: tabStorage,
      storageKey: 'g2aa.supabase.session',
    },
  });
  return client;
}
