import { zodResolver } from '@hookform/resolvers/zod';
import { Eye, EyeOff, UserPlus } from 'lucide-react';
import { useCallback, useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { paths } from '@/routes/paths';
import { useAuthStore } from '@/stores/authStore';
import { normalizeError } from '@/utils/errors';
import { authService } from '../api/authService';
import { GoogleSignInButton } from '../components/GoogleSignInButton';
import { registerSchema, type RegisterFormValues } from '../schemas/authSchemas';

export function RegisterPage() {
  useDocumentTitle('Create account');
  const navigate = useNavigate();
  const accessToken = useAuthStore((s) => s.accessToken);
  const user = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);
  const [showPassword, setShowPassword] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [successEmail, setSuccessEmail] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: { fullName: '', email: '', password: '', confirmPassword: '' },
  });

  const onSubmit = async (values: RegisterFormValues): Promise<void> => {
    setFormError(null);
    try {
      await authService.register(values.fullName.trim(), values.email.trim(), values.password);
      setSuccessEmail(values.email.trim());
    } catch (err) {
      setFormError(normalizeError(err).message);
    }
  };

  const handleGoogleCredential = useCallback(
    async (credential: string, nonce: string) => {
      setFormError(null);
      try {
        const trustedUser = await authService.googleLogin(credential, nonce);
        setUser(trustedUser);
        navigate(
          trustedUser.role === 'admin'
            ? paths.admin.dashboard
            : trustedUser.role === 'teacher'
              ? paths.teacher.dashboard
              : paths.student.dashboard,
          { replace: true },
        );
      } catch (err) {
        setFormError(normalizeError(err).message);
      }
    },
    [navigate, setUser],
  );

  const handleGoogleError = useCallback((message: string) => {
    setFormError(message);
  }, []);

  if (accessToken && user) {
    return <Navigate to={paths.home} replace />;
  }

  return (
    <main className="auth-scene flex min-h-screen items-center justify-center p-4 sm:p-6">
      <div className="auth-panel w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 sm:p-8">
        <div className="mb-6 flex items-center gap-3">
          <div className="rounded-xl bg-brand-600 p-2.5 text-white">
            <UserPlus className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Create your account</h1>
            <p className="text-sm text-slate-500">Start preparing for APPSC Group 2</p>
          </div>
        </div>

        <GoogleSignInButton onCredential={handleGoogleCredential} onError={handleGoogleError} />
        <div className="my-4 flex items-center gap-3 text-xs text-slate-400">
          <span className="h-px flex-1 bg-slate-200" />
          or create an account with email
          <span className="h-px flex-1 bg-slate-200" />
        </div>

        {successEmail ? (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
            <p className="font-medium">Check your email to verify your account.</p>
            <p className="mt-1 text-emerald-700">
              We sent a verification link to <span className="font-medium">{successEmail}</span>.
              After verifying, you can sign in.
            </p>
            <div className="mt-4 flex gap-3">
              <Link to={paths.login} className="font-medium text-brand-600 hover:underline">
                Go to sign in
              </Link>
              <Link
                to={`${paths.verifyEmail}?email=${encodeURIComponent(successEmail)}`}
                className="font-medium text-brand-600 hover:underline"
              >
                Verification help
              </Link>
            </div>
          </div>
        ) : (
          <form
            onSubmit={(event) => {
              void handleSubmit(onSubmit)(event);
            }}
            className="space-y-4"
            noValidate
          >
            <div>
              <label htmlFor="fullName" className="block text-sm font-medium text-slate-700">
                Full name
              </label>
              <input
                id="fullName"
                autoComplete="name"
                {...register('fullName')}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-200"
                aria-invalid={Boolean(errors.fullName)}
              />
              {errors.fullName ? (
                <p className="mt-1 text-xs text-red-600">{errors.fullName.message}</p>
              ) : null}
            </div>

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
              {errors.email ? (
                <p className="mt-1 text-xs text-red-600">{errors.email.message}</p>
              ) : null}
            </div>

            <div>
              <label htmlFor="password" className="block text-sm font-medium text-slate-700">
                Password
              </label>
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
              <p className="mt-1 text-xs text-slate-500">
                At least 8 characters with a letter and a number.
              </p>
              {errors.password ? (
                <p className="mt-1 text-xs text-red-600">{errors.password.message}</p>
              ) : null}
            </div>

            <div>
              <label htmlFor="confirmPassword" className="block text-sm font-medium text-slate-700">
                Confirm password
              </label>
              <input
                id="confirmPassword"
                type={showPassword ? 'text' : 'password'}
                autoComplete="new-password"
                {...register('confirmPassword')}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-200"
                aria-invalid={Boolean(errors.confirmPassword)}
              />
              {errors.confirmPassword ? (
                <p className="mt-1 text-xs text-red-600">{errors.confirmPassword.message}</p>
              ) : null}
            </div>

            {formError ? (
              <div
                className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700"
                role="alert"
              >
                {formError}
              </div>
            ) : null}

            <button
              type="submit"
              disabled={isSubmitting}
              className="w-full rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {isSubmitting ? 'Creating account...' : 'Create account'}
            </button>
          </form>
        )}

        <p className="mt-5 text-sm text-slate-600">
          Already have an account?{' '}
          <Link to={paths.login} className="font-medium text-brand-600 hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </main>
  );
}
