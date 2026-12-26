# Desktop app: working list

What the Electron guides ask for, applied to this app, in the order we work through it. Tick an item when it is done and checked on a real launch.

Read on 2026-12-26, for Electron 45.8.2:

- [Security](https://www.electronjs.org/docs/latest/tutorial/security): the 20-point checklist. Numbers below as `S1`–`S20`.
- [Performance](https://www.electronjs.org/docs/latest/tutorial/performance): the 8-point checklist. Numbers below as `P1`–`P8`.
- [Fuses](https://www.electronjs.org/docs/latest/tutorial/fuses), [code signing](https://www.electronjs.org/docs/latest/tutorial/code-signing), [updates](https://www.electronjs.org/docs/latest/tutorial/updates) and [utilityProcess](https://www.electronjs.org/docs/latest/api/utility-process).

- For packaging: [application packaging](https://www.electronjs.org/docs/latest/tutorial/application-distribution), [ASAR archives](https://www.electronjs.org/docs/latest/tutorial/asar-archives), [ASAR integrity](https://www.electronjs.org/docs/latest/tutorial/asar-integrity), and from Electron Forge the [configuration](https://www.electronforge.io/config/configuration), [fuses plugin](https://www.electronforge.io/config/plugins/fuses), [macOS signing](https://www.electronforge.io/guides/code-signing/code-signing-macos), [Windows signing](https://www.electronforge.io/guides/code-signing/code-signing-windows) and [GitHub publisher](https://www.electronforge.io/config/publishers/github) pages. From Apple, [resolving common notarization issues](https://developer.apple.com/documentation/security/resolving-common-notarization-issues).

Not read yet: the packager's option reference (`extraResource`, `osxSign.optionsForFile`) and the page of each maker (DMG, ZIP, Squirrel). Read them when writing the Forge configuration.

## How the guides fit this app

Most Electron apps load their pages from files in the bundle. This one loads them from two local servers, which changes what the advice means:

- **The window is a plain browser tab.** It has no Node.js access, no preload script and no messages to the main process, so a script injected into a page gets no further than it would in Chrome. That covers most of the security list at once.
- **The risk moves to the loopback servers.** Any program on the machine can call `127.0.0.1:47821`. The web app has the same exposure today; the host guard stops a web page from reaching it through DNS rebinding, not a local program.
- **Speed is the servers and the PDF browser, not the shell.** Start-up was measured before changing anything (`P` list: "measure"): servers ready 1.1 s after launch, backend 0.5 s, frontend 0.2 s. The slowest and largest part is PDF export, which starts a second browser.
- **Fuses decide how the servers may run.** The guide says to switch off run-as-Node in a shipped app. The Next.js server therefore runs in a utility process, not through `ELECTRON_RUN_AS_NODE`.

## Done

Checked on 2026-12-26 by driving the real window with Playwright and by calling both servers. Not yet done by a person: the PDF save dialog, a link opening in the real system browser (the check recorded the call instead), and Cmd+C and Cmd+V in a text field since the menu was replaced. What the checks saw: the running app's Edit menu has undo, redo, cut, copy, paste and select-all; `webContents.paste()` fills a focused text field; clicking the Paste item from a script does not. That leaves the key shortcut itself unproven until someone presses it.

- [x] Window has context isolation and the sandbox, and no Node.js integration (`S2`, `S3`, `S4`).
- [x] No preload script and no IPC (`S17`, `S20`); no `file://` pages (`S18`).
- [x] Navigation, redirects and new windows stay inside the app. Other links open in the system browser, and only `http`, `https` and `mailto` (`S13`, `S14`, `S15`). The empty page `about:blank` cannot be stopped (no cancellable event fires for it), so the window reloads the app when it lands there.
- [x] Permissions are refused unless listed; the app gets clipboard read and write only (`S5`).
- [x] Next.js server runs in a utility process, so the `runAsNode` fuse can be off (`S19`).
- [x] Both servers listen on loopback only; a second copy of the app does not start; quitting ends every process, including the PDF browser, and waits for a start that is still under way.
- [x] A crash or force-quit of the app leaves nothing running. The backend starts through `src/backend_launcher.py`, which watches a pipe the app holds and stops the backend's process group when it closes. Checked with `kill -9` after a PDF export: backend, Next.js server and PDF browser gone in 0.5 s, port free, next launch healthy. Limit: the forced kill that follows the polite one only runs if the backend is still alive after 5 s, so a child process that ignored the polite signal would survive a crash. The backend's only children are the PDF browser, which does not.
- [x] Own menu (`P8`): application, File, Edit, View and Window. Developer tools only in a checkout; that branch is covered by a unit test, not by a packaged build, because there is none yet.
- [x] Electron is the current stable release (`S16`).
- [x] The build fetches no fonts or scripts from the internet at run time (`P6`).
- [x] No splash screen and no parallel start: at 1.1 s they would not be noticed (`P2`).

## Next, in the app

1. [ ] **Print PDFs with Electron's own browser.** The spike below says yes; what is left is a decision and the work.
2. [ ] **Content-Security-Policy** (`S7`). Neither the web app nor the desktop app sends one. Next.js inline scripts need nonces, so this belongs in `apps/frontend` and helps both.
3. [ ] **Loopback exposure** (`S1`). Decide whether the shell should give the backend a per-launch secret that every request must carry.
4. [ ] **ChatGPT sign-in returns to the app.** Today it finishes in the system browser and the app window has to be reloaded.
5. [ ] **Claude CLI provider.** An app started from Finder does not get the shell's `PATH`, so `claude` is not found.
6. [ ] **One data folder or two.** The CLI, MCP server and skill use `apps/backend/data`; the desktop app uses its own folder.
7. [ ] **Own frontend build folder.** `npm run build:frontend` leaves `apps/frontend/.next` proxying to the desktop port until the next normal build.
8. [ ] **Window tests in the repository.** The window's rules (permissions, links, pop-ups, the blank-page return, the menu) were checked with Playwright scripts kept outside the repository. `npm test` covers the helpers behind them, not the window. Playwright can drive Electron; the tests need the frontend build and the backend environment, so they need their own command.

### PDF spike (2026-12-26)

Question: can `webContents.printToPDF` in a hidden window replace Playwright and the second browser?

Method: the same print URLs rendered both ways from one running app. Playwright path: the backend's `/pdf` route, on the installed Chrome 159. Electron path: a hidden sandboxed window on Electron's Chromium 156, with the waits of `_render_page_to_pdf` (HTTP status, the `.resume-print` or print-error element, fonts ready), `preferCSSPageSize` off, and margins converted from millimetres to inches. Three synthetic resumes (one page, three to four pages, Arabic right-to-left), all ten templates, A4 and Letter: 60 pairs.

| Measured | Playwright + Chrome | Electron |
|---|---|---|
| Page count, page size and text of each page | reference | same in 60 of 60 pairs |
| Position of every text line (4,770 lines) | reference | identical, largest difference 0.000 pt |
| One render, median per resume | 181 to 194 ms | 134 to 152 ms |
| Four renders at once | 442 ms | 198 ms |

Page fit needs nothing more from the renderer: it counts the pages of the PDF that `render_resume_pdf` returns.

What it would remove from a packaged app: the `playwright` package (163 MB of the 695 MB environment) and the need for either an installed Chrome or Playwright's own Chromium download (about 210 MB). Today a machine without Chrome cannot export a PDF unless that download is shipped.

Not covered by the spike: the cover-letter print page, a resume with a photo, graphics compared pixel by pixel (only text was compared), Windows and Linux.

What the spike cannot decide:

- **A seam in the backend.** The web app, Docker, the CLI and the MCP server keep Playwright. One way: when an environment variable names a render address, `render_resume_pdf` posts the URL, page size, selector and margins there and gets the PDF back; the shell serves that address on loopback, accepts only its own origin's print URLs, and requires a per-launch secret. This changes `apps/backend`, so it needs the owner's yes.
- **Deadlines and the limit of four renders at once** live in `pdf.py` today and have to hold on the new path too.
- **CLI and MCP export on a desktop install.** They run outside the app. Either they keep needing Playwright, or they call the running app.

## Packaging

9. [ ] **Bundle the Python backend.** Compare PyInstaller (one folder, not one file: a single file unpacks on every start) with a relocatable Python plus the locked packages. The environment is 695 MB before trimming. `src/backend_launcher.py` is the entry script either way.
10. [ ] **Packager.** Electron Forge is the Electron team's toolchain: `packagerConfig` goes to `@electron/packager`, makers build the installers, publishers upload them. New dependencies (`@electron-forge/cli`, makers, `@electron-forge/plugin-fuses` with `@electron/fuses`): agree first.
11. [ ] **Layout.** Shell code inside `app.asar`; the frontend build and the Python runtime beside it as extra resources. The ASAR guide rules out the alternative: a working folder cannot be inside an archive, and `spawn` cannot run a binary from one.
12. [ ] **Fuses at package time**, through the Forge fuses plugin. Off: `runAsNode`, `nodeOptions`, `nodeCliInspect`, `grantFileProtocolExtraPrivileges`. On: `onlyLoadAppFromAsar` and `embeddedAsarIntegrityValidation` together (the second can be bypassed without the first; Forge 7.4.0 and later writes the archive's hash by itself; macOS and Windows only), and `cookieEncryption` (one-way).
13. [ ] **Signing, macOS.** Needs an Apple Developer Program membership and a Developer ID Application certificate. In Forge: `packagerConfig.osxSign` and `osxNotarize`, at the package step; notarization signs in with an App Store Connect API key or an app-specific password, from environment variables. Apple's rules apply to every binary in the bundle, so to the Python runtime and each compiled module in it: Developer ID signature, secure timestamp, hardened runtime, no `get-task-allow`. Check with `codesign -vvv --deep --strict`. Whether Python needs a hardened-runtime exception is to be found out on the first signed build.
14. [ ] **Signing, Windows.** Done at the make step. Azure Trusted Signing is the cheapest, but as of October 2025 it is open only to organizations in the US and Canada with three years of history and to individuals there. Otherwise a certificate from a certificate authority, whose key has had to live on hardware since June 2023.
15. [ ] **Updates.** `@electron-forge/publisher-github` uploads to GitHub Releases (a token with `contents: write`), and `update-electron-app` reads them through `update.electronjs.org`: free for a public repository, macOS and Windows only, macOS build signed. Needs a rule for schema revisions: an older build cannot open a newer database.
16. [ ] **Release workflow** per platform in CI.
17. [ ] **Windows and Linux run.** The Windows paths in `src/servers.mjs` and `src/backend_launcher.py` are untested.
18. [ ] **Electron upgrades.** Stay on a supported major, one major at a time, under the 48-hour rule.
