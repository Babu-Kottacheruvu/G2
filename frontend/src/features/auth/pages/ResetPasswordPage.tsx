import { zodResolver } from '@hookform/resolvers/zod';
import { Eye, EyeOff, KeyRound } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link, useNavigate } from 'react-router-dom';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { isSupabaseConfigured } from '@/lib/env';
import { paths } from '@/routes/paths';
import { normalizeError } from '@/utils/errors';
import { supabaseAuth } from '../api/supabaseAuth';
import { resetPasswordSchema, type ResetPasswordFormValues } from '../schemas/authSchemas';

export function ResetPasswordPage() {
  useDocumentTitle('Set new password');
  const navigate = useNavigate();
  const [showPassword, setShowPassword] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [checking, setChecking] = useState(true);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ResetPasswordFormValues>({
    resolver: zodResolver(resetPasswordSchema),
    defaultValues: { password: '', confirmPassword: '' },
  });

  useEffect(() => {
    let mounted = true;
    async function prepare() {
      if (!isSupabaseConfigured) {
        if (mounted) setChecking(false);
        return;
      }
      try {
        const url = new URL(window.location.href);
        const code = url.searchParams.get('code');
        const tokenHash = url.searchParams.get('token_hash');
        const type = url.searchParams.get('type');
        if (code) {
          await supabaseAuth.exchangeCodeForSession(code);
          url.searchParams.delete('code');
          window.history.replaceState({}, document.title, url.toString());
        } else if (tokenHash && type === 'recovery') {
          await supabaseAuth.verifyOtp(tokenHash, 'recovery');
          url.searchParams.delete('token_hash');
          url.searchParams.delete('type');
          window.history.replaceState({}, document.title, url.toString());
        }
        const session = await supabaseAuth.getSession();
        if (!mounted) return;
        setReady(Boolean(session));
      } catch (err) {
        if (!mounted) return;
        setFormError(normalizeError(err).message);
      } finally {
        if (mounted) setChecking(false);
      }
    }
    void prepare();
    return () => {
      mounted = false;
    };
  }, []);

  const onSubmit = async (values: ResetPasswordFormValues): Promise<void> => {
    setFormError(null);
    try {
      await supabaseAuth.updatePassword(values.password);
      await supabaseAuth.signOut();
      navigate(paths.login, { replace: true, state: { reset: true } });
    } catch (err) {
      setFormError(normalizeError(err).message);
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-gradient-to-b from-slate-100 to-slate-50 p-4">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="mb-6 flex items-center gap-3">
          <div className="rounded-xl bg-brand-600 p-2.5 text-white">
            <KeyRound className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Set a new password</h1>
            <p className="text-sm text-slate-500">Choose a strong password for your account</p>
          </div>
        </div>

        {checking ? (
          <p className="text-sm text-slate-600">Validating reset link...</p>
        ) : !ready ? (
          <div className="space-y-3">
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
              This reset link is invalid, expired, or has already been used.
            </div>
            {formError ? <p className="text-sm text-red-600">{formError}</p> : null}
            <Link to={paths.forgotPassword} className="inline-block text-sm font-medium text-brand-600 hover:underline">
              Request a new reset link
            </Link>
          </div>
        ) : (
          <form onSubmit={(e) => void handleSubmit(onSubmit)(e)} className="space-y-4" noValidate>
            <div>
              <label htmlFor="password" className="block text-sm font-medium text-slate-700">New password</label>
              <div className="relative mt-1">
                <input
                  id="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="new-password"
                  {...register('password')}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 pr-10 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-200"
                  aria-invalid={Boolean(errors.password)}
                />
                <button
                  type="button"
                  onClick={() => {
                    setShowPassword((v) => !v);
                  }}
                  className="absolute inset-y-0 right-2 inline-flex items-center px-1 text-slate-500 hover:text-slate-700"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              {errors.password ? <p className="mt-1 text-xs text-red-600">{errors.password.message}</p> : null}
            </div>
            <div>
              <label htmlFor="confirmPassword" className="block text-sm font-medium text-slate-700">Confirm password</label>
              <input
                id="confirmPassword"
                type={showPassword ? 'text' : 'password'}
                autoComplete="new-password"
                {...register('confirmPassword')}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-200"
                aria-invalid={Boolean(errors.confirmPassword)}
              />
              {errors.confirmPassword ? <p className="mt-1 text-xs text-red-600">{errors.confirmPassword.message}</p> : null}
            </div>
            {formError ? (
              <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700" role="alert">
                {formError}
              </div>
            ) : null}
            <button
              type="submit"
              disabled={isSubmitting}
              className="w-full rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isSubmitting ? 'Updating password...' : 'Update password'}
            </button>
          </form>
        )}
      </div>
    </main>
  );
}
