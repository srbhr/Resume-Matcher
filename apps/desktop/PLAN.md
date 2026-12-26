# Desktop app: working list

What the Electron guides ask for, applied to this app, in the order we work through it. Tick an item when it is done and checked on a real launch.

Read on 2026-12-26, for Electron 45.8.2:

- [Security](https://www.electronjs.org/docs/latest/tutorial/security): the 20-point checklist. Numbers below as `S1`–`S20`.
- [Performance](https://www.electronjs.org/docs/latest/tutorial/performance): the 8-point checklist. Numbers below as `P1`–`P8`.
- [Fuses](https://www.electronjs.org/docs/latest/tutorial/fuses), [code signing](https://www.electronjs.org/docs/latest/tutorial/code-signing), [updates](https://www.electronjs.org/docs/latest/tutorial/updates) and [utilityProcess](https://www.electronjs.org/docs/latest/api/utility-process).

Not read yet: the Electron Forge, ASAR and application-packaging pages. Read them before starting items 10 to 12.

## How the guides fit this app

Most Electron apps load their pages from files in the bundle. This one loads them from two local servers, which changes what the advice means:

- **The window is a plain browser tab.** It has no Node.js access, no preload script and no messages to the main process, so a script injected into a page gets no further than it would in Chrome. That covers most of the security list at once.
- **The risk moves to the loopback servers.** Any program on the machine can call `127.0.0.1:47821`. The web app has the same exposure today; the host guard stops a web page from reaching it through DNS rebinding, not a local program.
- **Speed is the servers and the PDF browser, not the shell.** Start-up was measured before changing anything (`P` list: "measure"): servers ready 1.1 s after launch, backend 0.5 s, frontend 0.2 s. The slowest and largest part is PDF export, which starts a second browser.
- **Fuses decide how the servers may run.** The guide says to switch off run-as-Node in a shipped app. The Next.js server therefore runs in a utility process, not through `ELECTRON_RUN_AS_NODE`.

## Done

Checked on 2026-12-26 by driving the real window with Playwright and by calling both servers. Not yet seen by a person: the PDF save dialog, and a link opening in the real system browser (the check recorded the call instead).

- [x] Window has context isolation and the sandbox, and no Node.js integration (`S2`, `S3`, `S4`).
- [x] No preload script and no IPC (`S17`, `S20`); no `file://` pages (`S18`).
- [x] Navigation, redirects and new windows stay inside the app. Other links open in the system browser, and only `http`, `https` and `mailto` (`S13`, `S14`, `S15`). Known gap: a script can still send the window to `about:blank`, an empty page.
- [x] Permissions are refused unless listed; the app gets clipboard read and write only (`S5`).
- [x] Next.js server runs in a utility process, so the `runAsNode` fuse can be off (`S19`).
- [x] Both servers listen on loopback only; a second copy of the app does not start; quitting ends every process, including the PDF browser, and waits for a start that is still under way.
- [x] Electron is the current stable release (`S16`).
- [x] The build fetches no fonts or scripts from the internet at run time (`P6`).
- [x] No splash screen and no parallel start: at 1.1 s they would not be noticed (`P2`).

## Next, in the app

0. [ ] **Recover from a crash.** If the app is force-quit, the backend keeps running and holds port 47821, so the next launch fails with "port in use". Record the backend's process id in the data folder and, when the port is busy, stop that process only if it is the one listening.
1. [ ] **Print PDFs with Electron's own browser** (spike first). `webContents.printToPDF` on the `/print` routes could replace Playwright and the second Chrome: about 160 MB less to ship, and preview and export on one engine. `render_resume_pdf` has 6 callers and its own page-fit measuring and deadlines, so compare output against `tests/integration/test_pdf_page_breaks.py` before deciding.
2. [ ] **Content-Security-Policy** (`S7`). Neither the web app nor the desktop app sends one. Next.js inline scripts need nonces, so this belongs in `apps/frontend` and helps both.
3. [ ] **Loopback exposure** (`S1`). Decide whether the shell should give the backend a per-launch secret that every request must carry.
4. [ ] **App menu** (`P8`). Our own menu: keep the Edit items (copy and paste need them on macOS), drop the developer tools from shipped builds.
5. [ ] **ChatGPT sign-in returns to the app.** Today it finishes in the system browser and the app window has to be reloaded.
6. [ ] **Claude CLI provider.** An app started from Finder does not get the shell's `PATH`, so `claude` is not found.
7. [ ] **One data folder or two.** The CLI, MCP server and skill use `apps/backend/data`; the desktop app uses its own folder.
8. [ ] **Own frontend build folder.** `npm run build:frontend` leaves `apps/frontend/.next` proxying to the desktop port until the next normal build.

## Packaging

9. [ ] **Bundle the Python backend.** Compare PyInstaller (one folder, not one file: a single file unpacks on every start) with a relocatable Python plus the locked packages. The environment is 695 MB before trimming.
10. [ ] **Packager.** Electron Forge is the Electron team's toolchain (packaging, macOS signing, notarization, fuses). New dependencies: agree first.
11. [ ] **Layout.** Shell code inside `app.asar`; the frontend build and the Python runtime beside it as extra resources (the Next.js server changes into its own folder and cannot run from the archive).
12. [ ] **Fuses at package time.** Off: `runAsNode`, `nodeOptions`, `nodeCliInspect`, `grantFileProtocolExtraPrivileges`. On: `onlyLoadAppFromAsar`, `embeddedAsarIntegrityValidation`, `cookieEncryption` (one-way).
13. [ ] **Signing.** macOS: Developer ID and notarization, every bundled binary included. Windows: Azure Artifact Signing, or an EV certificate.
14. [ ] **Updates.** `update.electronjs.org` fits (public GitHub repository, GitHub Releases, signed macOS build); macOS and Windows only. Needs a rule for schema revisions: an older build cannot open a newer database.
15. [ ] **Release workflow** per platform in CI.
16. [ ] **Windows and Linux run.** The Windows paths in `src/servers.mjs` are untested.
17. [ ] **Electron upgrades.** Stay on a supported major, one major at a time, under the 48-hour rule.
