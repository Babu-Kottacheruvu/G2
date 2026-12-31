import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AdminPortalDashboardPage } from './AdminPortalDashboardPage';
import { portalService } from '../api/portalService';

vi.mock('../api/portalService', () => ({
  portalService: { getAdminDashboard: vi.fn() },
}));

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter><AdminPortalDashboardPage /></MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('AdminPortalDashboardPage', () => {
  beforeEach(() => vi.clearAllMocks());

  it('renders metrics and recent activity from the API response', async () => {
    vi.mocked(portalService.getAdminDashboard).mockResolvedValue({
      metrics: { active_users: 42, pending_lessons: 3 },
      recent_activity: [{ id: 1, action: 'role.permissions.updated', created_at: '2026-12-31T10:00:00Z' }],
      review_queues: { ai_lessons: [{ id: '1' }] },
    });
    renderPage();
    expect(await screen.findByText('42')).toBeInTheDocument();
    expect(screen.getByText('Active Users')).toBeInTheDocument();
    expect(screen.getByText('role.permissions.updated')).toBeInTheDocument();
  });

  it('shows an explicit API error with retry', async () => {
    vi.mocked(portalService.getAdminDashboard).mockRejectedValue(new Error('Portal endpoint unavailable'));
    renderPage();
    expect(await screen.findByText('Portal endpoint unavailable')).toBeInTheDocument();
  });
});
