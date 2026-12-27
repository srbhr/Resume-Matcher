/**
 * `startServers` as a whole, under plain Node: stand-ins take the place of the
 * backend, the Next.js server and the print listener, on ports that are free.
 */

import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { after, test } from 'node:test';

import { FRONTEND_PORT, frontendOrigin } from '../src/config.mjs';
import { portIsFree, startServers } from '../src/servers.mjs';
import { findFreePort } from './support/free-port.mjs';

const scratch = mkdtempSync(join(tmpdir(), 'rm-desktop-start-'));
after(() => rmSync(scratch, { recursive: true, force: true }));

// A start or a stop that goes wrong may never return, so these tests end themselves.
const TEST_MS = 20_000;

/** A backend that answers its health address on the port it is given. */
const HEALTHY_BACKEND = `
  require('node:http')
    .createServer((request, response) => {
      response.statusCode = request.url === '/api/v1/health' ? 200 : 404;
      response.end();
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
    stop() {
      server.close();
      server.closeAllConnections();
      return exited;
    },
  };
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
    env: { PATH: process.env.PATH },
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
