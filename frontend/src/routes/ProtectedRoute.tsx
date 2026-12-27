import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { LoadingState } from '@/components/ui';
import { useAuthContext } from '@/features/auth/hooks/useAuthContext';
import { useCurrentUser } from '@/features/auth/hooks/useCurrentUser';
import { useAuthStore } from '@/stores/authStore';
import type { UserRole } from '@/types';
import { paths } from './paths';

interface ProtectedRouteProps {
  requiredRole?: UserRole;
}

const roleHome: Record<UserRole, string> = {
  student: paths.student.dashboard,
  teacher: paths.teacher.dashboard,
  admin: paths.admin.dashboard,
};

export function ProtectedRoute({ requiredRole }: ProtectedRouteProps) {
  const location = useLocation();
  const { isReady } = useAuthContext();
  const accessToken = useAuthStore((state) => state.accessToken);
  const user = useAuthStore((state) => state.user);
  const userQuery = useCurrentUser(Boolean(accessToken) && !user);

  if (!isReady) {
    return <LoadingState fullPage label="Restoring session..." />;
  }

  if (!accessToken) {
    return <Navigate to={paths.login} state={{ from: location }} replace />;
  }

  if (!user && userQuery.isPending) {
    return <LoadingState fullPage label="Verifying session..." />;
  }

  const resolvedUser = user ?? userQuery.data;
  if (!resolvedUser) {
    return <Navigate to={paths.login} state={{ from: location }} replace />;
  }

  if (requiredRole && resolvedUser.role !== requiredRole) {
    return <Navigate to={roleHome[resolvedUser.role]} replace />;
  }

  return <Outlet />;
}
