/**
 * Electron entry point: starts the local servers, then shows the app in one window.
 */

import { join } from 'node:path';

import { app, BrowserWindow, dialog, Menu, session, shell } from 'electron';

import { isAppUrl, isExternalUrl, isPermissionAllowed } from './config.mjs';
import { forkFrontend } from './frontend-process.mjs';
import { menuTemplate } from './menu.mjs';
import { startPdfRenderer } from './pdf-renderer.mjs';
import { startServers } from './servers.mjs';

const DEV_DOCK_ICON = join(import.meta.dirname, '..', 'assets', 'icon.png');

// Settles with the running servers, or with null when they could not start.
let serversStarted = null;
let stopping = false;
let stopped = false;
let mainWindow = null;

function openExternally(url) {
  if (isExternalUrl(url)) void shell.openExternal(url);
}

function limitPermissions(appOrigin) {
  const { defaultSession } = session;
  defaultSession.setPermissionRequestHandler((webContents, permission, callback, details) => {
    const url = details.requestingUrl ?? webContents.getURL();
    callback(isPermissionAllowed(permission, url, appOrigin));
  });
  defaultSession.setPermissionCheckHandler((_webContents, permission, requestingOrigin) =>
    isPermissionAllowed(permission, requestingOrigin, appOrigin)
  );
}

function createWindow(appOrigin) {
  const window = new BrowserWindow({
    width: 1360,
    height: 900,
    webPreferences: { contextIsolation: true, sandbox: true, nodeIntegration: false },
  });
  // The window only ever shows the app. Its own URLs opened in a new tab are file
  // downloads (the PDF fallback); anything else belongs in the system browser.
  window.webContents.setWindowOpenHandler(({ url }) => {
    if (isAppUrl(url, appOrigin)) window.webContents.downloadURL(url);
    else openExternally(url);
    return { action: 'deny' };
  });
  const keepInApp = (event, url) => {
    if (isAppUrl(url, appOrigin)) return;
    event.preventDefault();
    openExternally(url);
  };
  window.webContents.on('will-navigate', keepInApp);
  window.webContents.on('will-redirect', keepInApp);
  // A script can send the window to the empty page without either event above
  // firing, so it cannot be stopped; bring the app back instead.
  window.webContents.on('did-navigate', (_event, url) => {
    if (url === 'about:blank') void window.loadURL(appOrigin);
  });
  void window.loadURL(appOrigin);
  return window;
}

async function launch() {
  // A packaged app carries its icon. From a checkout the Dock would show Electron's.
  if (!app.isPackaged) app.dock?.setIcon(DEV_DOCK_ICON);
  Menu.setApplicationMenu(
    Menu.buildFromTemplate(
      menuTemplate({ isMac: process.platform === 'darwin', isPackaged: app.isPackaged })
    )
  );
  serversStarted = startServers({
    dataDir: join(app.getPath('userData'), 'data'),
    logsDir: app.getPath('logs'),
    forkFrontend,
    startPdfRenderer,
  }).catch((error) => {
    dialog.showErrorBox('Resume Matcher could not start', error.message);
    return null;
  });
  const servers = await serversStarted;
  if (!servers) {
    app.quit();
    return;
  }
  // Quit was asked for while the servers were starting.
  if (stopping) return;
  limitPermissions(servers.url);
  mainWindow = createWindow(servers.url);
}

if (!app.requestSingleInstanceLock()) {
  // Another copy already owns the data folder and the backend port.
  app.quit();
} else {
  app.on('second-instance', () => {
    if (!mainWindow) return;
    if (mainWindow.isMinimized()) mainWindow.restore();
    mainWindow.focus();
  });
  // The servers exist for the window, so closing it ends the app on every platform.
  app.on('window-all-closed', () => app.quit());
  // Quitting waits for a start that is still under way, so a server that is
  // just coming up is stopped too and does not keep the backend port.
  app.on('before-quit', (event) => {
    if (!serversStarted || stopped) return;
    event.preventDefault();
    if (stopping) return;
    stopping = true;
    void serversStarted
      .then((servers) => servers?.stop())
      .finally(() => {
        stopped = true;
        app.quit();
      });
  });
  for (const signal of ['SIGINT', 'SIGTERM']) {
    process.on(signal, () => app.quit());
  }
  void app.whenReady().then(launch);
}
