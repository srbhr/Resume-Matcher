/**
 * Ports, child-process environments and the window's navigation rules.
 * Nothing here touches the file system, the network or Electron.
 */

// The frontend build writes the /api proxy target into .next/routes-manifest.json,
// so the backend port is fixed when the frontend is built and cannot be chosen at
// launch. scripts/build-frontend.mjs and the launcher both read it from here.
export const BACKEND_PORT = 47821;
export const BACKEND_ORIGIN = backendOrigin(BACKEND_PORT);
// The window's address is fixed too. What the interface keeps in the browser's
// storage (drafts, notes, the interface language) belongs to that address, and a
// port chosen afresh at each launch left all of it behind.
export const FRONTEND_PORT = 47822;

function backendOrigin(port) {
  return `http://127.0.0.1:${port}`;
}

export function backendHealthUrl(port) {
  return `${backendOrigin(port)}/api/v1/health`;
}

export function frontendOrigin(port) {
  return `http://127.0.0.1:${port}`;
}

/**
 * Environment of the backend: its data folder, its port, the address of the
 * print pages, and where the app prints them (`pdfRenderer`: `{ url, token }`).
 */
export function backendEnv(baseEnv, { dataDir, port, frontendPort, pdfRenderer }) {
  return {
    ...baseEnv,
    DATA_DIR: dataDir,
    FRONTEND_BASE_URL: frontendOrigin(frontendPort),
    HOST: '127.0.0.1',
    PORT: String(port),
    PDF_RENDER_URL: pdfRenderer.url,
    PDF_RENDER_TOKEN: pdfRenderer.token,
  };
}

/** Environment of the Next.js server, which listens on loopback only. */
export function frontendEnv(baseEnv, { port, backendPort }) {
  return {
    ...baseEnv,
    NODE_ENV: 'production',
    NEXT_TELEMETRY_DISABLED: '1',
    HOSTNAME: '127.0.0.1',
    PORT: String(port),
    // Read at request time by the print pages, which fetch the backend server-side.
    BACKEND_ORIGIN: backendOrigin(backendPort),
  };
}

/** True when `url` is a page or endpoint of the app itself. */
export function isAppUrl(url, appOrigin) {
  return URL.canParse(url) && new URL(url).origin === appOrigin;
}

const EXTERNAL_PROTOCOLS = new Set(['http:', 'https:', 'mailto:']);

/**
 * What a page of the app may do without asking. Electron grants every permission
 * request unless told otherwise; the app only copies to and pastes from the clipboard.
 */
const APP_PERMISSIONS = new Set(['clipboard-read', 'clipboard-sanitized-write']);

export function isPermissionAllowed(permission, requestingUrl, appOrigin) {
  return APP_PERMISSIONS.has(permission) && isAppUrl(requestingUrl, appOrigin);
}

/** True when `url` may be handed to the system browser or mail program. */
export function isExternalUrl(url) {
  return URL.canParse(url) && EXTERNAL_PROTOCOLS.has(new URL(url).protocol);
}
