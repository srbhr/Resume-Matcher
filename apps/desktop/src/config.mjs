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

// What a server takes over from the environment the app was started in: where
// programs, the home folder and temporary files are, the language, and how to
// reach the network. Compared in upper case, because Windows spells `Path` and
// `SystemRoot` and proxies are usually set in lower case.
const INHERITED = new Set([
  'PATH',
  'HOME',
  'USER',
  'LOGNAME',
  'SHELL',
  'TMPDIR',
  'TMP',
  'TEMP',
  'LANG',
  'LANGUAGE',
  'TZ',
  'HTTP_PROXY',
  'HTTPS_PROXY',
  'ALL_PROXY',
  'NO_PROXY',
  'SSL_CERT_FILE',
  'SSL_CERT_DIR',
  'REQUESTS_CA_BUNDLE',
  'NODE_EXTRA_CA_CERTS',
  // Windows. Python cannot open a socket without SystemRoot.
  'SYSTEMROOT',
  'SYSTEMDRIVE',
  'WINDIR',
  'COMSPEC',
  'PATHEXT',
  'USERPROFILE',
  'USERNAME',
  'HOMEDRIVE',
  'HOMEPATH',
  'APPDATA',
  'LOCALAPPDATA',
  'PROGRAMDATA',
  'PROGRAMFILES',
  'PROGRAMFILES(X86)',
]);
const INHERITED_PREFIXES = ['LC_', 'XDG_'];

/**
 * The part of the launching environment that is handed on to a server.
 *
 * Everything else stays behind. A terminal the app is started from may hold a
 * developer's settings for the web app, and the backend reads its settings from
 * the environment: DATABASE_URL would move the desktop app's data to that
 * database, LLM_API_KEY would spend that key. The desktop app is set up on its
 * Settings page. A `.env` file in its data folder is still read by the backend.
 */
function inheritedEnv(baseEnv) {
  return Object.fromEntries(
    Object.entries(baseEnv).filter(([name]) => {
      const upper = name.toUpperCase();
      return INHERITED.has(upper) || INHERITED_PREFIXES.some((prefix) => upper.startsWith(prefix));
    })
  );
}

/**
 * Environment of the backend: its data folder, its port, the address of the
 * print pages, and where the app prints them (`pdfRenderer`: `{ url, token }`).
 */
export function backendEnv(baseEnv, { dataDir, port, frontendPort, pdfRenderer }) {
  return {
    ...inheritedEnv(baseEnv),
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
    ...inheritedEnv(baseEnv),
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
