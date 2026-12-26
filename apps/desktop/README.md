# Resume Matcher desktop shell

An Electron window around the existing backend and frontend. It starts both on this machine, shows the app, and stops both when the window closes. This is the development shell: it runs from a checkout and is not yet packaged as an installer.

## Run it

```sh
(cd apps/backend && uv sync)
cd apps/desktop
npm ci
npm run build:frontend
npm start
```

Run `npm run build:frontend` again after a frontend change. It builds `apps/frontend` and copies the result to `build/frontend`.

## How it works

- **Backend.** `apps/backend/.venv` runs uvicorn on `127.0.0.1:47821`. The port is fixed because the frontend build writes its `/api` proxy target into the build output. [src/config.mjs](src/config.mjs) holds it for the build script and the shell. The backend starts through [src/backend_launcher.py](src/backend_launcher.py), which stops it if the app crashes or is force-quit.
- **Frontend.** The Next.js standalone server runs in an Electron utility process on a free loopback port.
- **PDFs.** The app prints them itself, in a hidden window, so an export starts no second browser. The backend sends each print job to an address only the two of them know ([src/pdf-renderer.mjs](src/pdf-renderer.mjs)).
- **Data.** Resumes, settings and keys live in the app's user data folder (`~/Library/Application Support/Resume Matcher/data` on macOS), not in `apps/backend/data`. The backend does not read `apps/backend/.env`: configure the app from its Settings page.
- **Logs.** `backend.log` and `frontend.log` are in the system log folder (`~/Library/Logs/Resume Matcher` on macOS).
- **Links.** Pages outside the app open in the system browser.

What is done and what comes next is in [PLAN.md](PLAN.md).

## Package it

```sh
npm run package
```

This builds `out/Resume Matcher-darwin-arm64/Resume Matcher.app` with Electron Forge ([forge.config.mjs](forge.config.mjs)). Only `package.json` and `src/` go into the app's archive; `build/frontend` and the backend launcher are copied beside it. The packaged app does not start yet, because it has no Python runtime: see [PLAN.md](PLAN.md).

## Icon

The icon is drawn in [assets/icon.svg](assets/icon.svg). After changing it, run `npm run build:icon` on a Mac: it writes `assets/icon.icns` for the packaged app and `assets/icon.png` for the Dock when the app runs from a checkout. Commit all three.

## Checks

```sh
npm test
```
