import { zodResolver } from '@hookform/resolvers/zod';
import { Mail } from 'lucide-react';
import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link } from 'react-router-dom';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { isSupabaseConfigured } from '@/lib/env';
import { paths } from '@/routes/paths';
import { normalizeError } from '@/utils/errors';
import { supabaseAuth } from '../api/supabaseAuth';
import { forgotPasswordSchema, type ForgotPasswordFormValues } from '../schemas/authSchemas';

export function ForgotPasswordPage() {
  useDocumentTitle('Reset password');
  const [formError, setFormError] = useState<string | null>(null);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<ForgotPasswordFormValues>({
    resolver: zodResolver(forgotPasswordSchema),
    defaultValues: { email: '' },
  });

  const onSubmit = async (values: ForgotPasswordFormValues): Promise<void> => {
    setFormError(null);
    try {
      await supabaseAuth.requestPasswordReset(values.email.trim());
      setSentTo(values.email.trim());
    } catch (err) {
      setFormError(normalizeError(err).message);
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-gradient-to-b from-slate-100 to-slate-50 p-4">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="mb-6 flex items-center gap-3">
          <div className="rounded-xl bg-brand-600 p-2.5 text-white">
            <Mail className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Forgot password</h1>
            <p className="text-sm text-slate-500">We’ll email you a reset link</p>
          </div>
        </div>

        {sentTo ? (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
            If an account exists for <span className="font-medium">{sentTo}</span>, a password reset
            link has been sent. Check your inbox and spam folder.
          </div>
        ) : (
          <form onSubmit={(e) => void handleSubmit(onSubmit)(e)} className="space-y-4" noValidate>
            <div>
              <label htmlFor="email" className="block text-sm font-medium text-slate-700">
                Email
              </label>
              <input
                id="email"
                type="email"
                autoComplete="email"
                {...register('email')}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-200"
                aria-invalid={Boolean(errors.email)}
              />
              {errors.email ? <p className="mt-1 text-xs text-red-600">{errors.email.message}</p> : null}
            </div>
            {formError ? (
              <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700" role="alert">
                {formError}
              </div>
            ) : null}
            <button
              type="submit"
              disabled={isSubmitting || !isSupabaseConfigured}
              className="w-full rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isSubmitting ? 'Sending...' : 'Send reset link'}
            </button>
          </form>
        )}

        <div className="mt-5 text-sm">
          <Link to={paths.login} className="font-medium text-brand-600 hover:underline">
            Back to sign in
          </Link>
        </div>
      </div>
    </main>
  );
}
