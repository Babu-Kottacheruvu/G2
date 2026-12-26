import { useEffect } from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { LoadingState } from '@/components/ui';
import { useCurrentUser } from '@/features/auth/hooks/useCurrentUser';
import { useAuthStore } from '@/stores/authStore';
import type { UserRole } from '@/types';
import { paths } from './paths';

interface ProtectedRouteProps {
  requiredRole?: UserRole;
}

export function ProtectedRoute({ requiredRole }: ProtectedRouteProps) {
  const location = useLocation();
  const isAuthenticated = useAuthStore((state) => state.accessToken !== null);
  const clearSession = useAuthStore((state) => state.clearSession);
  const setUser = useAuthStore((state) => state.setUser);
  const userQuery = useCurrentUser(isAuthenticated);

  useEffect(() => {
    if (userQuery.data) {
      setUser(userQuery.data);
    }
  }, [userQuery.data, setUser]);

  useEffect(() => {
    if (userQuery.isError) {
      clearSession();
    }
  }, [userQuery.isError, clearSession]);

  if (!isAuthenticated) {
    return <Navigate to={paths.login} state={{ from: location }} replace />;
  }

  if (userQuery.isPending) {
    return <LoadingState fullPage label="Verifying session…" />;
  }

  if (userQuery.isError || !userQuery.data) {
    return <Navigate to={paths.login} state={{ from: location }} replace />;
  }

  if (requiredRole && userQuery.data.role !== requiredRole) {
    return <Navigate to={paths.unauthorized} replace />;
  }

  return <Outlet />;
}
