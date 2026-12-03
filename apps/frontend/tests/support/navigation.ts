import { vi } from 'vitest';

/**
 * A `next/navigation` double for page specs. It imports nothing from the app, so
 * `vi.mock('next/navigation', async () => (await import('./support/navigation')).navigation)`
 * can load it while the app is still importing `next/navigation`.
 */

/** The query string the page reads. Change `search`, then rerender, to switch document. */
export const route = { search: 'id=res-1' };
export const router = { push: vi.fn(), replace: vi.fn(), back: vi.fn() };
// Like Next's, the params keep their identity until the URL changes, so an effect
// keyed on them doesn't run again on every render.
let params = { search: '', value: new URLSearchParams() };
export const navigation = {
  useSearchParams: () => {
    if (params.search !== route.search) {
      params = { search: route.search, value: new URLSearchParams(route.search) };
    }
    return params.value;
  },
  useRouter: () => router,
  usePathname: () => '/builder',
};
