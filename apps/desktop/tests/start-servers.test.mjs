/**
 * `startServers` as a whole, under plain Node: stand-ins take the place of the
 * backend, the Next.js server and the print listener, on ports that are free.
 */

import assert from 'node:assert/strict';
import { existsSync, mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';
import { setTimeout as sleep } from 'node:timers/promises';

import { FRONTEND_PORT, frontendOrigin } from '../src/config.mjs';
import { backendCommand, portIsFree, startServers } from '../src/servers.mjs';
import { findFreePort } from './support/free-port.mjs';

const scratch = mkdtempSync(join(tmpdir(), 'rm-desktop-start-'));
after(() => rmSync(scratch, { recursive: true, force: true }));

// A start or a stop that goes wrong may never return, so these tests end themselves.
const TEST_MS = 20_000;

/** A backend that answers its health address on the port it is given, and ends when asked at /end. */
const HEALTHY_BACKEND = `
  require('node:http')
    .createServer((request, response) => {
      response.statusCode = request.url === '/api/v1/health' ? 200 : 404;
      response.end(() => {
        if (request.url === '/end') process.exit(7);
      });
    })
    .listen(Number(process.env.PORT), '127.0.0.1');
`;

function nodeProgram(script) {
  return { command: process.execPath, args: ['-e', script] };
}

/** Stands in for the Next.js server: answers on the port it is told, in this process. */
function forkStandInFrontend(_serverPath, { env }) {
  const server = createServer((_request, response) => response.end('interface'));
  server.listen(Number(env.PORT), '127.0.0.1');
  let running = true;
  const exited = new Promise((resolve) => server.once('close', resolve)).then(() => {
    running = false;
  });
  return {
    isRunning: () => running,
    exited,
    stop() {
      server.close();
      server.closeAllConnections();
      return exited;
    },
  };
}

/** What `servers.died` reports within a moment, or 'nothing' when it stays silent. */
function reportOf(servers, waitMs) {
  return Promise.race([servers.died, sleep(waitMs).then(() => 'nothing')]);
}

async function startPdfRendererStandIn() {
  return { url: 'http://127.0.0.1:9/render', token: 'synthetic-token', stop: async () => {} };
}

/** What a test passes to `startServers`, in folders and on ports of its own. */
async function standIns(name, overrides = {}) {
  return {
    dataDir: join(scratch, name, 'data'),
    logsDir: join(scratch, name, 'logs'),
    forkFrontend: forkStandInFrontend,
    startPdfRenderer: startPdfRendererStandIn,
    env: { PATH: process.env.PATH, HOME: process.env.HOME },
    backendPort: await findFreePort(),
    frontendPort: await findFreePort(),
    backend: nodeProgram(HEALTHY_BACKEND),
    frontendServer: import.meta.filename,
    ...overrides,
  };
}

/** Why the start failed, or 'started' (and then stopped again) when it did not fail. */
function outcomeOf(options) {
  return startServers(options).then(
    async (servers) => {
      await servers.stop();
      return 'started';
    },
    (error) => error.message
  );
}

async function status(url) {
  const response = await fetch(url, { signal: AbortSignal.timeout(2000) });
  return response.status;
}

test(
  'both servers answer after the start and are gone after the stop',
  { timeout: TEST_MS },
  async () => {
    const options = await standIns('start-and-stop');

    const servers = await startServers(options);

    assert.equal(servers.url, frontendOrigin(options.frontendPort));
    assert.equal(await status(servers.url), 200);
    assert.equal(await status(`http://127.0.0.1:${options.backendPort}/api/v1/health`), 200);

    await servers.stop();

    assert.equal(await portIsFree(options.backendPort), true);
    assert.equal(await portIsFree(options.frontendPort), true);
  }
);

test(
  'the window keeps one address: when its port is taken the start stops and no other port is tried',
  { timeout: TEST_MS },
  async () => {
    const options = await standIns('fixed-address');
    delete options.frontendPort;
    // Whoever holds the port, this test or a running copy of the app, the start has to refuse.
    const holder = createServer();
    const held = await new Promise((resolve) => {
      holder.once('error', () => resolve(false));
      holder.listen(FRONTEND_PORT, '127.0.0.1', () => resolve(true));
    });
    try {
      assert.match(
        await outcomeOf(options),
        new RegExp(`Port ${FRONTEND_PORT} is in use by another program`)
      );
      assert.equal(await portIsFree(options.backendPort), true);
    } finally {
      if (held) holder.close();
    }
  }
);

test(
  'a start that fails says why, even when stopping what had started fails too',
  { timeout: TEST_MS },
  async () => {
    const options = await standIns('failed-start', {
      backend: nodeProgram('process.exit(3)'),
      startPdfRenderer: async () => ({
        url: 'http://127.0.0.1:9/render',
        token: 'synthetic-token',
        stop: async () => {
          throw new Error('the print listener would not close');
        },
      }),
    });

    assert.match(await outcomeOf(options), /The backend did not start/);
  }
);

test('a backend that ends while the app runs is reported', { timeout: TEST_MS }, async () => {
  const options = await standIns('backend-ends');

  const servers = await startServers(options);
  try {
    await fetch(`http://127.0.0.1:${options.backendPort}/end`).catch(() => {});

    assert.match(await reportOf(servers, 3000), /^The backend stopped\. See .*backend\.log$/);
  } finally {
    await servers.stop();
  }
});

test('so is an interface that ends', { timeout: TEST_MS }, async () => {
  let frontend;
  const options = await standIns('interface-ends', {
    forkFrontend(serverPath, forkOptions) {
      frontend = forkStandInFrontend(serverPath, forkOptions);
      return frontend;
    },
  });

  const servers = await startServers(options);
  try {
    await frontend.stop();

    assert.match(await reportOf(servers, 3000), /^The interface stopped\. See .*frontend\.log$/);
  } finally {
    await servers.stop();
  }
});

test(
  'stopping the servers is not reported as one of them ending',
  { timeout: TEST_MS },
  async () => {
    const servers = await startServers(await standIns('asked-to-stop'));

    await servers.stop();

    assert.equal(await reportOf(servers, 200), 'nothing');
  }
);

test(
  "a backend that cannot be run says so, with the system's reason",
  { timeout: TEST_MS },
  async () => {
    // This file exists and is not a program. Nothing reaches the log in that case.
    const options = await standIns('not-a-program', {
      backend: { command: import.meta.filename, args: [] },
    });

    assert.match(await outcomeOf(options), /The backend could not be started: .*EACCES/);
  }
);

test(
  'a server that never reports its end does not hold up the quit',
  { timeout: TEST_MS },
  async () => {
    let frontend;
    const options = await standIns('stuck-stop', {
      stopDeadlineMs: 300,
      forkFrontend(serverPath, forkOptions) {
        frontend = forkStandInFrontend(serverPath, forkOptions);
        return { ...frontend, stop: () => new Promise(() => {}) };
      },
    });

    const servers = await startServers(options);
    try {
      const outcome = await Promise.race([
        servers.stop().then(() => 'stopped'),
        sleep(3000).then(() => 'still stopping'),
      ]);

      assert.equal(outcome, 'stopped');
      // The others were stopped all the same.
      assert.equal(await portIsFree(options.backendPort), true);
    } finally {
      await frontend.stop();
    }
  }
);

// The tests below start the real backend, with the command line the shell uses.
const NO_BACKEND =
  !existsSync(backendCommand(0).command) &&
  'needs apps/backend/.venv: run "uv sync" in apps/backend';

test(
  'the backend keeps the addresses it was asked for out of its log',
  { skip: NO_BACKEND, timeout: 60_000 },
  async () => {
    const options = await standIns('backend-log', { backend: undefined });
    const backend = `http://127.0.0.1:${options.backendPort}`;
    // The two addresses that carry a secret: the sign-in callback and a page-fit draft.
    const markers = ['SYNTHETIC-SIGN-IN-CODE', 'SYNTHETIC-SIGN-IN-STATE', 'SYNTHETIC-DRAFT-TOKEN'];

    const servers = await startServers(options);
    try {
      await fetch(`${backend}/auth/callback?code=${markers[0]}&state=${markers[1]}`, {
        redirect: 'manual',
      });
      await fetch(`${backend}/api/v1/resumes/render-drafts/${markers[2]}`);
    } finally {
      await servers.stop();
    }

    const log = readFileSync(join(options.logsDir, 'backend.log'), 'utf8');
    for (const marker of markers) assert.equal(log.includes(marker), false, marker);
    // What the backend says about itself is still there to diagnose a failure.
    assert.match(log, /Application startup complete/);
  }
);

test(
  'a database address in the launching terminal does not move the app to that database',
  { skip: NO_BACKEND, timeout: 60_000 },
  async () => {
    const options = await standIns('own-database', { backend: undefined });
    // Nothing listens there: a backend that used it would fail, not reach a real database.
    options.env = {
      ...options.env,
      DATABASE_URL: 'postgresql://synthetic:synthetic@127.0.0.1:9/shared',
      DATABASE_SCHEMA: 'shared',
    };

    const servers = await startServers(options);
    try {
      // Listing resumes opens the database.
      const response = await fetch(`http://127.0.0.1:${options.backendPort}/api/v1/resumes/list`);
      assert.equal(response.status, 200);
    } finally {
      await servers.stop();
    }

    assert.equal(existsSync(join(options.dataDir, 'resume_matcher.db')), true);
  }
);
