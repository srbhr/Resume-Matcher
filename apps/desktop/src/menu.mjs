/**
 * The app's menus, as an Electron menu template. Free of Electron, so the
 * tests can read it.
 */

/**
 * The Edit menu must stay: on macOS the copy, cut, paste and undo shortcuts in
 * text fields come from its items. Developer tools are for a checkout only.
 */
export function menuTemplate({ isMac, isPackaged }) {
  const view = [
    { role: 'reload' },
    { type: 'separator' },
    { role: 'resetZoom' },
    { role: 'zoomIn' },
    { role: 'zoomOut' },
    { type: 'separator' },
    { role: 'togglefullscreen' },
  ];
  if (!isPackaged) view.push({ type: 'separator' }, { role: 'toggleDevTools' });
  return [
    ...(isMac ? [{ role: 'appMenu' }] : []),
    { role: 'fileMenu' },
    { role: 'editMenu' },
    { label: 'View', submenu: view },
    { role: 'windowMenu' },
  ];
}
