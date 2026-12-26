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
- **Data.** Resumes, settings and keys live in the app's user data folder (`~/Library/Application Support/Resume Matcher/data` on macOS), not in `apps/backend/data`. The backend does not read `apps/backend/.env`: configure the app from its Settings page.
- **Logs.** `backend.log` and `frontend.log` are in the system log folder (`~/Library/Logs/Resume Matcher` on macOS).
- **Links.** Pages outside the app open in the system browser.

What is done and what comes next is in [PLAN.md](PLAN.md).

## Checks

```sh
npm test
```
