import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AdminUsersPage } from './AdminUsersPage';
import { portalService } from '../api/portalService';

vi.mock('../api/portalService', () => ({
  portalService: { listUsers: vi.fn(), updateUser: vi.fn() },
}));

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={queryClient}><AdminUsersPage /></QueryClientProvider>);
}

describe('AdminUsersPage', () => {
  beforeEach(() => vi.clearAllMocks());

  it('loads users and calls the role mutation with the selected role', async () => {
    vi.mocked(portalService.listUsers).mockResolvedValue({
      users: [{ id: 7, email: 'teacher@example.com', full_name: 'Ravi Kumar', role: 'teacher', is_active: true }],
      total: 1,
    });
    vi.mocked(portalService.updateUser).mockResolvedValue({
      id: 7, email: 'teacher@example.com', full_name: 'Ravi Kumar', role: 'admin', is_active: true,
    });
    renderPage();
    expect(await screen.findByText('Ravi Kumar')).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText('Role for teacher@example.com'), 'admin');
    expect(portalService.updateUser).toHaveBeenCalledWith(7, { role: 'admin' });
  });
});
