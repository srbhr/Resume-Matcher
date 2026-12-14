import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { act, fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { SwissGrid } from '@/components/home/swiss-grid';
import { ActionMenu } from '@/components/ui/action-menu';
import { PageFrame } from '@/components/ui/page-frame';
import { TILE_FILL } from '@/components/dashboard/tile-styles';

vi.mock('@/lib/i18n', () => ({
  useTranslations: () => ({ t: (key: string) => key }),
}));

const here = path.dirname(fileURLToPath(import.meta.url));
const globals = fs.readFileSync(path.resolve(here, '../app/(default)/css/globals.css'), 'utf8');
const uiSdkCss = fs.readFileSync(path.resolve(here, '../components/ui/ui-sdk.css'), 'utf8');

/** The declarations of the first rule whose selector list is exactly `selector`. */
function rule(css: string, selector: string): string {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const match = css.match(new RegExp(`(?:^|\\n)\\s*${escaped}\\s*\\{([^}]*)\\}`));
  if (!match) throw new Error(`no rule for ${selector}`);
  return match[1];
}

const DIALOGS = "dialog, [role='dialog'], [role='alertdialog']";
const ENTRANCES = [
  `.screen-content > :not(:has(.tile-cascade), ${DIALOGS})`,
  `.panel-swap > :not(${DIALOGS})`,
  `.tile-cascade > :not([data-entered], ${DIALOGS}) > *`,
];
const reducedMotion = globals.slice(globals.lastIndexOf('@media (prefers-reduced-motion: reduce)'));

describe('entrances (globals.css)', () => {
  it.each([
    [ENTRANCES[0], 'screen-enter', 200],
    [ENTRANCES[1], 'panel-enter', 150],
    [ENTRANCES[2], 'screen-enter', 200],
  ])('%s runs %s once, fast, on the app curve, filling backwards only', (selector, name, ms) => {
    const animation = rule(globals, selector).match(/animation:\s*([^;]+);/)![1];
    // backwards, never both or forwards: a filled end state would pin transform and
    // opacity over the element's own hover and press styles.
    expect(animation.split(/\s+/)).toEqual([name, `${ms}ms`, 'var(--ease-out-expo)', 'backwards']);
  });

  it('rises a screen 4px and only fades a panel, from nothing to its own state', () => {
    const screenFrom = globals.match(/@keyframes screen-enter\s*\{\s*from\s*\{([^}]*)\}/)![1];
    expect(screenFrom).toMatch(/opacity:\s*0;/);
    expect(screenFrom).toMatch(/transform:\s*translateY\(4px\);/);
    const panelFrom = globals.match(/@keyframes panel-enter\s*\{\s*from\s*\{([^}]*)\}/)![1];
    expect(panelFrom.trim()).toBe('opacity: 0;');
  });

  it('staggers the tiles with shrinking steps, and stops by 150ms', () => {
    const delays = [
      ...globals.matchAll(
        /\.tile-cascade > :nth-child\(([^)]+)\) > \*\s*\{\s*animation-delay:\s*(\d+)ms;/g
      ),
    ].map(([, , ms]) => Number(ms));
    expect(delays).toEqual([30, 55, 75, 95, 110, 125, 140, 150]);
    const steps = delays.slice(1).map((d, i) => d - delays[i]);
    steps.forEach((step, i) => i > 0 && expect(step).toBeLessThanOrEqual(steps[i - 1]));
  });

  // The same selectors, so the same specificity: a narrower one would win over "none".
  it('turns every entrance off under reduced motion', () => {
    const off = rule(reducedMotion, ENTRANCES.join(',\n    '));
    expect(off.trim()).toBe('animation: none;');
  });

  it('leaves a dialog rendered in place to its own motion', () => {
    for (const selector of ENTRANCES) expect(selector).toContain(DIALOGS);
  });
});

describe('entrances in the frames', () => {
  it('rises the parts of a page frame in', () => {
    render(
      <PageFrame>
        <p>content</p>
      </PageFrame>
    );
    expect(screen.getByText('content').parentElement).toHaveClass('screen-content');
  });

  it('cascades the dashboard tiles, the grid holding the cells', () => {
    render(
      <SwissGrid>
        <div data-testid="tile" />
      </SwissGrid>
    );
    expect(screen.getByTestId('tile').parentElement).toHaveClass('tile-cascade');
  });

  it('brings each tile in once: a tile that has come in is marked, and a re-sort leaves it', () => {
    render(
      <SwissGrid>
        <div data-testid="tile">
          <p data-testid="contents" />
        </div>
      </SwissGrid>
    );
    const tile = screen.getByTestId('tile');
    // jsdom has no AnimationEvent, so the end of an animation is a plain event carrying its name.
    const end = (animationName: string) =>
      act(() => {
        const event = Object.assign(new Event('animationend', { bubbles: true }), {
          animationName,
        });
        screen.getByTestId('contents').dispatchEvent(event);
      });
    end('panel-enter');
    expect(tile).not.toHaveAttribute('data-entered');
    end('screen-enter');
    expect(tile).toHaveAttribute('data-entered');
  });

  it('gives the dashboard one entrance: the part holding the tiles does not rise as well', () => {
    expect(ENTRANCES[0]).toContain(':not(:has(.tile-cascade), ');
  });

  it('fades a tile into its blue, rather than flashing it', () => {
    expect(TILE_FILL).toMatch(
      /(^| )transition-\[background-color,color,border-color\] duration-100( |$)/
    );
  });
});

describe('popups', () => {
  it('fades the action menu as the Select list does: 120ms in, 80ms out, never scaling', async () => {
    render(
      <ActionMenu
        label="More actions"
        items={[{ value: 'a', label: 'Duplicate' }]}
        onAction={() => {}}
      >
        <span aria-hidden="true">…</span>
      </ActionMenu>
    );
    fireEvent.click(screen.getByRole('button', { name: 'More actions' }));
    const menu = await screen.findByRole('menu');
    expect(menu).toHaveClass(
      'transition-opacity',
      'duration-120',
      'data-starting-style:opacity-0',
      'data-ending-style:opacity-0',
      'data-ending-style:duration-80'
    );
    expect(menu.className).not.toMatch(/scale/);
  });

  it('opens and closes a collapsible panel over its measured height', () => {
    const panel = rule(uiSdkCss, "[data-slot='collapsible-panel']");
    expect(panel).toMatch(/height:\s*var\(--collapsible-panel-height\);/);
    // Clipped 4px out, so a control at the edge keeps its 2px outline 2px off.
    expect(panel).toMatch(/overflow:\s*clip;/);
    expect(panel).toMatch(/overflow-clip-margin:\s*4px;/);
    expect(panel).toMatch(/height 200ms var\(--ease-out-expo\)/);
    expect(panel).toMatch(/opacity 200ms var\(--ease-out-expo\)/);
    expect(uiSdkCss).toMatch(
      /&:is\(\[data-starting-style\], \[data-ending-style\]\)\s*\{\s*height:\s*0;\s*opacity:\s*0;/
    );
  });
});
