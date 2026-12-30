import { render, screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { MarkdownContent } from './MarkdownContent';

describe('MarkdownContent', () => {
  it('renders headings, lists, and comparison tables as semantic elements', () => {
    render(
      <MarkdownContent
        content={`## Comparing approaches
Use these points to review the differences.

- First feature
- Second feature

1. Earlier method
2. Current method

| Approach | Outcome |
| --- | :---: |
| Earlier | Baseline |
| Current | Improved |`}
      />,
    );

    expect(screen.getByRole('heading', { level: 2, name: 'Comparing approaches' })).toBeVisible();
    const lists = screen.getAllByRole('list');
    expect(lists[0]).toHaveClass('list-disc');
    expect(lists[1]).toHaveClass('list-decimal');
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.getByRole('columnheader', { name: 'Approach' })).toBeInTheDocument();
    expect(within(screen.getByRole('table')).getByText('Improved')).toBeInTheDocument();
    expect(lists).toHaveLength(2);
  });

  it('renders HTML-looking content as inert text, never as injected markup', () => {
    render(<MarkdownContent content={'Keep this text literal: <img src=x onerror="alert(1)">'} />);

    expect(
      screen.getByText('Keep this text literal: <img src=x onerror="alert(1)">'),
    ).toBeVisible();
    expect(screen.queryByRole('img')).not.toBeInTheDocument();
  });
});
