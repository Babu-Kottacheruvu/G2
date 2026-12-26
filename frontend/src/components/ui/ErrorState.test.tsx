import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { ErrorState } from './ErrorState';

describe('ErrorState', () => {
  it('renders the message and triggers retry', async () => {
    const onRetry = vi.fn();
    render(<ErrorState message="API unavailable" onRetry={onRetry} />);

    expect(screen.getByRole('alert')).toHaveTextContent('API unavailable');
    await userEvent.click(screen.getByRole('button', { name: /try again/i }));
    expect(onRetry).toHaveBeenCalledOnce();
  });
});
