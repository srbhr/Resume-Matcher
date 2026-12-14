import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { PanelHeader } from '@/components/ui/panel-header';
import { EmptyState } from '@/components/ui/empty-state';

describe('PanelHeader', () => {
  it('encodes the panel role in the square colour', () => {
    render(<PanelHeader tone="output" title="Preview" />);
    const heading = screen.getByRole('heading', { level: 2, name: 'Preview' });
    expect(heading).toHaveClass('font-mono', 'text-xs', 'uppercase');
    expect(heading.previousElementSibling).toHaveClass('size-3', 'bg-success');
  });

  it('renders actions in the right-hand slot', () => {
    render(
      <PanelHeader title="Editor">
        <button>Save</button>
      </PanelHeader>
    );
    expect(screen.getByRole('button', { name: 'Save' })).toBeInTheDocument();
  });
});

describe('PanelHeader actions slot', () => {
  it('renders a numeric 0 inside the slot instead of a bare 0 beside it', () => {
    const { container } = render(<PanelHeader title="Queue">{0}</PanelHeader>);
    const slot = screen.getByText('0');
    expect(slot).toHaveClass('flex', 'shrink-0');
    expect(slot.parentElement).toBe(container.firstElementChild);
  });

  it.each([[null], [undefined], [false]])('renders no slot for %s', (children) => {
    const { container } = render(<PanelHeader title="Queue">{children}</PanelHeader>);
    expect(container.firstElementChild?.children).toHaveLength(1);
  });
});

describe('EmptyState', () => {
  it('is left-aligned with no icon tile and at most one action', () => {
    const { container } = render(
      <EmptyState
        title="No entries"
        description="Add your first role."
        action={<button>Add</button>}
      />
    );
    const root = container.firstChild as HTMLElement;
    expect(root).toHaveClass('items-start', 'text-start');
    expect(root.className).not.toMatch(/text-center|justify-center/);
    expect(screen.getByText('No entries')).toHaveClass('font-mono', 'uppercase');
    expect(screen.getByText('Add your first role.')).toHaveClass('max-w-[60ch]');
  });

  it('has a framed variant for empty list slots', () => {
    const { container } = render(<EmptyState variant="framed" title="Empty" />);
    expect(container.firstChild).toHaveClass('border', 'border-dashed', 'border-steel', 'bg-paper');
  });

  it("points the field's arrows along the line, so they turn left right to left", () => {
    const { container } = render(<EmptyState variant="field" title="Empty" />);
    expect(container.querySelector('svg')).toHaveAttribute('data-rtl-mirror');
  });
});
