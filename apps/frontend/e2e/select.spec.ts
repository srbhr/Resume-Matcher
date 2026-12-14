import { expect, test, type Page } from '@playwright/test';
import en from '../messages/en.json';

/**
 * Dropdown once ui-sdk's Select has replaced the native select: the layout and
 * colour jsdom can't show. Host: /tracker's Add application dialog, with every API
 * call stubbed in the browser.
 */

const NO_APPLICATIONS = {
  saved: [],
  applied: [],
  no_response: [],
  response: [],
  interview: [],
  accepted: [],
  rejected: [],
};

const STUBS: Record<string, unknown> = {
  '/status': {
    status: 'ready',
    llm_configured: true,
    llm_healthy: true,
    agent_mode: false,
    has_master_resume: true,
    database_stats: {
      total_resumes: 1,
      total_jobs: 0,
      total_improvements: 0,
      has_master_resume: true,
    },
  },
  '/config/language': { ui_language: 'en', content_language: 'en' },
  '/applications': { columns: NO_APPLICATIONS },
  '/resumes/list': {
    data: [
      {
        resume_id: 'master-1',
        filename: 'cv.pdf',
        is_master: true,
        is_default_master: true,
        parent_id: null,
        processing_status: 'ready',
        created_at: '2026-11-01T00:00:00Z',
        updated_at: '2026-11-01T00:00:00Z',
        title: 'Main CV',
      },
    ],
  },
};

async function openStatusField(page: Page) {
  await page.route('**/api/v1/**', (route) => {
    const path = new URL(route.request().url()).pathname.replace(/^\/api\/v1/, '');
    if (path in STUBS) return route.fulfill({ json: STUBS[path] });
    test.info().annotations.push({ type: 'unstubbed', description: path });
    return route.fulfill({ status: 404, json: { detail: 'not stubbed' } });
  });
  await page.goto('/tracker');
  await page.getByRole('button', { name: en.tracker.addApplication }).first().click();
  const status = page.getByRole('combobox', { name: en.tracker.manualAdd.status });
  // The native select is swapped for the Select once its code arrives.
  await expect(status).toHaveJSProperty('tagName', 'BUTTON');
  return status;
}

const box = async (page: Page, selector: string) => {
  const rect = await page.locator(selector).last().boundingBox();
  if (!rect) throw new Error(`${selector} has no box`);
  return rect;
};

test('the Select takes the room the native select took: label, 4px, field, nothing under it', async ({
  page,
}) => {
  const status = await openStatusField(page);
  const label = await box(page, 'dialog [data-slot="select-label"]');
  const trigger = await box(page, 'dialog [data-slot="select-trigger"]');
  expect(trigger.y - (label.y + label.height)).toBe(4);
  expect(trigger.height).toBe(40);
  // Status is the dialog body's last field, so the body's content ends where it does.
  // (The hidden form input ui-sdk appends must not leave a margin under the field.)
  const roomUnder = await status.evaluate((element) => {
    const body = element.parentElement!.parentElement!;
    const padding = parseFloat(getComputedStyle(body).paddingBottom);
    return body.getBoundingClientRect().bottom - padding - element.getBoundingClientRect().bottom;
  });
  expect(roomUnder).toBe(0);
});

test('the chosen option is ink with white text while highlighted, grey with ink text after', async ({
  page,
}) => {
  const status = await openStatusField(page);
  await status.focus();
  await page.keyboard.press('ArrowDown');
  const chosen = page.getByRole('option', { selected: true });
  await expect(chosen).toBeFocused();
  await expect(chosen).toHaveCSS('background-color', 'rgb(0, 0, 0)');
  await expect(chosen).toHaveCSS('color', 'rgb(255, 255, 255)');

  await page.keyboard.press('ArrowDown');
  await expect(chosen).not.toBeFocused();
  await expect(chosen).toHaveCSS('background-color', 'rgb(229, 229, 224)');
  await expect(chosen).toHaveCSS('color', 'rgb(0, 0, 0)');
});
