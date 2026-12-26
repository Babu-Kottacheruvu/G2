import { zodResolver } from '@hookform/resolvers/zod';
import { useForm } from 'react-hook-form';
import { Link } from 'react-router-dom';
import { ShieldCheck } from 'lucide-react';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { paths } from '@/routes/paths';
import { loginSchema, type LoginFormValues } from '../schemas/authSchemas';

export function LoginPage() {
  useDocumentTitle('Sign in');
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: '', password: '' },
  });

  const onSubmit = (): void => {
    // Supabase Auth integration is scheduled for the next implementation phase.
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-100 p-4">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
        <div className="flex items-center gap-3">
          <div className="rounded-xl bg-brand-600 p-2.5 text-white">
            <ShieldCheck className="h-6 w-6" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">Group2 Academy AI</h1>
            <p className="text-sm text-slate-500">APPSC Group 2 preparation</p>
          </div>
        </div>

        <form
          onSubmit={(event) => {
            void handleSubmit(onSubmit)(event);
          }}
          className="mt-8 space-y-4"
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
            />
            {errors.email ? (
              <p className="mt-1 text-xs text-red-600">{errors.email.message}</p>
            ) : null}
          </div>
          <div>
            <label htmlFor="password" className="block text-sm font-medium text-slate-700">
              Password
            </label>
            <input
              id="password"
              type="password"
              autoComplete="current-password"
              {...register('password')}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-200"
            />
            {errors.password ? (
              <p className="mt-1 text-xs text-red-600">{errors.password.message}</p>
            ) : null}
          </div>
          <button
            type="submit"
            disabled
            className="w-full rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white opacity-60"
          >
            Sign in (Supabase Auth pending)
          </button>
        </form>

        <div className="mt-6 rounded-lg bg-amber-50 p-3 text-xs text-amber-800">
          Supabase authentication will be wired in the next phase. Protected routes require a valid
          Supabase JWT from <code>/api/v1/auth/me</code>.
        </div>
        <Link
          to={paths.home}
          className="mt-4 inline-block text-sm font-medium text-brand-600 hover:underline"
        >
          ← Back to home
        </Link>
      </div>
    </main>
  );
}
