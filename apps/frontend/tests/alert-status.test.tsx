import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Alert } from '@/components/ui/alert';
import { StatusIndicator } from '@/components/ui/status-indicator';

describe('Alert', () => {
  it.each([
    ['error', 'alert', 'border-destructive', 'bg-destructive-tint'],
    ['warning', 'alert', 'border-warning', 'bg-warning-tint'],
    ['success', 'status', 'border-success', 'bg-success-tint'],
    ['info', 'status', 'border-primary', 'bg-info-tint'],
  ] as const)('%s uses role=%s and its tone colours', (tone, role, border, bg) => {
    render(
      <Alert tone={tone} title="Heads up">
        Body
      </Alert>
    );
    const alert = screen.getByRole(role);
    expect(alert).toHaveClass('notice', border, bg, 'shadow-sw-nested');
    // The icon only repeats the tone; the text says it.
    expect(alert.querySelector('svg')).toHaveAttribute('aria-hidden', 'true');
  });

  it('draws the warning icon in the AA warning-text colour, not the fill', () => {
    render(<Alert tone="warning" title="Setup required" />);
    expect(screen.getByRole('alert').querySelector('svg')).toHaveClass('text-warning-text');
    expect(screen.getByText('Setup required')).toHaveClass('font-bold', 'text-ink');
  });
});

describe('StatusIndicator', () => {
  it('always renders the text label next to a 12px square', () => {
    render(<StatusIndicator tone="ready">Ready</StatusIndicator>);
    const label = screen.getByText('Ready');
    expect(label).toHaveClass('font-mono', 'uppercase', 'text-success');
    expect(label.previousElementSibling).toHaveClass('size-3', 'bg-success');
    expect(label.previousElementSibling).toHaveAttribute('aria-hidden', 'true');
  });

  it('is a live region, so a label that changes is announced', () => {
    const { rerender } = render(<StatusIndicator tone="neutral">Checking</StatusIndicator>);
    const region = screen.getByRole('status');
    expect(region).toHaveTextContent('Checking');
    rerender(<StatusIndicator tone="ready">Connected</StatusIndicator>);
    expect(screen.getByRole('status')).toBe(region);
    expect(region).toHaveTextContent('Connected');
  });

  it('drops the live region with live={false}, inside a region that already announces', () => {
    render(
      <Alert tone="success">
        <StatusIndicator tone="ready" live={false}>
          Saved
        </StatusIndicator>
      </Alert>
    );
    expect(screen.getAllByRole('status')).toHaveLength(1);
    expect(screen.getByText('Saved').closest('[role="status"]')).toBe(screen.getByRole('status'));
  });
});
