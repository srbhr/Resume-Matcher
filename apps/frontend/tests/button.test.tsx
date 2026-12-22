import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import Link from 'next/link';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Button, buttonClass, type ButtonSize, type ButtonVariant } from '@/components/ui/button';

const VARIANTS: ButtonVariant[] = [
  'default',
  'destructive',
  'outline-destructive',
  'success',
  'warning',
  'outline',
  'secondary',
  'ghost',
  'link',
];
const SIZES: ButtonSize[] = ['default', 'sm', 'lg', 'icon', 'icon-sm', 'icon-xs'];

// The key's look lives in hardware.css; read the rule a selector gets there.
const HARDWARE = fs
  .readFileSync(
    path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../app/(default)/css/hardware.css'),
    'utf8'
  )
  .replace(/\/\*[\s\S]*?\*\//g, '');
const rule = (selector: string) => {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const match = HARDWARE.match(new RegExp(`(?:^|[},])\\s*${escaped}\\s*\\{([^}]*)\\}`));
  if (!match) throw new Error(`${selector} must be a rule of its own in hardware.css`);
  return match[1];
};
const KEYS: ButtonVariant[] = [
  'default',
  'destructive',
  'outline-destructive',
  'success',
  'warning',
  'outline',
  'secondary',
];

describe('Button', () => {
  it('gives warning buttons ink text (white on orange is 2.8:1)', () => {
    expect(buttonClass({ variant: 'warning' }).split(' ')).toContain('key-warning');
    expect(buttonClass({ variant: 'warning' })).not.toContain('text-white');
    expect(rule('.key-warning')).toMatch(/color:\s*var\(--sw-ink\)/);
  });

  it('draws every non-flat variant as a raised key, and ghost and link flat', () => {
    for (const variant of KEYS) expect(buttonClass({ variant }).split(' ')).toContain('key');
    for (const variant of ['ghost', 'link'] as const) {
      expect(buttonClass({ variant }).split(' ')).not.toContain('key');
      expect(buttonClass({ variant })).toContain('shadow-none');
    }
    // No utility may overwrite the key's edge (a box-shadow) or its 3px corners.
    for (const variant of KEYS) {
      expect(buttonClass({ variant })).not.toMatch(/(?:^|\s)(?:shadow-|ring-|rounded-)/);
    }
  });

  it('styles a link exactly like a button', () => {
    render(
      <Link href="/dashboard" className={buttonClass({ variant: 'outline', size: 'sm' })}>
        Back
      </Link>
    );
    expect(screen.getByRole('link', { name: 'Back' })).toHaveClass('key', 'h-8');
  });

  it('keeps a key drawn as a link out of the link colour reset', () => {
    // globals.css resets link colour with a selector that out-ranks `.key-primary` in the
    // same layer, so without the exclusion a blue key inside blue text loses its label.
    const globals = fs.readFileSync(
      path.resolve(
        path.dirname(fileURLToPath(import.meta.url)),
        '../app/(default)/css/globals.css'
      ),
      'utf8'
    );
    expect(globals).toMatch(/a:not\(\[data-slot\], \.key\)\s*\{\s*color: inherit;/);
    expect(rule('.key-primary')).toMatch(/color:\s*var\(--sw-white\)/);
  });

  it('has compact icon sizes with an expanded hit area', () => {
    render(<Button size="icon-sm" aria-label="Edit" />);
    expect(screen.getByRole('button', { name: 'Edit' })).toHaveClass(
      'h-8',
      'w-8',
      'before:-inset-1.5'
    );
  });

  it('offers an outline-destructive variant', () => {
    expect(buttonClass({ variant: 'outline-destructive' })).toContain('text-destructive');
    const classes = buttonClass({ variant: 'outline-destructive' }).split(' ');
    expect(classes).toEqual(
      expect.arrayContaining([
        'border-destructive',
        'disabled:border-key-edge',
        'disabled:text-ink-soft',
        'aria-disabled:border-key-edge',
        'aria-disabled:text-ink-soft',
      ])
    );
  });

  it('stands every key on a sharp, see-through under-edge down and to the right, like the house shadows', () => {
    // The first rule in the layer, so read it directly.
    const key = HARDWARE.match(/\.key\s*\{([^}]*)\}/)?.[1];
    expect(key).toMatch(/\b3px 3px 1px rgb\(21 38 65 \/ 0\.36\)/);
    // No variant brings back a coloured edge of its own.
    expect(HARDWARE).not.toMatch(/--key-edge/);
    expect(rule('.key:active,\n  .key[data-pressed]')).toMatch(
      /transform:\s*translate\(2px, 2px\)/
    );
  });

  it('sends a disabled key down and flat in ground and ink-soft, not a faded colour', () => {
    const disabled = rule(".key:disabled,\n  .key[aria-disabled='true']");
    expect(disabled).toMatch(/transform:\s*translate\(2px, 2px\)/);
    expect(disabled).toMatch(/background-image:\s*none/);
    expect(disabled).toMatch(/background-color:\s*var\(--sw-ground\)/);
    expect(disabled).toMatch(/color:\s*var\(--sw-ink-soft\)/);
    expect(disabled).not.toMatch(/opacity/);
    for (const variant of KEYS) expect(buttonClass({ variant })).not.toContain('disabled:opacity');
    // Ghost and link have no key to send down, so they keep the plain fade.
    expect(buttonClass({ variant: 'ghost' })).toContain('disabled:opacity-50');
  });

  it('keeps disabled buttons inert', () => {
    expect(buttonClass()).toContain('disabled:pointer-events-none');
  });

  it('uses one focus outline, never a ring (a ring would replace the key edge)', () => {
    for (const variant of VARIANTS) {
      const classes = buttonClass({ variant });
      expect(classes).toContain('focus-visible:outline-2');
      expect(classes).toContain('focus-visible:outline-primary');
      expect(classes).not.toContain('focus-visible:ring');
    }
  });

  it('never uses raw palette shades, hex, or eased durations', () => {
    for (const variant of VARIANTS) {
      for (const size of SIZES) {
        expect(buttonClass({ variant, size })).not.toMatch(
          /-(?:blue|red|green|orange|gray)-\d|\[#|duration-|ease-out\b/
        );
      }
    }
  });
});
