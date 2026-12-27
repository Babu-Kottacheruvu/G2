import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AuthContext } from '@/features/auth/hooks/useAuthContext';
import { authService } from '@/features/auth/api/authService';
import { paths } from '@/routes/paths';
import { useAuthStore } from '@/stores/authStore';
import type { User } from '@/types';
import { ProtectedRoute } from './ProtectedRoute';

vi.mock('@/features/auth/api/authService', () => ({
  authService: { getCurrentUser: vi.fn() },
}));

const mockUser: User = {
  id: 1,
  supabase_uid: 'uid-1',
  email: 'student@example.com',
  full_name: null,
  role: 'student',
  permissions: {
    can_approve_content: false,
    can_publish_content: false,
    can_manage_users: false,
    can_manage_syllabus: false,
  },
  is_active: true,
  created_at: '2026-01-01T00:00:00+00:00',
};

function renderProtectedRoute(requiredRole: 'student' | 'teacher' | 'admin' = 'student') {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthContext.Provider value={{ isConfigured: true, isReady: true, authError: null }}>
        <MemoryRouter initialEntries={['/private']}>
          <Routes>
            <Route element={<ProtectedRoute requiredRole={requiredRole} />}>
              <Route path="/private" element={<div>Private content</div>} />
            </Route>
            <Route path={paths.login} element={<div>Login page</div>} />
            <Route path={paths.student.dashboard} element={<div>Student home</div>} />
          </Routes>
        </MemoryRouter>
      </AuthContext.Provider>
    </QueryClientProvider>,
  );
}

describe('ProtectedRoute', () => {
  afterEach(() => {
    useAuthStore.getState().clearSession();
    vi.clearAllMocks();
  });

  it('redirects unauthenticated users to login', async () => {
    renderProtectedRoute();
    expect(await screen.findByText('Login page')).toBeInTheDocument();
  });

  it('renders content for a user with the required role', async () => {
    vi.mocked(authService.getCurrentUser).mockResolvedValue(mockUser);
    useAuthStore.getState().setSession('valid-token');

    renderProtectedRoute('student');
    expect(await screen.findByText('Private content')).toBeInTheDocument();
  });

  it('redirects users with the wrong role to their role home', async () => {
    vi.mocked(authService.getCurrentUser).mockResolvedValue(mockUser);
    useAuthStore.getState().setSession('valid-token');

    renderProtectedRoute('admin');
    expect(await screen.findByText('Student home')).toBeInTheDocument();
  });
});
