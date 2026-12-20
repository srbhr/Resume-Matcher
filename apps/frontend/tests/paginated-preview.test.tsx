import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { PaginatedPreview } from '@/components/preview/paginated-preview';
import { DEFAULT_TEMPLATE_SETTINGS } from '@/lib/types/template-settings';
import { PAGE_DIMENSIONS, mmToPx } from '@/lib/constants/page-dimensions';
import type { ResumeData } from '@/components/dashboard/resume-component';

const translate = vi.hoisted(() => vi.fn((key: string, _params?: { count: string }) => key));
vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t: translate }) }));
vi.mock('@/lib/context/language-context', () => ({
  useLanguage: () => ({ contentLanguage: 'en' }),
}));
const pagination = vi.hoisted(() => ({
  pages: [{ pageNumber: 1, contentOffset: 0, contentEnd: 0 }],
}));
// The real hook reads layout via document.fonts, which jsdom lacks.
vi.mock('@/components/preview/use-pagination', () => ({
  usePagination: () => ({
    pages: pagination.pages,
    totalContentHeight: 0,
    isCalculating: false,
  }),
}));

const ONE_PAGE = [{ pageNumber: 1, contentOffset: 0, contentEnd: 0 }];
const TWO_PAGES = [...ONE_PAGE, { pageNumber: 2, contentOffset: 900, contentEnd: 1200 }];
// A stand-in resume with a link, like the real templates render.
vi.mock('@/components/dashboard/resume-component', () => ({
  default: () => <a href="https://example.com">Portfolio</a>,
}));

// The scroll area is padded by 32px a side, so fit-to-width reserves 64px.
const PANEL_PADDING = 64;

/** What the toolbar's display windows read, as text (the zoom, the page count). */
const readouts = () =>
  Array.from(document.querySelectorAll('.readout')).map((readout) => readout.textContent);

describe('PaginatedPreview', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    pagination.pages = ONE_PAGE;
    translate.mockReset();
  });

  it('keeps the Arabic prefix before the page count', () => {
    pagination.pages = TWO_PAGES;
    translate.mockImplementation((key, params) =>
      key === 'preview.pageCountPlural' ? 'عدد الصفحات: ' + params?.count : key
    );
    render(<PaginatedPreview resumeData={{} as ResumeData} settings={DEFAULT_TEMPLATE_SETTINGS} />);
    expect(readouts()).toContain('عدد الصفحات:2');
  });

  it('keeps the off-screen measurement copy out of the tab order and the a11y tree', () => {
    const { container } = render(
      <PaginatedPreview resumeData={{} as ResumeData} settings={DEFAULT_TEMPLATE_SETTINGS} />
    );

    // aria-hidden alone would leave its links focusable; `inert` removes them from tab order.
    const measurement = container.querySelector('[aria-hidden="true"][inert]');
    expect(measurement).not.toBeNull();
    expect(measurement).toContainElement(
      container.querySelector('[aria-hidden="true"][inert] a') as HTMLElement
    );
  });

  it('parks the measurement copy before the start of the line, where no page scrolls to', () => {
    const { container } = render(
      <PaginatedPreview resumeData={{} as ResumeData} settings={DEFAULT_TEMPLATE_SETTINGS} />
    );

    // At left: -9999px an Arabic (right-to-left) page scrolls 9999px sideways to reach it.
    const measurement = container.querySelector('[aria-hidden="true"][inert]') as HTMLElement;
    expect(measurement).toHaveClass('-start-[9999px]');
    expect(measurement.style.left).toBe('');
  });

  describe('default zoom', () => {
    const renderAt = (clientWidth: number) => {
      // jsdom has no layout, so give the scroll area a width to fit against.
      vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(clientWidth);
      render(
        <PaginatedPreview resumeData={{} as ResumeData} settings={DEFAULT_TEMPLATE_SETTINGS} />
      );
    };

    it('opens at 85% when the panel is wide enough for the page', () => {
      renderAt(1400);

      expect(readouts()).toContain('85%');
    });

    it('still fits to width, below 85%, when the panel is narrower than the page', () => {
      const clientWidth = 500;
      renderAt(clientWidth);

      const fit =
        (clientWidth - PANEL_PADDING) /
        mmToPx(PAGE_DIMENSIONS[DEFAULT_TEMPLATE_SETTINGS.pageSize].width);
      expect(fit).toBeLessThan(0.85);
      expect(readouts()).toContain(`${Math.round(fit * 100)}%`);
      expect(readouts()).not.toContain('85%');
    });
  });

  describe('the page variant (resume viewer)', () => {
    const renderPage = (clientWidth: number) => {
      vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(clientWidth);
      return render(
        <PaginatedPreview
          resumeData={{} as ResumeData}
          settings={DEFAULT_TEMPLATE_SETTINGS}
          variant="page"
          action={<button type="button">Edit</button>}
        />
      );
    };
    const sheetScale = (container: HTMLElement) =>
      (container.querySelector('.bg-white.border-ink') as HTMLElement).style.transform;

    it('shows the pages at 105%, with no zoom or margin controls and no grey panel', () => {
      const { container } = renderPage(1400);

      expect(sheetScale(container)).toBe('scale(1.05)');
      expect(screen.queryByRole('button', { name: 'preview.zoomIn' })).toBeNull();
      expect(screen.queryByRole('button', { name: 'preview.zoomOut' })).toBeNull();
      expect(screen.queryByRole('switch', { name: 'preview.margins' })).toBeNull();
      expect(container.querySelector('.bg-panel-hover, .bg-panel')).toBeNull();
    });

    it('shrinks below 105% only when the page would not fit', () => {
      const { container } = renderPage(600);

      const scale = Number(sheetScale(container).match(/scale\(([\d.]+)\)/)?.[1]);
      expect(scale).toBeLessThan(1.05);
      expect(scale).toBeGreaterThan(0.4);
    });

    it('shows the page count with its action beside it, for one page too', () => {
      renderPage(1400);

      expect(screen.getByText('preview.pageCountSingular')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: 'Edit' })).toBeInTheDocument();
    });

    it('counts several pages with the plural label', () => {
      pagination.pages = TWO_PAGES;
      renderPage(1400);

      expect(screen.getByText('preview.pageCountPlural')).toBeInTheDocument();
      expect(screen.queryByText('preview.pageCountSingular')).toBeNull();
    });
  });

  it('refits when its own width changes, as when the builder split is dragged', () => {
    let width = 1400;
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockImplementation(() => width);
    const callbacks: Array<() => void> = [];
    vi.stubGlobal(
      'ResizeObserver',
      class {
        constructor(callback: () => void) {
          callbacks.push(callback);
        }
        observe() {}
        disconnect() {}
      }
    );
    try {
      render(
        <PaginatedPreview resumeData={{} as ResumeData} settings={DEFAULT_TEMPLATE_SETTINGS} />
      );
      expect(readouts()).toContain('85%');

      // The pane narrows without the window resizing: only the observer sees it.
      width = 500;
      act(() => callbacks.forEach((callback) => callback()));

      const fit =
        (width - PANEL_PADDING) / mmToPx(PAGE_DIMENSIONS[DEFAULT_TEMPLATE_SETTINGS.pageSize].width);
      expect(readouts()).toContain(`${Math.round(fit * 100)}%`);
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it('lays the first page on rules in mm at the sheet\u2019s zoom, and the next pages without', () => {
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(1400);
    pagination.pages = TWO_PAGES;
    const { container } = render(
      <PaginatedPreview resumeData={{} as ResumeData} settings={DEFAULT_TEMPLATE_SETTINGS} />
    );

    // One rule across the top of page 1 (A4, 210 mm) and one down its side (297 mm),
    // numbered every 50 mm; page 2 has none.
    const numbers = Array.from(container.querySelectorAll('svg text')).map((n) => n.textContent);
    expect(numbers).toEqual(['50', '100', '150', '200', '50', '100', '150', '200', '250']);
    const [top, side] = Array.from(container.querySelectorAll('svg')).filter((svg) =>
      svg.querySelector('text')
    );
    const { width, height } = PAGE_DIMENSIONS.A4;
    expect(top).toHaveAttribute('width', String(Math.round(width * mmToPx(1) * 0.85)));
    expect(side).toHaveAttribute('height', String(Math.round(height * mmToPx(1) * 0.85)));
    for (const rule of [top, side]) {
      expect(rule).toHaveAttribute('aria-hidden', 'true');
      expect(rule).toHaveClass('hidden', 'md:block', 'print:hidden');
    }
    // The rulers replace the first pair only when they are visible at md and up.
    const sheets = container.querySelectorAll('.bg-white.border-ink');
    const firstPageMarks = sheets[0].querySelectorAll(':scope > span.size-0');
    expect(firstPageMarks).toHaveLength(4);
    expect(firstPageMarks[0]).toHaveClass('md:hidden');
    expect(
      [...firstPageMarks].filter((mark) => !mark.classList.contains('md:hidden'))
    ).toHaveLength(3);
    expect(sheets[1].querySelectorAll(':scope > span.size-0')).toHaveLength(4);
    // Pale grey, so the eye stays on the sheet; no grid or hatch behind the pages.
    expect(top.querySelector('path')).toHaveClass('stroke-shade');
    expect(top.querySelector('text')).toHaveClass('fill-key-edge');
    expect(container.querySelector('pattern')).toBeNull();
  });

  it('shows the margin guides from a switch in the toolbar', () => {
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(1400);
    const { container } = render(
      <PaginatedPreview resumeData={{} as ResumeData} settings={DEFAULT_TEMPLATE_SETTINGS} />
    );
    const guides = () => container.querySelectorAll('.border-dashed, [style*="dashed"]');

    const margins = screen.getByRole('switch', { name: 'preview.margins' });
    expect(margins).toHaveAttribute('aria-checked', 'false');
    expect(guides()).toHaveLength(0);
    fireEvent.click(margins);
    expect(margins).toHaveAttribute('aria-checked', 'true');
    expect(guides()).toHaveLength(1);
  });

  it('keeps the builder panel unchanged: controls and 85% by default', () => {
    vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(1400);
    pagination.pages = TWO_PAGES;
    render(
      <PaginatedPreview
        resumeData={{} as ResumeData}
        settings={DEFAULT_TEMPLATE_SETTINGS}
        action={<button type="button">Edit</button>}
      />
    );

    expect(readouts()).toContain('85%');
    expect(screen.getByRole('button', { name: 'preview.zoomIn' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Edit' })).toBeNull();
  });
});
