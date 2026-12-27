import { MailCheck } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { isSupabaseConfigured } from '@/lib/env';
import { paths } from '@/routes/paths';
import { normalizeError } from '@/utils/errors';
import { supabaseAuth } from '../api/supabaseAuth';

export function VerifyEmailPage() {
  useDocumentTitle('Verify email');
  const [params] = useSearchParams();
  const email = params.get('email') ?? '';
  const [status, setStatus] = useState<'idle' | 'verifying' | 'verified' | 'error'>('idle');
  const [message, setMessage] = useState<string | null>(null);
  const [resending, setResending] = useState(false);

  useEffect(() => {
    const code = params.get('code');
    const tokenHash = params.get('token_hash');
    const type = params.get('type');

    async function verify() {
      if (!isSupabaseConfigured) return;
      // Supabase PKCE flow returns ?code=
      if (code) {
        setStatus('verifying');
        try {
          await supabaseAuth.exchangeCodeForSession(code);
          const url = new URL(window.location.href);
          url.searchParams.delete('code');
          window.history.replaceState({}, document.title, url.toString());
          setStatus('verified');
          setMessage('Your email has been verified. You can continue to your dashboard.');
        } catch (err) {
          setStatus('error');
          setMessage(normalizeError(err).message);
        }
        return;
      }
      // OTP/token_hash link formats return ?token_hash=...&type=email|email_change|signup
      if (tokenHash && (type === 'email' || type === 'email_change' || type === 'signup')) {
        setStatus('verifying');
        try {
          await supabaseAuth.verifyOtp(tokenHash, type);
          const url = new URL(window.location.href);
          url.searchParams.delete('token_hash');
          url.searchParams.delete('type');
          window.history.replaceState({}, document.title, url.toString());
          setStatus('verified');
          setMessage('Your email has been verified. You can continue to your dashboard.');
        } catch (err) {
          setStatus('error');
          setMessage(normalizeError(err).message);
        }
        return;
      }
      if (tokenHash || type) {
        setStatus('error');
        setMessage('This verification link format is not supported. Please request a new verification email.');
      }
    }
    void verify();
  }, [params]);

  const resend = async () => {
    if (!email) return;
    setResending(true);
    setMessage(null);
    try {
      await supabaseAuth.resendVerification(email);
      setMessage('Verification email resent. Please check your inbox.');
    } catch (err) {
      setMessage(normalizeError(err).message);
    } finally {
      setResending(false);
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-gradient-to-b from-slate-100 to-slate-50 p-4">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="mb-6 flex items-center gap-3">
          <div className="rounded-xl bg-brand-600 p-2.5 text-white">
            <MailCheck className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Verify your email</h1>
            <p className="text-sm text-slate-500">Confirm your address to activate your account</p>
          </div>
        </div>

        {status === 'verified' ? (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
            {message}
          </div>
        ) : (
          <div className="space-y-3 text-sm text-slate-700">
            <p>
              {status === 'verifying'
                ? 'Verifying your email link...'
                : 'We sent a verification link to your email address. Open the link to continue.'}
            </p>
            {email ? <p className="text-slate-500">Email: <span className="font-medium text-slate-700">{email}</span></p> : null}
            {message ? (
              <div className={`rounded-lg border px-3 py-2 ${status === 'error' ? 'border-red-200 bg-red-50 text-red-700' : 'border-slate-200 bg-slate-50 text-slate-700'}`}>
                {message}
              </div>
            ) : null}
            {email ? (
              <button
                type="button"
                onClick={() => void resend()}
                disabled={resending || !isSupabaseConfigured}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
              >
                {resending ? 'Resending...' : 'Resend verification email'}
              </button>
            ) : null}
          </div>
        )}

        <div className="mt-6">
          <Link to={paths.login} className="text-sm font-medium text-brand-600 hover:underline">
            Back to sign in
          </Link>
        </div>
      </div>
    </main>
  );
}
