import { describe, expect, it } from 'vitest';
import nextConfig from '../next.config';

type Rewrite = { source: string; destination: string };

describe('next.config rewrites', () => {
  it('serves the ChatGPT OAuth callback on the frontend port by proxying it to the backend', async () => {
    const rules = (await nextConfig.rewrites?.()) as Rewrite[];
    const callback = rules.find((rule) => rule.source === '/auth/callback');

    expect(callback?.destination).toMatch(/^https?:\/\/[^/]+\/auth\/callback$/);
  });
});

describe('next.config dev server', () => {
  // Without it, a page opened at http://127.0.0.1:3000 under `npm run dev` never
  // hydrates: its spinners turn forever and no button works.
  it('serves its scripts to a page opened at 127.0.0.1, not only localhost', () => {
    expect(nextConfig.allowedDevOrigins).toContain('127.0.0.1');
  });
});
