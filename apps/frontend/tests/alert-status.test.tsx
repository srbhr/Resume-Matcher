import fs from 'node:fs';
import path from 'node:path';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Alert } from '@/components/ui/alert';
import { StatusIndicator } from '@/components/ui/status-indicator';

describe('Alert', () => {
  it.each([
    ['error', 'alert'],
    ['warning', 'alert'],
    ['success', 'status'],
    ['info', 'status'],
  ] as const)('%s uses role=%s and carries its tone on a round mark', (tone, role) => {
    render(
      <Alert tone={tone} title="Heads up">
        Body
      </Alert>
    );
    const alert = screen.getByRole(role);
    expect(alert).toHaveClass('notice', 'notice-card', 'shadow-sw-nested');
    expect(alert).toHaveAttribute('data-tone', tone);
    // The card is white for every tone: no tint, no coloured border.
    expect(alert.className).not.toMatch(/-tint|border-(warning|destructive|success|primary)/);
    expect(alert.querySelector('.tone-mark')).toHaveAttribute('data-tone', tone);
    // The icon only repeats the tone; the text says it.
    expect(alert.querySelector('svg')).toHaveAttribute('aria-hidden', 'true');
  });

  it('draws the pictogram inside the mark, which is hidden from screen readers', () => {
    render(<Alert tone="warning" title="Setup required" />);
    const mark = screen.getByRole('alert').querySelector('.tone-mark')!;
    expect(mark).toHaveAttribute('aria-hidden', 'true');
    expect(mark.querySelector('svg')).not.toBeNull();
    expect(screen.getByText('Setup required')).toHaveClass('font-bold', 'text-ink');
  });
});

describe('the alert card (hardware.css)', () => {
  const css = fs
    .readFileSync(path.resolve(__dirname, '../app/(default)/css/hardware.css'), 'utf8')
    .replace(/\/\*[\s\S]*?\*\//g, '');
  const rule = (selector: string) =>
    css.match(
      new RegExp(`${selector.replace(/[.*+?^${}()|[\]\\'=]/g, '\\$&')}\\s*\\{([^}]*)\\}`)
    )![1];

  it('is white for every tone, and the round mark carries the colour', () => {
    expect(rule('.notice-card')).toMatch(/background-color:\s*var\(--sw-white\)/);
    expect(rule('.tone-mark')).toMatch(/border-radius:\s*50%/);
    expect(rule('.tone-mark')).toMatch(/background-color:\s*var\(--sw-primary\)/);
    expect(rule(".tone-mark[data-tone='success']")).toMatch(/var\(--sw-success\)/);
    expect(rule(".tone-mark[data-tone='error']")).toMatch(/var\(--sw-destructive\)/);
  });

  it('puts ink, not white, on the orange mark', () => {
    const warning = rule(".tone-mark[data-tone='warning']");
    expect(warning).toMatch(/background-color:\s*var\(--sw-warning\)/);
    expect(warning).toMatch(/color:\s*var\(--sw-ink\)/);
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
