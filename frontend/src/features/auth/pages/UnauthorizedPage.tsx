import { Link } from 'react-router-dom';
import { ShieldAlert } from 'lucide-react';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { paths } from '@/routes/paths';

export function UnauthorizedPage() {
  useDocumentTitle('Access denied');
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-4 bg-slate-50 p-6 text-center">
      <ShieldAlert className="h-12 w-12 text-amber-500" aria-hidden="true" />
      <h1 className="text-2xl font-bold text-slate-900">Access denied</h1>
      <p className="max-w-md text-sm text-slate-600">
        Your account does not have permission to view this area. Contact an administrator if this is
        unexpected.
      </p>
      <Link
        to={paths.home}
        className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white hover:bg-brand-700"
      >
        Return home
      </Link>
    </main>
  );
}
