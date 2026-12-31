import { zodResolver } from '@hookform/resolvers/zod';
import { Eye, EyeOff, LogIn } from 'lucide-react';
import { useCallback, useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { paths } from '@/routes/paths';
import { useAuthStore } from '@/stores/authStore';
import { normalizeError } from '@/utils/errors';
import { authService } from '../api/authService';
import { GoogleSignInButton } from '../components/GoogleSignInButton';
import { loginSchema, type LoginFormValues } from '../schemas/authSchemas';

const roleHome = {
  student: paths.student.dashboard,
  teacher: paths.teacher.dashboard,
  admin: paths.admin.dashboard,
} as const;

export function LoginPage() {
  useDocumentTitle('Sign in');
  const navigate = useNavigate();
  const location = useLocation();
  const accessToken = useAuthStore((s) => s.accessToken);
  const user = useAuthStore((s) => s.user);
  const setUser = useAuthStore((s) => s.setUser);
  const [showPassword, setShowPassword] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: '', password: '' },
  });

  const onSubmit = async (values: LoginFormValues): Promise<void> => {
    setFormError(null);
    try {
      const trustedUser = await authService.login(values.email.trim(), values.password);
      const from = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname;
      navigate(from && from !== paths.login ? from : roleHome[trustedUser.role], { replace: true });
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
        navigate(roleHome[trustedUser.role], { replace: true });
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
    return <Navigate to={roleHome[user.role]} replace />;
  }

  return (
    <main className="auth-scene flex min-h-screen items-center justify-center p-4 sm:p-6">
      <div className="auth-panel w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 sm:p-8">
        <div className="mb-6 flex items-center gap-3">
          <div className="rounded-xl bg-brand-600 p-2.5 text-white">
            <LogIn className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Sign in</h1>
            <p className="text-sm text-slate-500">Group2 Academy AI</p>
          </div>
        </div>

        <GoogleSignInButton onCredential={handleGoogleCredential} onError={handleGoogleError} />
        <div className="my-4 flex items-center gap-3 text-xs text-slate-400">
          <span className="h-px flex-1 bg-slate-200" />
          or continue with email
          <span className="h-px flex-1 bg-slate-200" />
        </div>

        <form
          onSubmit={(event) => {
            void handleSubmit(onSubmit)(event);
          }}
          className="mt-6 space-y-4"
          noValidate
        >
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
                autoComplete="current-password"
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
            {errors.password ? (
              <p className="mt-1 text-xs text-red-600">{errors.password.message}</p>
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
            {isSubmitting ? 'Signing in...' : 'Sign in'}
          </button>
        </form>

        <div className="mt-5 flex items-center justify-between text-sm">
          <Link to={paths.forgotPassword} className="font-medium text-brand-600 hover:underline">
            Forgot password?
          </Link>
          <Link to={paths.register} className="font-medium text-brand-600 hover:underline">
            Create account
          </Link>
        </div>
        <p className="mt-4 text-xs text-slate-500">
          Teacher/admin access is assigned by an administrator.
        </p>
      </div>
    </main>
  );
}
