import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { authService } from '@/features/auth/api/authService';
import { useAuthStore } from '@/stores/authStore';
import { ProtectedRoute } from './ProtectedRoute';

vi.mock('@/features/auth/api/authService', () => ({
  authService: { getCurrentUser: vi.fn() },
}));

function renderProtectedRoute(requiredRole: 'student' | 'teacher' | 'admin' = 'student') {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={['/private']}>
        <Routes>
          <Route element={<ProtectedRoute requiredRole={requiredRole} />}>
            <Route path="/private" element={<div>Private content</div>} />
          </Route>
          <Route path="/login" element={<div>Login page</div>} />
          <Route path="/unauthorized" element={<div>Unauthorized page</div>} />
        </Routes>
      </MemoryRouter>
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
    vi.mocked(authService.getCurrentUser).mockResolvedValue({
      id: 1,
      supabase_uid: 'uid-1',
      email: 'student@example.com',
      full_name: null,
      role: 'student',
      is_active: true,
      created_at: '2026-01-01T00:00:00+00:00',
    });
    useAuthStore.getState().setSession('valid-token');

    renderProtectedRoute('student');
    expect(await screen.findByText('Private content')).toBeInTheDocument();
  });

  it('redirects users with the wrong role to unauthorized', async () => {
    vi.mocked(authService.getCurrentUser).mockResolvedValue({
      id: 2,
      supabase_uid: 'uid-2',
      email: 'student@example.com',
      full_name: null,
      role: 'student',
      is_active: true,
      created_at: '2026-01-01T00:00:00+00:00',
    });
    useAuthStore.getState().setSession('valid-token');

    renderProtectedRoute('admin');
    expect(await screen.findByText('Unauthorized page')).toBeInTheDocument();
  });
});
