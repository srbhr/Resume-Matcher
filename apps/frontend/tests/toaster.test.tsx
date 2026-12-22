import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { Toaster, toast } from '@/components/ui/toaster';

const i18n = vi.hoisted(() => ({ locale: 'en' }));
vi.mock('@/lib/i18n', () => ({
  useTranslations: () => ({ t: (key: string) => key, locale: i18n.locale }),
}));

function toastElement(text: string): HTMLElement {
  const element = screen.getByText(text).closest('[data-sonner-toast]');
  if (!(element instanceof HTMLElement)) throw new Error(`no toast holds "${text}"`);
  return element;
}

afterEach(() => {
  act(() => toast.dismiss());
  i18n.locale = 'en';
});

describe('Toaster', () => {
  it.each([
    ['en', 'ltr', 'right'],
    ['ar', 'rtl', 'left'],
  ])('in %s, stacks toasts %s in the bottom %s corner', async (locale, dir, side) => {
    i18n.locale = locale;
    render(<Toaster />);
    act(() => {
      toast.success('Saved');
    });

    const stack = (await screen.findByText('Saved')).closest('ol');
    expect(stack).toHaveAttribute('dir', dir);
    expect(stack).toHaveAttribute('data-x-position', side);
  });

  it('renders a toast unstyled by sonner, in the Swiss toast look', async () => {
    render(<Toaster />);
    act(() => {
      toast.success('Resume downloaded');
    });

    await screen.findByText('Resume downloaded');
    const element = toastElement('Resume downloaded');
    // data-styled="false" switches off every sonner rule that sets colour or shape.
    expect(element).toHaveAttribute('data-styled', 'false');
    expect(element).toHaveClass(
      'rounded-none',
      'border',
      'border-success',
      'bg-success-tint',
      'shadow-sw-default',
      'font-sans'
    );
    expect(element.className).not.toMatch(/rounded-(?!none)|shadow-(?!sw-)/);
    expect(screen.getByText('Resume downloaded')).toHaveClass('text-ink');
  });

  it.each([
    ['success', 'text-success', 'border-success'],
    ['error', 'text-destructive', 'border-destructive'],
    ['warning', 'text-warning-text', 'border-warning'],
    ['info', 'text-primary-text', 'border-primary'],
  ] as const)('gives a %s toast its colours, as an Alert has', async (type, colour, border) => {
    render(<Toaster />);
    act(() => {
      toast[type](`A ${type} toast`);
    });

    await screen.findByText(`A ${type} toast`);
    const element = toastElement(`A ${type} toast`);
    expect(element).toHaveAttribute('data-type', type);
    expect(element).toHaveClass(border);
    // The plain toast's colours stay off it: the stylesheet's order would pick one.
    expect(element).not.toHaveClass('border-ink');
    expect(element).not.toHaveClass('bg-white');
    const icon = element.querySelector('[data-icon] svg');
    expect(icon).toHaveClass(colour);
    expect(icon).toHaveAttribute('aria-hidden', 'true');
  });

  it('gives every button in a toast the Swiss control focus outline', async () => {
    render(<Toaster />);
    act(() => {
      toast('File removed', { action: { label: 'Undo', onClick: () => {} } });
    });
    await screen.findByText('File removed');

    const close = screen.getByRole('button', { name: 'common.dismissNotification' });
    const action = screen.getByRole('button', { name: 'Undo' });
    for (const button of [close, action]) {
      // Buttons focus with a 2px blue outline, offset 2 (a ring would replace a key's edge).
      expect(button).toHaveClass(
        'focus-visible:outline-2',
        'focus-visible:outline-offset-2',
        'focus-visible:outline-primary'
      );
    }
    // The close button matches the Dialog's: a ghost icon button with a 44px hit area.
    expect(close).toHaveClass('h-8', 'w-8', 'before:absolute');
    // The action button is a raised key like every other Button.
    expect(action).toHaveClass('key', 'key-primary');
  });

  it('labels the region and the close button in the UI language, and closes on click', async () => {
    render(<Toaster />);
    act(() => {
      toast.success('Resume downloaded');
    });
    await screen.findByText('Resume downloaded');

    expect(screen.getByRole('region', { name: /common\.notifications/ })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'common.dismissNotification' }));
    await waitFor(() => expect(screen.queryByText('Resume downloaded')).not.toBeInTheDocument());
  });
});
