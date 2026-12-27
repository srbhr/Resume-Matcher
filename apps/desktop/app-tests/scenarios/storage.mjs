/**
 * One launch of two: the first writes to the page's storage, the second reads
 * it back. What the interface keeps there has to survive a quit.
 */

import { app } from 'electron';

import { inPage, input, report, scenario } from './support.mjs';

scenario(async (window) => {
  if (input.write) {
    await inPage(
      window,
      `for (const [key, value] of Object.entries(${JSON.stringify(input.write)})) {
        localStorage.setItem(key, value);
      }`
    );
  }
  report({
    origin: await inPage(window, 'location.origin'),
    stored: await inPage(
      window,
      `Object.fromEntries(${JSON.stringify(input.keys)}.map((key) => [key, localStorage.getItem(key)]))`
    ),
  });
  app.quit();
});
