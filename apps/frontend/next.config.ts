import type { NextConfig } from 'next';

const BACKEND_ORIGIN = process.env.BACKEND_ORIGIN || 'http://127.0.0.1:8000';

// Request timeout (ms) for the API proxy. MUST match the backend's
// REQUEST_TIMEOUT_SECONDS and the client AbortController (lib/api/client.ts) —
// the shortest layer aborts first, so all three are driven by the same
// NEXT_PUBLIC_REQUEST_TIMEOUT_MS env var. Bounded to [30s, 30min].
const rawTimeoutMs = process.env.NEXT_PUBLIC_REQUEST_TIMEOUT_MS;
const parsedTimeoutMs = rawTimeoutMs ? Number(rawTimeoutMs) : NaN;
const REQUEST_TIMEOUT_MS = Number.isFinite(parsedTimeoutMs)
  ? Math.min(1_800_000, Math.max(30_000, parsedTimeoutMs))
  : 240_000;

const nextConfig: NextConfig = {
  output: 'standalone',
  // `npm run dev` serves its scripts only to pages opened at localhost; a page opened at
  // http://127.0.0.1:3000 never hydrates, so it shows its loading spinners forever and no
  // button works. Another host (a LAN address) needs adding here; the dev server's log names it.
  allowedDevOrigins: ['127.0.0.1'],
  turbopack: {
    // The `motion/react` entry (`import * as fm`) makes Turbopack keep all of framer-motion
    // whenever `m` is imported, which also defeats LazyMotion's lazy features chunk (+43 KB gzip
    // on product routes). The same API straight from `framer-motion` tree-shakes.
    resolveAlias: { 'motion/react': 'framer-motion' },
  },
  experimental: {
    proxyTimeout: REQUEST_TIMEOUT_MS,
    // Tree-shake barrel imports — saves ~200-800ms cold start per route
    optimizePackageImports: [
      'lucide-react',
      '@phosphor-icons/react',
      '@tiptap/react',
      '@tiptap/starter-kit',
      '@tiptap/extension-link',
      '@tiptap/extension-underline',
      '@dnd-kit/core',
      '@dnd-kit/sortable',
      '@dnd-kit/utilities',
    ],
  },
  async rewrites() {
    // Note: Next.js serves filesystem routes (app/api/) before rewrites.
    // Do not create app/api/ routes or they will shadow the backend proxy.
    return [
      {
        source: '/api/:path*',
        destination: `${BACKEND_ORIGIN}/api/:path*`,
      },
      {
        // Sign in with ChatGPT returns the browser to http://127.0.0.1:<port>/auth/callback
        // (a fixed path, loopback only). Serving it on the frontend port lets Docker, which
        // publishes only 3000, finish the flow. The backend still requires a loopback peer,
        // which is this proxy.
        source: '/auth/callback',
        destination: `${BACKEND_ORIGIN}/auth/callback`,
      },
      {
        source: '/docs',
        destination: `${BACKEND_ORIGIN}/docs`,
      },
      {
        source: '/redoc',
        destination: `${BACKEND_ORIGIN}/redoc`,
      },
      {
        source: '/openapi.json',
        destination: `${BACKEND_ORIGIN}/openapi.json`,
      },
    ];
  },
};

export default nextConfig;
