import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { AppShell } from './AppShell';

describe('AppShell mobile navigation', () => {
  it('traps focus and closes with Escape, restoring focus to the opener', async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={['/student/dashboard']}>
        <AppShell
          navItems={[{ label: 'Dashboard', to: '/student/dashboard' }]}
          roleLabel="Student"
        >
          <h1>Dashboard</h1>
        </AppShell>
      </MemoryRouter>,
    );

    const opener = screen.getByRole('button', { name: 'Open navigation' });
    expect(opener).not.toHaveFocus();
    await user.click(opener);

    const drawer = screen.getByRole('dialog', { name: 'Student navigation' });
    expect(drawer).toBeInTheDocument();
    expect(within(drawer).getByRole('link', { name: 'Group2 Academy AI home' })).toHaveFocus();

    await user.tab({ shift: true });
    const signOut = within(drawer).getByRole('button', { name: 'Sign out' });
    expect(signOut).toHaveFocus();

    await user.keyboard('{Escape}');
    await waitFor(() => {
      expect(screen.queryByRole('dialog', { name: 'Student navigation' })).not.toBeInTheDocument();
    });
    expect(opener).toHaveFocus();
  });
});
