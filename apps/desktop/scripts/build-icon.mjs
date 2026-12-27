// Draws assets/icon.svg into the files the app uses: assets/icon.png (512 px;
// the Dock picture when the app runs from a checkout) and assets/icon.icns
// (the packaged macOS app). Run it with `npm run build:icon`
// after changing the SVG. It needs macOS, for `iconutil`.

import { execFileSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

import { app, BrowserWindow } from 'electron';

// Before anything is written: icon.png alone would leave the two files out of step.
if (process.platform !== 'darwin') {
  console.error('build:icon needs macOS: icon.icns is written with iconutil.');
  process.exit(1);
}

const ASSETS = join(import.meta.dirname, '..', 'assets');
// What an .icns holds: each size once, and once at twice the density.
const ICONSET = [16, 32, 128, 256, 512].flatMap((points) => [
  { name: `icon_${points}x${points}.png`, pixels: points },
  { name: `icon_${points}x${points}@2x.png`, pixels: points * 2 },
]);

const scratch = mkdtempSync(join(tmpdir(), 'resume-matcher-icon-'));
app.setPath('userData', join(scratch, 'profile'));
app.dock?.hide();

/** Runs in the page: the SVG drawn at each size, from its shapes and not from a larger picture. */
async function drawSizes(svg, sizes) {
  const picture = new Image();
  picture.src = `data:image/svg+xml;base64,${btoa(svg)}`;
  await picture.decode();
  return sizes.map((pixels) => {
    const canvas = document.createElement('canvas');
    canvas.width = pixels;
    canvas.height = pixels;
    canvas.getContext('2d').drawImage(picture, 0, 0, pixels, pixels);
    return canvas.toDataURL('image/png').split(',')[1];
  });
}

async function build() {
  const svg = readFileSync(join(ASSETS, 'icon.svg'), 'utf8');
  const sizes = [...new Set(ICONSET.map(({ pixels }) => pixels))];
  const window = new BrowserWindow({ show: false });
  await window.loadURL('about:blank');
  const drawn = await window.webContents.executeJavaScript(
    `(${drawSizes})(${JSON.stringify(svg)}, ${JSON.stringify(sizes)})`
  );
  const png = new Map(sizes.map((pixels, index) => [pixels, Buffer.from(drawn[index], 'base64')]));

  writeFileSync(join(ASSETS, 'icon.png'), png.get(512));
  const iconset = join(scratch, 'icon.iconset');
  mkdirSync(iconset);
  for (const { name, pixels } of ICONSET) writeFileSync(join(iconset, name), png.get(pixels));
  execFileSync('iconutil', ['-c', 'icns', iconset, '-o', join(ASSETS, 'icon.icns')]);
}

void app.whenReady().then(async () => {
  let failed = false;
  try {
    await build();
    console.log(`Icon written to ${ASSETS}`);
  } catch (error) {
    failed = true;
    console.error(error);
  }
  app.once('quit', () => rmSync(scratch, { recursive: true, force: true }));
  app.exit(failed ? 1 : 0);
});
