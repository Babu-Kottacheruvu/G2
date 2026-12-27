import { getSupabaseClient } from '@/lib/supabase';
import { AppClientError } from '@/utils/errors';

type SupabaseAuth = NonNullable<ReturnType<typeof getSupabaseClient>>['auth'];
type VerifyOtpType = Parameters<SupabaseAuth['verifyOtp']>[0]['type'];

function requireSupabase() {
  const client = getSupabaseClient();
  if (!client) {
    throw new AppClientError(
      'Supabase authentication is not configured. Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY.',
      { code: 'auth_not_configured' },
    );
  }
  return client;
}

const redirectBase = () => window.location.origin;

function toAuthError(
  error: { message: string; code?: string | undefined; status?: number | undefined },
  fallback: string,
) {
  return new AppClientError(error.message || fallback, {
    code: error.code ?? 'auth_error',
    status: error.status ?? null,
  });
}

export const supabaseAuth = {
  async signInWithPassword(email: string, password: string) {
    const supabase = requireSupabase();
    const { data, error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) throw toAuthError(error, 'Unable to sign in.');
    return data;
  },

  async signUp(fullName: string, email: string, password: string) {
    const supabase = requireSupabase();
    const { data, error } = await supabase.auth.signUp({
      email,
      password,
      options: {
        data: { full_name: fullName },
        emailRedirectTo: `${redirectBase()}/verify-email`,
      },
    });
    if (error) throw toAuthError(error, 'Unable to create account.');
    return data;
  },

  async signOut() {
    const supabase = requireSupabase();
    const { error } = await supabase.auth.signOut();
    // If session is already missing locally, treat as signed out.
    if (error && !/session/i.test(error.message)) {
      throw toAuthError(error, 'Unable to sign out.');
    }
  },

  async requestPasswordReset(email: string) {
    const supabase = requireSupabase();
    const { error } = await supabase.auth.resetPasswordForEmail(email, {
      redirectTo: `${redirectBase()}/reset-password`,
    });
    if (error) throw toAuthError(error, 'Unable to send reset email.');
  },

  async updatePassword(password: string) {
    const supabase = requireSupabase();
    const { error } = await supabase.auth.updateUser({ password });
    if (error) throw toAuthError(error, 'Unable to update password.');
  },

  async resendVerification(email: string) {
    const supabase = requireSupabase();
    const { error } = await supabase.auth.resend({
      type: 'signup',
      email,
      options: { emailRedirectTo: `${redirectBase()}/verify-email` },
    });
    if (error) throw toAuthError(error, 'Unable to resend verification email.');
  },

  async getSession() {
    const supabase = requireSupabase();
    const { data, error } = await supabase.auth.getSession();
    if (error) throw toAuthError(error, 'Unable to read session.');
    return data.session;
  },

  async exchangeCodeForSession(code: string) {
    const supabase = requireSupabase();
    const { data, error } = await supabase.auth.exchangeCodeForSession(code);
    if (error) throw toAuthError(error, 'Unable to verify link.');
    return data;
  },

  async verifyOtp(tokenHash: string, type: VerifyOtpType) {
    const supabase = requireSupabase();
    const { data, error } = await supabase.auth.verifyOtp({ token_hash: tokenHash, type });
    if (error) throw toAuthError(error, 'Unable to verify link.');
    return data;
  },

  onAuthStateChange(
    callback: Parameters<ReturnType<typeof requireSupabase>['auth']['onAuthStateChange']>[0],
  ) {
    const supabase = requireSupabase();
    return supabase.auth.onAuthStateChange(callback);
  },
};
