import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { ToggleSwitch } from '@/components/ui/toggle-switch';

vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t: (key: string) => key }) }));

afterEach(() => {
  delete (navigator as { vibrate?: unknown }).vibrate;
});

it('gives a short vibration as it flips, where the phone can', () => {
  const vibrate = vi.fn();
  Object.defineProperty(navigator, 'vibrate', { value: vibrate, configurable: true });
  const onCheckedChange = vi.fn();
  render(<ToggleSwitch checked={false} onCheckedChange={onCheckedChange} label="Cover letter" />);
  fireEvent.click(screen.getByRole('switch', { name: 'Cover letter' }));
  expect(onCheckedChange).toHaveBeenCalledWith(true);
  expect(vibrate).toHaveBeenCalledTimes(1);
  // A tick, not a buzz.
  expect(vibrate).toHaveBeenCalledWith(8);
});
