# Resume Matcher desktop shell

An Electron window around the existing backend and frontend. It starts both on this machine, shows the app, and stops both when the window closes. This is the development shell: it runs from a checkout and is not yet packaged as an installer.

## Run it

```sh
(cd apps/backend && uv sync)
(cd apps/frontend && npm ci)
cd apps/desktop
npm ci
npm run build:frontend
npm start
```

Run `npm run build:frontend` again after a frontend change. It builds `apps/frontend` and copies the result to `build/frontend`.

## How it works

- **Backend.** `apps/backend/.venv` runs uvicorn on `127.0.0.1:47821`. The port is fixed because the frontend build writes its `/api` proxy target into the build output. [src/config.mjs](src/config.mjs) holds it for the build script and the shell. The backend starts through [src/backend_launcher.py](src/backend_launcher.py), which stops it if the app crashes or is force-quit.
- **Frontend.** The Next.js standalone server runs in an Electron utility process on `127.0.0.1:47822`. This port is fixed too: what the interface keeps in the browser's storage (drafts, notes, the interface language) belongs to the window's address. When either port is taken, the app says so and does not start.
- **PDFs.** The app prints them itself, in a hidden window, so an export starts no second browser. The backend sends each print job to an address only the two of them know ([src/pdf-listener.mjs](src/pdf-listener.mjs) takes the job, [src/pdf-renderer.mjs](src/pdf-renderer.mjs) prints it).
- **Data.** Resumes, settings and keys live in the app's user data folder (`~/Library/Application Support/Resume Matcher/data` on macOS), not in `apps/backend/data`. Configure the app from its Settings page: the backend does not read `apps/backend/.env`, and of the variables of the terminal the app was started from, the servers get only where programs and folders are, the language, and the proxy and certificate settings (the list is in [src/config.mjs](src/config.mjs)). A `DATABASE_URL` or `LLM_API_KEY` exported there does not reach the app.
- **Logs.** `backend.log` and `frontend.log` are in the system log folder (`~/Library/Logs/Resume Matcher` on macOS). Each start adds to them, under a line with the time. A log over 1 MB is set aside as `backend.log.1` or `frontend.log.1` at the next start. The backend's log has no line per request, because two of the app's addresses carry a secret.
- **Links.** Pages outside the app open in the system browser.
- **Closing.** Closing the window quits the app, and quitting stops both servers. With unsaved changes in the Builder the app asks first. When one of the servers ends by itself, the app says which and quits.

What is done and what comes next is in [PLAN.md](PLAN.md).

## Package it

```sh
npm run package
```

This builds the frontend, then `out/Resume Matcher-darwin-<arch>/Resume Matcher.app` with Electron Forge ([forge.config.mjs](forge.config.mjs)). `<arch>` is `arm64` on an Apple Silicon Mac and `x64` on an Intel one. Only `package.json` and `src/` go into the app's archive; `build/frontend` and the backend launcher are copied beside it.

The packaged app does not start yet, for two reasons. It has no Python runtime, and [src/servers.mjs](src/servers.mjs) still looks for the backend environment and the frontend build in the checkout. Both are in [PLAN.md](PLAN.md), items 9 and 11.

## Icon

The icon is drawn in [assets/icon.svg](assets/icon.svg). After changing it, run `npm run build:icon` on a Mac: it writes `assets/icon.icns` for the packaged app and `assets/icon.png` for the Dock when the app runs from a checkout. Commit all three.

## Checks

```sh
npm test
npm run test:app
```

`npm test` runs under plain Node and opens no window. The tests that start the real backend are skipped without `apps/backend/.venv`.

`npm run test:app` starts the app itself seven times, for a second or two each, so windows appear on the screen. Each start has a profile and a log folder of its own, with synthetic data, and touches nothing of an installed app. It needs what `npm start` needs and both ports free, so close the app first. Without one of these, every test is skipped and says why.
