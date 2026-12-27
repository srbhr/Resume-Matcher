# Desktop app: working list

What the Electron guides ask for, applied to this app, in the order we work through it. Tick an item when it is done and checked on a real launch.

Read on 2026-12-26, for Electron 45.8.2:

- [Security](https://www.electronjs.org/docs/latest/tutorial/security): the 20-point checklist. Numbers below as `S1`–`S20`.
- [Performance](https://www.electronjs.org/docs/latest/tutorial/performance): the 8-point checklist. Numbers below as `P1`–`P8`.
- [Fuses](https://www.electronjs.org/docs/latest/tutorial/fuses), [code signing](https://www.electronjs.org/docs/latest/tutorial/code-signing), [updates](https://www.electronjs.org/docs/latest/tutorial/updates) and [utilityProcess](https://www.electronjs.org/docs/latest/api/utility-process).

- For packaging: [application packaging](https://www.electronjs.org/docs/latest/tutorial/application-distribution), [ASAR archives](https://www.electronjs.org/docs/latest/tutorial/asar-archives), [ASAR integrity](https://www.electronjs.org/docs/latest/tutorial/asar-integrity), and from Electron Forge the [configuration](https://www.electronforge.io/config/configuration), [fuses plugin](https://www.electronforge.io/config/plugins/fuses), [macOS signing](https://www.electronforge.io/guides/code-signing/code-signing-macos), [Windows signing](https://www.electronforge.io/guides/code-signing/code-signing-windows) and [GitHub publisher](https://www.electronforge.io/config/publishers/github) pages. From Apple, [resolving common notarization issues](https://developer.apple.com/documentation/security/resolving-common-notarization-issues).

The Forge configuration is written ([forge.config.mjs](forge.config.mjs)) and uses `extraResource` and the ZIP maker. Still to read before a release: `osxSign.optionsForFile` in the packager's option reference, for signing (item 13), and the pages of the makers that Windows and Linux need (item 17).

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
- [x] Both servers listen on loopback only; a second copy of the app does not start; quitting ends every process, including the PDF browser, and waits for a start that is still under way. A server has 8 s to end before it is killed, and the quit goes on after 10 s whatever a stop reports (`stopAll` in `src/servers.mjs`). What still runs then ends with the app: the backend through its launcher, the Next.js server as a child of Electron. That last step has not been seen: the test for the deadline uses a stand-in stop that never returns.
- [x] A crash or force-quit of the app leaves nothing running. The backend starts through `src/backend_launcher.py`, which watches a pipe the app holds and stops the backend's process group when it closes. Checked with `kill -9` after a PDF export: backend, Next.js server and PDF browser gone in 0.5 s, port free, next launch healthy. Since the review round (below) the launcher kills its process group outright when the pipe closes, so a child process that ignores the polite signal no longer survives a crash; a test in `tests/servers.test.mjs` starts one. Not on Windows, which has no process groups (item 17).
- [x] Own menu (`P8`): application, File, Edit, View and Window. Developer tools only in a checkout; that branch is covered by a unit test, not by a packaged build, because there is none yet.
- [x] Electron is the current stable release (`S16`).
- [x] The build fetches no fonts or scripts from the internet at run time (`P6`).
- [x] The two servers start together and are asked every 25 ms whether they answer (`P2`). Launch to the largest paint went from 1,155 ms to about 0.8 s. No splash screen: under a second it would not be noticed.
- [x] PDFs are printed by Electron's own browser, so an export starts no second browser. See "PDF printing through the app" below.
- [x] App icon: the logo in white on a blue tile, drawn in `assets/icon.svg` and built by `npm run build:icon`. macOS only so far; Windows needs an `.ico` (item 17).
- [x] `npm run package` builds the app with Electron Forge, shell code in an archive and the fuses set. See "Packaging". The packaged app cannot start yet: it has no Python (item 9) and looks for its servers in the checkout (item 11).

## Next, in the app

1. [x] **Print PDFs with Electron's own browser.** Done on 2026-12-26; what is left is listed under "PDF printing through the app".
2. [ ] **Content-Security-Policy** (`S7`). Neither the web app nor the desktop app sends one. Next.js inline scripts need nonces, so this belongs in `apps/frontend` and helps both.
3. [ ] **Loopback exposure** (`S1`). Decide whether the shell should give the backend a per-launch secret that every request must carry.
4. [ ] **ChatGPT sign-in returns to the app.** Today it finishes in the system browser and the app window has to be reloaded.
5. [ ] **Claude CLI provider.** An app started from Finder does not get the shell's `PATH`, so `claude` is not found.
6. [ ] **One data folder or two.** The CLI, MCP server and skill use `apps/backend/data`; the desktop app uses its own folder.
7. [ ] **Own frontend build folder.** `npm run build:frontend` leaves `apps/frontend/.next` proxying to the desktop port until the next normal build.
8. [ ] **Window tests in the repository.** Partly done. `npm run test:app` ([app-tests/](app-tests/)) starts the app itself in Electron, with the real backend and the built interface, and runs a scenario in its main process. It needs no Playwright and no new package. Seven tests: storage across a restart, a quit with unsaved changes, a PDF export, closing during a print, a server that ends, a launch that throws, and a link no program opens. `startServers` has tests too ([tests/start-servers.test.mjs](tests/start-servers.test.mjs)), now that its ports and commands can be passed in. Left: the window's rules (permissions, links that stay inside, pop-ups, the blank-page return, the menu) were checked with Playwright scripts kept outside the repository and have no test here yet, and no test looks at the pages of a printed PDF.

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

Not covered by the spike: the cover-letter print page and a resume with a photo (both checked since, below), graphics compared pixel by pixel (only text was compared), Windows and Linux.

### PDF printing through the app (2026-12-26)

The shell listens on a loopback port of its own and gives the backend that address and a token for this launch (`PDF_RENDER_URL`, `PDF_RENDER_TOKEN`). With the address set, `render_resume_pdf` in `apps/backend/app/pdf.py` posts the page address, page size, selector and margins there and gets the PDF back. Without it, as in the web app, Docker, the CLI and the MCP server, nothing changes: Playwright renders.

- **What the shell accepts** ([src/pdf-listener.mjs](src/pdf-listener.mjs) takes the request, [src/pdf-request.mjs](src/pdf-request.mjs) checks the job): the token, a body of at most 16 KiB, a `/print/` page of the app's own origin, one of the two selectors the backend sends, A4 or Letter, margins from 0 to 100 mm, and at most 600 s, the longest deadline the backend can be set to (its default is 75 s). The selectors, the print-error marker and that longest deadline repeat the backend's values; `tests/backend-contract.test.mjs` reads them from `apps/backend/app/pdf.py` and fails when the two sides differ.
- **How it prints** ([src/pdf-renderer.mjs](src/pdf-renderer.mjs)): a hidden sandboxed window in a session of its own, with no permissions and no requests outside the app. It waits for the page's HTTP status, the content or the print-error element, and the fonts, as Playwright does. The window is destroyed when the job ends, times out, or the backend hangs up.
- **What stays in the backend**: the limit of four renders at once and the 75 s deadline. Eight exports sent at once gave four PDFs and four "busy" answers, as before.
- **Nothing with the page address is logged by the shell**, because a page-fit address carries a draft token. The backend logs it with the token removed.

| Measured, through the real `/pdf` routes | Result |
|---|---|
| The 60 pairs of the spike, against the Playwright PDFs kept from it | 60 of 60 the same in page count, page size, text and the position of 4,770 lines |
| A resume with a photo, three templates, photo left and right | 6 of 6 the same, image box included |
| Resumes set in the mono font, five templates | 5 of 5 the same, fonts included |
| Cover letter, A4 and Letter | the same after the font fix below |
| ATS check of a rendered resume (`/resumes/{id}/parse-check`) | answered in 178 ms, no browser started |
| One export, median | 162 to 167 ms (Playwright: 181 to 194 ms) |
| Memory of all processes after an export | 813 MB (Playwright: 1,345 MB, held for five minutes) |
| Processes the backend starts for an export | none |

**The font fix.** The cover letter sets its contact line and date in the generic `monospace` family. Headless Chrome prints that in Courier on macOS and Electron in Menlo, which moved three lines by up to 0.26 pt. The print window now asks for Courier on macOS. This was measured on macOS only: on Windows and Linux the generic families have to be compared before the first release there (item 17).

Left open:

- **CLI and MCP export on a desktop install** run outside the app, so they still need Playwright and a browser. Either they keep that, or they call the running app.
- **Playwright is still installed.** Dropping it from a packaged app (163 MB, and the need for Chrome or a 210 MB download) is part of item 9, and depends on the line above.
- **Not exercised in the running app**: page fit (it reaches the same function with the resume selector; its route needs a model). Graphics were compared by position, not pixel by pixel.
- **No test in the repository looks at the pages of a printed PDF.** `tests/pdf-request.test.mjs` covers what a job may ask for, `tests/pdf-listener.test.mjs` the listener with a stand-in printer, and the backend's tests its side against a stand-in. One window test exports a resume through the real app and checks that a PDF comes back; another starts a print and closes the app during it. The pages themselves were checked by hand, as above; comparing them belongs with item 8.

## Performance check (2026-12-26)

Of the desktop app as it runs from a checkout on an Apple Silicon Mac, disk cache warm. Medians, timed from the creation of the process.

| Launch | Before (5 launches) | Servers start together (5 launches) | With PDF printing too (3 launches) |
|---|---|---|---|
| Window created | 1,034 ms | 667 ms | 710 ms |
| Page loaded | 1,128 ms | 756 ms | 807 ms |
| Largest paint | 1,155 ms | 787 ms | 839 ms |

The last column was measured later, on another data folder. The print listener takes 7 ms to start and the servers come up as fast as before it (482 to 503 ms), so the 50 ms between the last two columns was not traced to the change; it may be the difference between two runs.

A first run on an empty data folder took the same time as a later one (1,126 ms against 1,128 ms before the change).

What the numbers showed, largest first:

1. **The window waited 830 ms for the servers** (fixed). They started one after the other, each polled every 200 ms: backend 612 ms, then frontend 217 ms. Neither needs the other to start. Together, polled every 25 ms: 495 ms. A start where one of them never answers still stops the other and the print listener.
2. **An export left 615 MB behind for five minutes** (fixed by printing through the app): Chrome 397 MB and Playwright's driver 147 MB.
3. **The backend is now what the launch waits for**, and its start is import time: 421 ms for 1,456 modules. SQLAlchemy 74 ms, the app's own modules 64 ms, FastAPI 32 ms. The document readers (`bs4`, `numpy`, `onnxruntime`, `docx`, `mammoth`, `pdfminer`, `markitdown`) take about 85 ms and are only used when a file is uploaded. Not changed: it is `apps/backend` code and would speed up the web app's start too.
4. **Memory at rest is 730 MB**: shell 186 MB, backend 164 MB, Next.js server 130 MB, page 121 MB, GPU process 77 MB, network and other services 53 MB. Nothing cheap to take out.
5. **At rest the app uses about 1% of one core** (0.23 CPU-seconds in 20 s, all processes). Nothing to do.
6. **The page itself is fast**: first byte 43 ms and largest paint 112 ms after the window starts loading.

## Packaging

9. [ ] **Bundle the Python backend.** Compare PyInstaller (one folder, not one file: a single file unpacks on every start) with a relocatable Python plus the locked packages. The environment is 695 MB before trimming. `src/backend_launcher.py` is the entry script either way.
10. [x] **Packager.** Electron Forge 8.1.2 ([forge.config.mjs](forge.config.mjs)): `npm run package` builds `out/Resume Matcher-darwin-arm64/Resume Matcher.app` in about 2 s, 337 MB without Python. `npm run make` zips it (160 MB).
    - **Installed**: `@electron-forge/cli`, `@electron-forge/maker-zip`, `@electron-forge/plugin-fuses`, `@electron/fuses`. 134 packages in the lock, none with an install script, none with an advisory at OSV.
    - **Left out: the DMG maker.** It brings `appdmg`, whose `image-size` has a denial-of-service advisory with no fixed release (GHSA-w3rx-r6r6-pgpr), and two native modules that build at install time. A disk image can be made at release time with `hdiutil` instead.
    - **One override**: `node-gyp` 13.2.0. Forge's `@electron/rebuild` 4.2.1 asks for `node-gyp` 12, whose `tar` 7 has open advisories; 13 uses `tar` 8. The shell has no native modules, so `node-gyp` never runs, and packaging was checked with the override in place. Drop it when `@electron/rebuild` asks for 13 itself.
    - **Windows and Linux makers** come with item 17.
11. [ ] **Layout.** Done: `app.asar` holds `package.json` and `src/` only (a test in `tests/forge-config.test.mjs` holds that), and the frontend build and `backend_launcher.py` sit beside it as resources. The ASAR guide rules out the alternative: a working folder cannot be inside an archive, and `spawn` cannot run a binary from one. The frontend build holds real files and no links (`scripts/build-frontend.mjs`): Next.js links `.next/node_modules/jsdom-<hash>` to `node_modules/jsdom`, and the packager's copy turned that into an absolute path into the checkout, which would break on another machine and which `codesign` refuses. Left: the Python runtime (item 9), and `src/servers.mjs` still looks for the build and the environment in the checkout, so a packaged app stops with "No backend environment". It has to read them from `process.resourcesPath` when `app.isPackaged`.
12. [x] **Fuses at package time**, through the Forge fuses plugin. Off: `runAsNode`, `nodeOptions`, `nodeCliInspect`, `grantFileProtocolExtraPrivileges`. On: `onlyLoadAppFromAsar` and `embeddedAsarIntegrityValidation` together (the second can be bypassed without the first; Forge writes the archive's hash into `Info.plist`), and `cookieEncryption` (one-way). Every fuse is named, so an Electron upgrade that adds one fails the build. Read back from the packaged app with `npx electron-fuses read`. Flipping a fuse breaks the ad-hoc signature that Apple Silicon needs, so the plugin signs again. The app from a checkout was also run on a copy of Electron with the four fuses off: both servers started and a PDF export worked. The package as built is not validly signed: `codesign --verify` reports that `Info.plist` changed, because the archive's hash is written there after the ad-hoc signature. It was not started (it has no backend yet), so whether macOS runs it like that is not known. Signing the whole bundle again makes `codesign --verify --deep --strict` pass, and the Developer ID signature of item 13 does that.
13. [ ] **Signing, macOS.** Needs an Apple Developer Program membership and a Developer ID Application certificate. In Forge: `packagerConfig.osxSign` and `osxNotarize`, at the package step; notarization signs in with an App Store Connect API key or an app-specific password, from environment variables. Apple's rules apply to every binary in the bundle, so to the Python runtime and each compiled module in it: Developer ID signature, secure timestamp, hardened runtime, no `get-task-allow`. Check with `codesign -vvv --deep --strict`. Whether Python needs a hardened-runtime exception is to be found out on the first signed build.
14. [ ] **Signing, Windows.** Not started: there is no Windows maker and no signing set up. It will happen at the make step. Azure Trusted Signing is the cheapest, but as of October 2025 it is open only to organizations in the US and Canada with three years of history and to individuals there. Otherwise a certificate from a certificate authority, whose key has had to live on hardware since June 2023.
15. [ ] **Updates.** `@electron-forge/publisher-github` uploads to GitHub Releases (a token with `contents: write`), and `update-electron-app` reads them through `update.electronjs.org`: free for a public repository, macOS and Windows only, macOS build signed. Needs a rule for schema revisions: an older build cannot open a newer database.
16. [ ] **Release workflow** per platform in CI. Build releases there and not on a developer's machine: the Next.js build writes the absolute path of the folder it was built in into `server.js` and `.next/required-server-files.json`, and both ship in the app.
17. [ ] **Windows and Linux run.** The Windows paths in `src/servers.mjs` and `src/backend_launcher.py` are untested, there are no makers for them yet, and the print window's generic fonts have to be compared with Chrome's there. Read from the code, and none of it run:
    - **Windows has no process group to signal.** When the app is gone, the launcher ends itself and the backend but not what the backend started (the Claude CLI, or a PDF browser outside the desktop path). A server that ends by itself leaves its children too. A Job Object would cover both.
    - **A stop calls `taskkill` and waits for it** (`signalTree`), which holds up the main process for as long as `taskkill` takes.
    - **The variables handed to the servers** (`src/config.mjs`) were chosen for Windows from documentation: `SystemRoot`, `Path`, `APPDATA` and the like.
    - **One window test finds the backend with `pgrep`** and is skipped on Windows.
18. [ ] **Electron upgrades.** Stay on a supported major, one major at a time, under the 48-hour rule.

## Recheck (2026-12-27)

A second pass over the shell, with the open items it found numbered on from the list above.

**What ran.** The two test suites. In an Electron process without a window: the Next.js process wrapper (a server that prints and dies, a stop straight after the start, a server that ignores the stop, a missing file), and `startServers` with a backend that dies at once, dies after 0.6 s, and cannot be spawned. On launches of the real app with a scratch data folder and one synthetic resume: the start, a PDF export, the print listener's refusals, a quit by `SIGTERM`, a `kill -9` of the app, and a `kill -9` of the backend alone.

**What held.** Both servers answer 0.75 s after launch. The export prints one page through the app. The print listener refuses a request with no token, with a wrong token, for another origin, for a page outside `/print/` and for `/print/../settings`, and answers `print_error` for a missing resume and `page_status` 404 for a missing route. A quit took 0.2 to 0.4 s and a `kill -9` 0.3 s, and neither left a process or a listener. A server that prints 3,000 lines and dies has all of them in its log.

**Not run.** A quit while the servers are starting, a busy backend port, a second copy of the app, and the window's own rules (navigation, pop-ups, permissions, the blank-page return, the menu). The harness called `startServers` directly, so what `main.mjs` does with a start that never finishes is read from the code.

Fixed, each with a test in `tests/servers.test.mjs` that failed before:

- [x] **A backend that could not be spawned left the start hanging.** A stop of the Next.js process did nothing when it came before the process had spawned, so `startServers` never finished and the Next.js server kept running. Read from `main.mjs`: no error box, no window, and Quit waits for that start forever. The stop now waits for the spawn (`trackUtilityProcess` in [src/servers.mjs](src/servers.mjs)).
- [x] **A stop could throw and never finish on macOS.** After the backend's process has exited, the last signal to its group was answered with `EPERM` instead of `ESRCH` in 2 of 1,500 stops of a child with a child of its own; the stop threw and never returned. `signalTree` now reads both as "nothing left to stop": 1,500 of 1,500 stops finished.

Open:

19. [x] **Nothing watches the servers after the start.** With the backend killed under a running app, the app stayed up, every request got "Internal Server Error" (HTTP 500), and nothing told the user or started it again. Now `startServers` returns `died`, and the shell names the server that ended and its log, then quits. It does not start the server again. Read from the code, not run: with an unsaved edit in the Builder the Leave or Stay question still comes at that quit, and Stay keeps the window open over the server that is gone, where the text can be copied out but not saved.
20. [x] **A stop has no deadline.** Quit (`before-quit` in `main.mjs`) and a failed start both wait for `stop()` with no limit, which is why the two faults above hung the app instead of costing a few seconds. A utility process that never spawns and never exits would still hang it. Now `stop()` ends after 10 s at the latest and never throws; a stop that failed or ran out of time is logged.
21. [x] **A backend that cannot be spawned says "See backend.log", and that log is empty.** The reason is kept in `spawnError` ([src/servers.mjs](src/servers.mjs)) and never shown or logged. Checked with a program that does not exist: 0 bytes in the log, and `ENOENT` only on the child object. Now the error box carries the system's reason.
22. [x] **Each launch overwrites `backend.log` and `frontend.log`.** Starting the app again after a failure erases the log that explains it. After three launches the log held one start. Now each start adds to the log under a line with the time, and a log over 1 MB is set aside as `<name>.1` at the next start.
23. [x] **A second start can call a closed window.** `mainWindow` is never cleared, and `isMinimized()` on a destroyed window throws (checked in Electron). Reachable while the servers stop after the window has closed. The second start itself was not run. Now the reference is cleared when the window closes. A window test sends `second-instance` after the close; a real second copy of the app has still not been started.
24. [ ] **`will-navigate` and `will-redirect` read a deprecated argument.** Electron 45's type file marks the `url` passed after the event as deprecated; `event.url` replaces it. Once it is removed, the shell would refuse every full navigation.
25. [x] **The backend inherits the environment of whatever started the app.** `backendEnv` passes all of it on, so from a terminal that exports `DATABASE_URL`, `LLM_API_KEY` or another settings name the desktop backend uses it. The README says the app is configured from its Settings page. Read from the code. Now both servers get a short list only (`inheritedEnv` in [src/config.mjs](src/config.mjs)). What a developer loses: a setting exported in the terminal no longer reaches the desktop app. A `.env` file in the app's data folder is still read.
26. [ ] **The "Leave without saving?" question is in English only.** The interface has eight languages. The shell does not know which one is chosen: that is kept in the page's storage and in the backend's settings.

## Review round (2026-12-27)

The review of the pull request found the faults below. Each was fixed with a test that failed before, except where the line says otherwise.

**The app as a whole**, in `npm run test:app`:

- **Quit with an unsaved edit in the Builder left the window open over two stopped servers.** The servers were stopped in `before-quit`, and the Builder then refused to be left. They are now stopped in `will-quit`, once every window has closed, and a page that refuses to be left gets a Leave or Stay question.
- **Closing the window during a print left the app running with nothing to see**, until the print ended or ran out of time. The main window's close now quits, and the quit abandons the print.
- **The window had a new address at every launch**, and what the interface keeps in the browser's storage stayed behind at the old one. The interface now has a fixed port, 47822.
- Items 19 and 23 above, a launch that throws (it left the app running without a window), and a link that no program opens (an unhandled rejection).

**The servers**, in `npm test`:

- Items 20, 21, 22 and 25 above.
- **The backend's log held every requested address**, and two carry a secret: the sign-in callback and a page-fit draft. The backend now runs without uvicorn's access log.
- **A backend that ended by itself made Python abort** one second later, and its exit code was lost. The launcher read the pipe in a way that held a lock the interpreter needs to shut down.
- **A server that ended by itself left the processes it had started.** Its process group is now killed at its exit, however that came about.
- **The forced stop of a utility process that had just gone threw**, from a timer, which would have ended the app.
- **`PDF_RENDER_URL` without `PDF_RENDER_TOKEN`, or with an address that is no address, turned every export into an error.** The backend now refuses to start with such a pair.
- **The backend read an answer of any length from the app.** It now reads one only when its length is stated and at most 64 MiB.

**Left as it is**, for the owner to decide:

- **The backend answers any program on this machine** (item 3), and the print listener's token travels over plain HTTP on loopback. A per-launch secret for the backend would close the first; the second needs a certificate the backend trusts, or another transport.
- **The print window may load `data:` and `blob:` addresses.** Neither leaves the machine. Whether the web app's renderer refuses them was not checked.
