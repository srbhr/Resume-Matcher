import React from 'react';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import SettingsPage from '@/app/(default)/settings/page';
import { FeaturePromptsError } from '@/lib/api/config';

const api = vi.hoisted(() => ({
  fetchLlmConfig: vi.fn(),
  updateLlmConfig: vi.fn(),
  fetchApiKeyStatus: vi.fn(),
  fetchFeatureConfig: vi.fn(),
  testLlmConnection: vi.fn(),
  updateFeaturePrompts: vi.fn(),
  refreshStatus: vi.fn(),
  setUiLanguage: vi.fn(),
  setContentLanguage: vi.fn(),
  fetchChatGptStatus: vi.fn(),
  fetchChatGptModels: vi.fn(),
  resetDatabase: vi.fn(),
  unavailable: () => Promise.reject(new Error('not under test')),
}));
// Module-level, so its identity only changes when a test swaps it (a UI language change).
let t = (key: string) => key;
// The picker label comes from i18n (the mocked t returns the key).
const CLAUDE_CLI_LABEL = 'settings.llmConfiguration.claudeCliShortName';
const CHATGPT_LABEL = 'settings.llmConfiguration.chatgptShortName';
const AGENT_LABEL = 'settings.llmConfiguration.agentShortName';
let currentStatus: typeof systemStatus | null = null;
const systemStatus = {
  status: 'setup_required' as const,
  llm_configured: false,
  llm_healthy: true,
  has_master_resume: false,
  database_stats: {
    total_resumes: 3,
    total_jobs: 2,
    total_improvements: 1,
    has_master_resume: false,
  },
};

vi.mock('@/lib/i18n', () => ({ useTranslations: () => ({ t, locale: 'en' }) }));
// The query string SectionFromUrl reads; a test sets it to open a section by link.
const url = vi.hoisted(() => ({ search: '' }));
vi.mock('next/navigation', async (importOriginal) => ({
  ...(await importOriginal<typeof import('next/navigation')>()),
  useSearchParams: () => new URLSearchParams(url.search),
}));
vi.mock('@/lib/context/status-cache', () => ({
  useStatusCache: () => ({
    status: currentStatus,
    isLoading: false,
    lastFetched: null,
    refreshStatus: api.refreshStatus,
  }),
}));
vi.mock('@/lib/context/language-context', () => ({
  useLanguage: () => ({
    contentLanguage: 'en',
    uiLanguage: 'en',
    setContentLanguage: api.setContentLanguage,
    setUiLanguage: api.setUiLanguage,
    languageNames: { en: 'English', es: 'Español' },
    supportedLanguages: ['en', 'es'],
    isLoading: false,
  }),
}));
vi.mock('@/lib/api/config', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api/config')>();
  return {
    ...actual,
    fetchLlmConfig: api.fetchLlmConfig,
    updateLlmConfig: api.updateLlmConfig,
    fetchApiKeyStatus: api.fetchApiKeyStatus,
    updateApiKeys: api.unavailable,
    testLlmConnection: api.testLlmConnection,
    fetchFeatureConfig: api.fetchFeatureConfig,
    updateFeaturePrompts: api.updateFeaturePrompts,
    fetchPromptConfig: api.unavailable,
    fetchFeaturePrompts: api.unavailable,
    resetDatabase: api.resetDatabase,
  };
});

vi.mock('@/lib/api/chatgpt', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/lib/api/chatgpt')>();
  return {
    ...actual,
    fetchChatGptStatus: api.fetchChatGptStatus,
    fetchChatGptModels: api.fetchChatGptModels,
  };
});

beforeEach(() => {
  vi.clearAllMocks();
  api.fetchChatGptStatus.mockResolvedValue({ connected: false, email: null, plan_declined: false });
  api.fetchChatGptModels.mockResolvedValue([]);
  currentStatus = systemStatus;
  api.fetchLlmConfig.mockResolvedValue({
    provider: 'openai',
    model: 'gpt-5-nano',
    api_base: null,
    reasoning_effort: null,
  });
  api.fetchApiKeyStatus.mockResolvedValue({
    providers: [{ provider: 'openai', configured: true, masked_key: 'sk-…1234' }],
  });
  api.updateLlmConfig.mockResolvedValue({});
  api.refreshStatus.mockResolvedValue(undefined);
  // Per-test overrides must not leak: reset to "unavailable" every time.
  api.fetchFeatureConfig.mockImplementation(api.unavailable);
  api.testLlmConnection.mockImplementation(api.unavailable);
});

async function renderLoaded() {
  render(<SettingsPage />);
  // The saved-key list only appears once the load effect has resolved.
  await screen.findByRole('button', { name: 'settings.apiKeys.deleteAria' });
}

/** Open one Settings section from the side menu (one section shows at a time). */
function openSection(label: string) {
  const menu = screen.getByRole('tablist', { name: 'settings.sectionsNav' });
  fireEvent.click(within(menu).getByRole('tab', { name: label }));
}

const SECTION_LABELS = [
  'settings.llmConfigurationTitle',
  'settings.contentGeneration.title',
  'settings.languageTitle',
  'settings.dangerZone',
  'community.aboutTitle',
];

/** Pick a subscription provider and accept the risk dialog it opens. */
function chooseSubscription(providers: HTMLElement, label: string) {
  fireEvent.click(within(providers).getByRole('radio', { name: label }));
  fireEvent.click(screen.getByRole('button', { name: 'settings.subscriptionRisk.accept' }));
}

/** A StatusIndicator label: its sibling is the 12px square, never an icon. */
function expectStatusSquare(label: HTMLElement, square: string) {
  const sibling = label.previousElementSibling;
  expect(sibling?.tagName).toBe('SPAN');
  expect(sibling).toHaveClass('size-3', square);
}

/** The status strip reads like an instrument panel: a lit lamp in the tone's colour. */
function expectStatusLamp(label: HTMLElement, fill: string) {
  const sibling = label.previousElementSibling;
  expect(sibling?.tagName).toBe('SPAN');
  expect(sibling).toHaveClass('led', fill);
  expect(sibling).toHaveAttribute('data-on');
  expect(sibling).toHaveAttribute('aria-hidden', 'true');
}

describe('settings page (Swiss sweep)', () => {
  it('has one page title and serif, sentence-case section headings', async () => {
    await renderLoaded();

    const titles = screen.getAllByRole('heading', { level: 1 });
    expect(titles).toHaveLength(1);
    expect(titles[0]).toHaveTextContent('settings.title');

    // The status strip's heading, then the open section's; the rail reaches the rest.
    expect(screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)).toEqual([
      'settings.systemStatus.title',
      'settings.llmConfigurationTitle',
    ]);
    const sections = [
      screen.getByRole('heading', { level: 2, name: 'settings.systemStatus.title' }),
    ];
    for (const label of SECTION_LABELS) {
      openSection(label);
      sections.push(screen.getByRole('heading', { level: 2, name: label }));
    }
    for (const heading of sections) {
      expect(heading).toHaveClass('font-serif', 'font-bold', 'text-ink');
      expect(heading).not.toHaveClass('font-mono');
      expect(heading).not.toHaveClass('uppercase');
    }
  });

  it('flags missing setup with a warning Alert', async () => {
    await renderLoaded();
    const alert = screen.getByText('settings.setupRequired.title').closest('[role="alert"]');
    expect(alert).toHaveAttribute('data-tone', 'warning');
    expectStatusSquare(screen.getByText('settings.setupRequired.title'), 'bg-warning');
  });

  it('reports status with a labelled lamp in the strip and a square in the footer, never an icon', async () => {
    await renderLoaded();
    expectStatusLamp(screen.getByText('settings.statusValues.healthy'), 'bg-success');
    expectStatusLamp(screen.getByText('settings.statusValues.connected'), 'bg-success');
    expectStatusLamp(screen.getByText('settings.statusValues.notSet'), 'bg-warning');
    expectStatusSquare(screen.getByText('settings.footer.status.setupRequired'), 'bg-warning');
  });

  it('sets the default intensity on the same knob as the Tailor page', async () => {
    await renderLoaded();
    openSection('settings.contentGeneration.title');
    const group = screen.getByRole('radiogroup', { name: 'settings.promptSettings.title' });
    const radios = within(group).getAllByRole('radio');
    // With no saved list, all four levels are offered, and the default is the second.
    expect(radios.map((radio) => radio.textContent)).toEqual([
      'tailor.promptOptions.nudge.label',
      'tailor.promptOptions.keywords.label',
      'tailor.promptOptions.full.label',
      'tailor.promptOptions.heavy.label',
    ]);
    expect(radios[1]).toBeChecked();
    // The knob's own disc and pointer, with each level a name placed round it.
    expect(group.parentElement?.querySelector('.knob .knob-pointer')).not.toBeNull();
    for (const radio of radios) expect(radio).toHaveClass('scale-option');
  });

  it('chooses provider and languages through labelled radiogroups', async () => {
    await renderLoaded();

    const providers = screen.getByRole('radiogroup', { name: 'settings.providerLabel' });
    expect(within(providers).getByRole('radio', { name: 'OpenAI' })).toHaveAttribute(
      'aria-checked',
      'true'
    );
    fireEvent.click(within(providers).getByRole('radio', { name: 'Anthropic' }));
    expect(within(providers).getByRole('radio', { name: 'Anthropic' })).toHaveAttribute(
      'aria-checked',
      'true'
    );
    expect(screen.getByLabelText('settings.llmConfiguration.modelLabel')).toHaveValue(
      'claude-haiku-4-5-20251001'
    );

    openSection('settings.languageTitle');
    const ui = screen.getByRole('radiogroup', { name: 'settings.uiLanguage' });
    fireEvent.click(within(ui).getByRole('radio', { name: 'Español' }));
    expect(api.setUiLanguage).toHaveBeenCalledWith('es');

    const content = screen.getByRole('radiogroup', { name: 'settings.contentLanguage' });
    fireEvent.click(within(content).getByRole('radio', { name: 'Español' }));
    expect(api.setContentLanguage).toHaveBeenCalledWith('es');
  });

  it('offers the Claude subscription provider in the picker', async () => {
    await renderLoaded();
    const providers = screen.getByRole('radiogroup', { name: 'settings.providerLabel' });

    chooseSubscription(providers, CLAUDE_CLI_LABEL);

    expect(within(providers).getByRole('radio', { name: CLAUDE_CLI_LABEL })).toHaveAttribute(
      'aria-checked',
      'true'
    );
  });

  it('replaces the key, endpoint and effort fields with a note and a model picker for the Claude subscription', async () => {
    await renderLoaded();
    const providers = screen.getByRole('radiogroup', { name: 'settings.providerLabel' });
    expect(document.getElementById('apiKey')).not.toBeNull();

    chooseSubscription(providers, CLAUDE_CLI_LABEL);

    expect(document.getElementById('apiKey')).toBeNull();
    expect(document.getElementById('apiBase')).toBeNull();
    // The model is a picker of Claude Code aliases, not a free-text field.
    expect(document.getElementById('model')).toBeNull();
    expect(
      screen.getByRole('combobox', { name: /settings\.llmConfiguration\.modelLabel/ })
    ).toHaveTextContent('settings.llmConfiguration.claudeCliDefaultModel');
    expect(screen.queryByText('settings.llmConfiguration.reasoningEffortLabel')).toBeNull();
    expect(
      screen.getByText('settings.llmConfiguration.claudeCliNote').closest('[role="status"]')
    ).not.toBeNull();

    // Switching back restores the full form and drops the note.
    fireEvent.click(within(providers).getByRole('radio', { name: 'OpenAI' }));
    expect(document.getElementById('apiKey')).not.toBeNull();
    expect(screen.queryByText('settings.llmConfiguration.claudeCliNote')).toBeNull();
  });

  it('switches to the coding agent without a risk prompt, key, model or connection test', async () => {
    await renderLoaded();
    const providers = screen.getByRole('radiogroup', { name: 'settings.providerLabel' });

    fireEvent.click(within(providers).getByRole('radio', { name: AGENT_LABEL }));

    // Agent mode is the route the risk dialog recommends, so it does not ask.
    expect(screen.queryByRole('dialog')).toBeNull();
    expect(within(providers).getByRole('radio', { name: AGENT_LABEL })).toHaveAttribute(
      'aria-checked',
      'true'
    );
    expect(document.getElementById('apiKey')).toBeNull();
    expect(document.getElementById('apiBase')).toBeNull();
    expect(document.getElementById('model')).toBeNull();
    expect(screen.queryByText('settings.llmConfiguration.reasoningEffortLabel')).toBeNull();
    expect(
      screen.queryByRole('button', { name: 'settings.llmConfiguration.testConnection' })
    ).toBeNull();
    expect(screen.getByText('settings.llmConfiguration.agentNote')).toBeInTheDocument();
    expect(
      screen.getByRole('link', { name: 'settings.llmConfiguration.agentGuideLink' })
    ).toHaveAttribute(
      'href',
      expect.stringContaining('SETUP.md#use-resume-matcher-with-a-coding-agent')
    );

    fireEvent.click(screen.getByRole('button', { name: 'common.save' }));
    await waitFor(() =>
      expect(api.updateLlmConfig).toHaveBeenCalledWith(
        expect.objectContaining({ provider: 'agent' })
      )
    );
  });

  it('warns that the Claude subscription route is unofficial only while it is selected', async () => {
    await renderLoaded();
    const providers = screen.getByRole('radiogroup', { name: 'settings.providerLabel' });
    expect(screen.queryByText('settings.llmConfiguration.claudeCliWarning')).toBeNull();

    chooseSubscription(providers, CLAUDE_CLI_LABEL);

    // Alert tone="warning" renders role="alert" with the 2px warning border.
    const warning = screen
      .getByText('settings.llmConfiguration.claudeCliWarning')
      .closest('[role="alert"]');
    expect(warning).not.toBeNull();
    expect(warning).toHaveAttribute('data-tone', 'warning');
    expect(warning).toHaveTextContent('settings.llmConfiguration.claudeCliWarningTitle');
    expect(warning).toHaveTextContent('settings.llmConfiguration.communityBuilt');

    fireEvent.click(within(providers).getByRole('radio', { name: 'OpenAI' }));
    expect(screen.queryByText('settings.llmConfiguration.claudeCliWarning')).toBeNull();
  });

  it('shows the ChatGPT plan sign-in panel and preview note only while it is selected', async () => {
    await renderLoaded();
    const providers = screen.getByRole('radiogroup', { name: 'settings.providerLabel' });
    expect(screen.queryByText('settings.llmConfiguration.chatgptWarning')).toBeNull();

    chooseSubscription(providers, CHATGPT_LABEL);

    // Not signed in: the panel offers Continue with ChatGPT instead of a key field.
    expect(
      await screen.findByRole('button', { name: 'settings.chatgpt.continue' })
    ).toBeInTheDocument();
    expect(screen.getByText('settings.chatgpt.notConnected')).toBeInTheDocument();
    expect(document.getElementById('apiKey')).toBeNull();
    expect(screen.getByRole('link', { name: 'settings.chatgpt.manageUsage' })).toHaveAttribute(
      'href',
      'https://chatgpt.com/settings/usage'
    );
    const note = screen
      .getByText('settings.llmConfiguration.chatgptWarning')
      .closest('[role="alert"]');
    expect(note).toHaveAttribute('data-tone', 'warning');
    expect(note).toHaveTextContent('settings.llmConfiguration.chatgptWarningTitle');
    expect(note).toHaveTextContent('settings.llmConfiguration.communityBuilt');

    fireEvent.click(within(providers).getByRole('radio', { name: 'OpenAI' }));
    expect(screen.queryByText('settings.llmConfiguration.chatgptWarning')).toBeNull();
    expect(document.getElementById('apiKey')).not.toBeNull();
  });

  it('keeps Save off, with a hint, while ChatGPT is not connected', async () => {
    await renderLoaded();
    const providers = screen.getByRole('radiogroup', { name: 'settings.providerLabel' });
    chooseSubscription(providers, CHATGPT_LABEL);

    const hint = await screen.findByText('settings.chatgpt.connectToSave');
    const save = screen.getByRole('button', { name: 'common.save' });
    expect(save).toBeDisabled();
    expect(save).toHaveAttribute('aria-describedby', hint.id);
    expect(api.updateLlmConfig).not.toHaveBeenCalled();

    // Back to a key provider: Save works again and the hint is gone.
    fireEvent.click(within(providers).getByRole('radio', { name: 'OpenAI' }));
    expect(screen.getByRole('button', { name: 'common.save' })).toBeEnabled();
    expect(screen.queryByText('settings.chatgpt.connectToSave')).toBeNull();
  });

  it('allows saving the ChatGPT provider once the account is connected', async () => {
    api.fetchChatGptStatus.mockResolvedValue({
      connected: true,
      email: 'me@example.com',
      plan_declined: false,
    });
    await renderLoaded();
    const providers = screen.getByRole('radiogroup', { name: 'settings.providerLabel' });
    chooseSubscription(providers, CHATGPT_LABEL);

    expect(await screen.findByText('settings.chatgpt.connected')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole('button', { name: 'common.save' })).toBeEnabled());
    expect(screen.queryByText('settings.chatgpt.connectToSave')).toBeNull();
  });

  it('announces the setup warning once: a status label inside an alert is not a second region', async () => {
    await renderLoaded();
    const label = screen.getByText('settings.setupRequired.title');
    expect(label.closest('[role="alert"]')).not.toBeNull();
    expect(label.closest('[role="status"]')).toBeNull();
  });

  it.each([
    [CLAUDE_CLI_LABEL, 'settings.subscriptionRisk.claudeCli'],
    [CHATGPT_LABEL, 'settings.subscriptionRisk.chatgpt'],
  ])('asks before switching to %s and stays put on "take me back"', async (label, copy) => {
    await renderLoaded();
    const providers = screen.getByRole('radiogroup', { name: 'settings.providerLabel' });

    fireEvent.click(within(providers).getByRole('radio', { name: label }));

    const dialog = screen.getByRole('dialog', { name: `${copy}.title` });
    expect(dialog).toHaveTextContent(`${copy}.risk`);
    expect(dialog).toHaveTextContent('settings.subscriptionRisk.mcpTitle');
    expect(
      within(dialog).getByRole('link', { name: 'settings.subscriptionRisk.mcpLink' })
    ).toHaveAttribute(
      'href',
      expect.stringContaining('SETUP.md#use-resume-matcher-with-a-coding-agent')
    );
    // Nothing switches until the user accepts.
    expect(within(providers).getByRole('radio', { name: 'OpenAI' })).toHaveAttribute(
      'aria-checked',
      'true'
    );

    fireEvent.click(within(dialog).getByRole('button', { name: 'settings.subscriptionRisk.back' }));

    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(within(providers).getByRole('radio', { name: 'OpenAI' })).toHaveAttribute(
      'aria-checked',
      'true'
    );
    expect(document.getElementById('apiKey')).not.toBeNull();
  });

  it('switches to the subscription provider once the risk is accepted', async () => {
    await renderLoaded();
    const providers = screen.getByRole('radiogroup', { name: 'settings.providerLabel' });

    chooseSubscription(providers, CLAUDE_CLI_LABEL);

    expect(within(providers).getByRole('radio', { name: CLAUDE_CLI_LABEL })).toHaveAttribute(
      'aria-checked',
      'true'
    );
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  });

  it('saves the Claude Code model chosen in the picker', async () => {
    await renderLoaded();
    const providers = screen.getByRole('radiogroup', { name: 'settings.providerLabel' });
    chooseSubscription(providers, CLAUDE_CLI_LABEL);

    fireEvent.click(
      screen.getByRole('combobox', { name: /settings\.llmConfiguration\.modelLabel/ })
    );
    fireEvent.click(screen.getByRole('option', { name: 'Sonnet' }));
    fireEvent.click(screen.getByRole('button', { name: 'common.save' }));

    await waitFor(() =>
      expect(api.updateLlmConfig).toHaveBeenCalledWith(
        expect.objectContaining({ provider: 'claude_cli', model: 'sonnet' })
      )
    );
  });

  it('shows a stored full Claude model name, and Claude Code default for anything else', async () => {
    api.fetchLlmConfig.mockResolvedValue({
      provider: 'claude_cli',
      model: 'claude-sonnet-5-5',
      api_base: null,
      reasoning_effort: null,
    });
    const { unmount } = render(<SettingsPage />);
    const picker = await screen.findByRole('combobox', {
      name: /settings\.llmConfiguration\.modelLabel/,
    });
    await waitFor(() => expect(picker).toHaveTextContent('claude-sonnet-5-5'));
    unmount();

    // A stale LLM_MODEL from .env is not forwarded to the CLI, so it runs the default.
    api.fetchLlmConfig.mockResolvedValue({
      provider: 'claude_cli',
      model: 'gpt-5-nano-2025-08-07',
      api_base: null,
      reasoning_effort: null,
    });
    render(<SettingsPage />);
    const fallback = await screen.findByRole('combobox', {
      name: /settings\.llmConfiguration\.modelLabel/,
    });
    await waitFor(() =>
      expect(fallback).toHaveTextContent('settings.llmConfiguration.claudeCliDefaultModel')
    );
  });

  it('keeps a stored full Claude model name selectable after choosing another model', async () => {
    api.fetchLlmConfig.mockResolvedValue({
      provider: 'claude_cli',
      model: 'claude-sonnet-5-5',
      api_base: null,
      reasoning_effort: null,
    });
    render(<SettingsPage />);
    const picker = await screen.findByRole('combobox', {
      name: /settings\.llmConfiguration\.modelLabel/,
    });
    await waitFor(() => expect(picker).toHaveTextContent('claude-sonnet-5-5'));

    fireEvent.click(picker);
    fireEvent.click(screen.getByRole('option', { name: 'Sonnet' }));
    fireEvent.click(picker);
    fireEvent.click(screen.getByRole('option', { name: 'claude-sonnet-5-5' }));
    fireEvent.click(screen.getByRole('button', { name: 'common.save' }));

    await waitFor(() =>
      expect(api.updateLlmConfig).toHaveBeenCalledWith(
        expect.objectContaining({ provider: 'claude_cli', model: 'claude-sonnet-5-5' })
      )
    );
  });

  it('shows a stored alias in any case or padding, as the backend runs it', async () => {
    api.fetchLlmConfig.mockResolvedValue({
      provider: 'claude_cli',
      model: ' Opus ',
      api_base: null,
      reasoning_effort: null,
    });
    render(<SettingsPage />);

    const picker = await screen.findByRole('combobox', {
      name: /settings\.llmConfiguration\.modelLabel/,
    });
    await waitFor(() => expect(picker).toHaveTextContent('Opus'));
    expect(picker).not.toHaveTextContent('settings.llmConfiguration.claudeCliDefaultModel');
  });

  it('keeps a stored claude_cli provider instead of falling back to OpenAI', async () => {
    api.fetchLlmConfig.mockResolvedValue({
      provider: 'claude_cli',
      model: 'claude_cli',
      api_base: null,
      reasoning_effort: null,
    });
    render(<SettingsPage />);

    const providers = await screen.findByRole('radiogroup', { name: 'settings.providerLabel' });
    expect(await within(providers).findByRole('radio', { name: CLAUDE_CLI_LABEL })).toHaveAttribute(
      'aria-checked',
      'true'
    );
    expect(within(providers).getByRole('radio', { name: 'OpenAI' })).toHaveAttribute(
      'aria-checked',
      'false'
    );
    // Already chosen and accepted earlier: loading it does not ask again.
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('shows a monochrome brand mark on each provider segment except OpenAI-compatible', async () => {
    await renderLoaded();
    const providers = screen.getByRole('radiogroup', { name: 'settings.providerLabel' });

    for (const name of [
      'OpenAI',
      'Azure',
      'Anthropic',
      'OpenRouter',
      'Google',
      'DeepSeek',
      'Groq',
      'Ollama',
      CLAUDE_CLI_LABEL,
    ]) {
      const mark = within(providers).getByRole('radio', { name }).querySelector('svg');
      expect(mark, `${name} mark`).not.toBeNull();
      // Decorative beside the visible name; sized by the caller; paints with the segment's text colour.
      expect(mark).toHaveAttribute('aria-hidden', 'true');
      expect(mark).toHaveClass('size-4');
      for (const shape of Array.from(mark!.children)) {
        expect(shape).toHaveAttribute('fill', 'currentColor');
      }
    }
    expect(
      within(providers).getByRole('radio', { name: 'OpenAI-Compatible' }).querySelector('svg')
    ).toBeNull();

    // The selected segment is a key latched in ink with white text (hardware.css, from
    // aria-checked); the mark sits inside it and inherits that colour.
    const openai = within(providers).getByRole('radio', { name: 'OpenAI' });
    expect(openai).toHaveClass('key');
    expect(openai).toHaveAttribute('aria-checked', 'true');
  });

  it('swaps the Save label for Saved after a successful save', async () => {
    await renderLoaded();
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'common.save' }));
    });
    expect(api.updateLlmConfig).toHaveBeenCalledTimes(1);
    expect(await screen.findByRole('button', { name: 'common.saved' })).toBeInTheDocument();
  });

  it('marks saved keys with a status label and destructive outline actions', async () => {
    await renderLoaded();
    const savedKey = screen.getByText('sk-…1234').closest('li') as HTMLElement;
    expectStatusSquare(within(savedKey).getByText('OpenAI'), 'bg-success');
    expect(
      within(savedKey).getByRole('button', { name: 'settings.apiKeys.deleteAria' })
    ).toHaveClass('border-destructive', 'text-destructive');

    openSection('settings.dangerZone');
    expect(screen.getByRole('button', { name: 'settings.clearApiKeys' })).toHaveClass(
      'border-destructive',
      'text-destructive'
    );
    const dangerCards = screen
      .getAllByRole('heading', { level: 3 })
      .filter((h) =>
        ['settings.clearApiKeys', 'settings.resetDatabase'].includes(h.textContent ?? '')
      );
    expect(dangerCards).toHaveLength(2);
    for (const heading of dangerCards) expect(heading).toHaveClass('font-serif', 'text-ink');
  });

  it('clears drafts and interview practice from this browser on Reset database', async () => {
    api.resetDatabase.mockResolvedValue(undefined);
    localStorage.setItem('resume_interview_practice:r1', '{"practised":["resume:Q"],"notes":{}}');
    localStorage.setItem('unrelated_key', 'kept');
    await renderLoaded();
    openSection('settings.dangerZone');
    fireEvent.click(screen.getByRole('button', { name: 'settings.resetDatabase' }));
    fireEvent.click(screen.getByRole('button', { name: 'common.reset' }));

    await waitFor(() => expect(api.resetDatabase).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(localStorage.getItem('resume_interview_practice:r1')).toBeNull());
    expect(localStorage.getItem('unrelated_key')).toBe('kept');
    localStorage.removeItem('unrelated_key');
  });

  it('fills a wide, full-height frame and keeps the open section at a readable width', async () => {
    api.fetchFeatureConfig.mockResolvedValue({
      enable_cover_letter: true,
      enable_outreach_message: true,
      enable_interview_prep: false,
    });
    const { container } = render(<SettingsPage />);
    await screen.findByRole('button', { name: 'settings.apiKeys.deleteAria' });

    const frame = screen.getByRole('heading', { level: 1 }).closest('.shadow-sw-lg') as HTMLElement;
    // Full height with scrolling panes from md up; a normal scrolling page on a phone.
    expect(frame).toHaveClass('max-w-[104rem]', 'md:max-h-full', 'md:overflow-hidden');
    // The form spans the strip's columns 2 to 5 (no 56rem cap leaving a dead band);
    // column 6 holds the open section's note.
    const form = screen
      .getByRole('heading', { level: 2, name: 'settings.llmConfigurationTitle' })
      .closest('section')?.parentElement?.parentElement as HTMLElement;
    expect(form).toHaveClass('xl:col-span-4');
    expect(form).not.toHaveClass('max-w-4xl');
    expect(form.parentElement).toHaveClass('xl:grid', 'xl:grid-cols-5', 'xl:gap-px');
    expect(form.nextElementSibling).toHaveClass('xl:col-span-1', 'bg-canvas');
    expect(form.nextElementSibling).toHaveTextContent('settings.notes.llm');

    // No inner column cap: fields and prompts fill the frame instead of leaving a gap.
    expect(container.querySelector('.max-w-3xl')).toBeNull();
    const llmFields = screen
      .getByLabelText('settings.llmConfiguration.modelLabel')
      .closest('.grid') as HTMLElement;
    expect(llmFields).toHaveClass('gap-6');
    openSection('settings.contentGeneration.title');
    const promptBody = screen.getByText('settings.contentGeneration.description')
      .parentElement as HTMLElement;
    for (const id of ['coverLetterPrompt', 'outreachPrompt']) {
      expect(promptBody).toContainElement(document.getElementById(id));
    }
  });

  it('keeps the compact vertical rhythm: tight pane padding, 8-unit section gaps', async () => {
    await renderLoaded();
    const body = screen
      .getByText('settings.llmConfigurationTitle', { selector: 'h2' })
      .closest('section')?.parentElement?.parentElement as HTMLElement;
    // py-6 puts the heading level with the rail's first button.
    expect(body).toHaveClass('py-6', 'space-y-8');
    for (const old of ['py-12', 'md:py-12', 'space-y-12']) expect(body).not.toHaveClass(old);
    // The gutter matches the compact header's and the rail's px-6.
    expect(body).toHaveClass('px-6');
    expect(screen.getByRole('tablist', { name: 'settings.sectionsNav' })).toHaveClass(
      'px-6',
      'xl:py-6'
    );
  });

  it('keeps system status in one ruled strip, drawn like the dashboard grid', async () => {
    await renderLoaded();
    const strip = screen.getByRole('region', { name: 'settings.systemStatus.title' });
    const grid = within(strip)
      .getByText('settings.statusCards.llm')
      .closest('.grid') as HTMLElement;

    expect(grid).toHaveClass('gap-px', 'bg-ink', 'xl:grid-cols-6');
    expect(grid.children).toHaveLength(6);
    for (const cell of Array.from(grid.children)) {
      expect(cell).toHaveClass('bg-canvas');
      expect(cell).not.toHaveClass('shadow-sw-nested');
    }
    // It stays when another section opens.
    openSection('settings.languageTitle');
    expect(screen.getByRole('region', { name: 'settings.systemStatus.title' })).toBeInTheDocument();
  });

  it('opens one section at a time from a side menu of tabs, and keeps it in the URL', async () => {
    await renderLoaded();
    const menu = screen.getByRole('tablist', { name: 'settings.sectionsNav' });
    // jsdom matches no media query, so this is the layout below xl: the menu is a row,
    // and its tabs are horizontal for the keyboard (vertical from xl, in side-tabs.test).
    expect(menu).not.toHaveAttribute('aria-orientation', 'vertical');
    expect(
      within(menu)
        .getAllByRole('tab')
        .map((tab) => tab.textContent)
    ).toEqual(SECTION_LABELS);
    expect(
      within(menu).getByRole('tab', { name: 'settings.llmConfigurationTitle' })
    ).toHaveAttribute('aria-selected', 'true');

    openSection('settings.dangerZone');

    const danger = within(menu).getByRole('tab', { name: 'settings.dangerZone' });
    expect(danger).toHaveAttribute('aria-selected', 'true');
    expect(danger).toHaveClass('data-selected:bg-ink');
    expect(screen.getByRole('tabpanel')).toContainElement(
      screen.getByRole('heading', { level: 2, name: 'settings.dangerZone' })
    );
    expect(
      screen.queryByRole('heading', { level: 2, name: 'settings.llmConfigurationTitle' })
    ).toBeNull();
    expect(window.location.search).toBe('?section=danger');
  });

  it('opens a section named in the link at its top, as the menu does', async () => {
    const { rerender } = render(<SettingsPage />);
    await screen.findByRole('button', { name: 'settings.apiKeys.deleteAria' });
    // The pane that scrolls beside the menu.
    const pane = screen.getByRole('tabpanel').closest('.md\\:overflow-y-auto') as HTMLElement;
    pane.scrollTop = 120;

    try {
      url.search = 'section=danger';
      rerender(<SettingsPage />);

      await screen.findByRole('heading', { level: 2, name: 'settings.dangerZone' });
      expect(pane.scrollTop).toBe(0);
    } finally {
      url.search = '';
    }
  });

  it("puts the menu and the section on the status strip's six columns, so their edges meet", async () => {
    await renderLoaded();
    const menu = screen.getByRole('tablist', { name: 'settings.sectionsNav' });
    const layout = menu.parentElement as HTMLElement;
    expect(layout).toHaveClass('xl:grid', 'xl:grid-cols-6', 'xl:gap-px');
    expect(menu).toHaveClass('xl:col-span-1');
    const strip = within(screen.getByRole('region', { name: 'settings.systemStatus.title' }))
      .getByText('settings.statusCards.llm')
      .closest('.grid') as HTMLElement;
    expect(strip).toHaveClass('xl:grid-cols-6', 'gap-px');
  });

  it('gives nested boxes the nested shadow and keeps solid ink for controls', async () => {
    api.testLlmConnection.mockResolvedValue({
      healthy: true,
      provider: 'openai',
      model: 'gpt-5-nano',
      test_prompt: 'ping prompt',
      model_output: 'pong output',
      reasoning_content: 'thinking trace',
    });
    const { container } = render(<SettingsPage />);
    await screen.findByRole('button', { name: 'settings.apiKeys.deleteAria' });
    await act(async () => {
      fireEvent.click(
        screen.getByRole('button', { name: 'settings.llmConfiguration.testConnection' })
      );
    });
    await screen.findByText('settings.llmConfiguration.connectionSuccessful');

    // The status cells are ruled grid cells (see the strip test), not nested boxes.
    const savedKeys = screen.getByText('settings.apiKeys.savedTitle').parentElement as HTMLElement;
    const detailBlocks = ['ping prompt', 'pong output', 'thinking trace'].map((text) =>
      screen.getByText(text)
    );
    for (const box of [savedKeys, ...detailBlocks]) {
      expect(box).toHaveClass('border-ink', 'shadow-sw-nested');
      expect(box).not.toHaveClass('shadow-sw-sm');
    }

    // A raised key is for pressable controls only.
    const keys = Array.from(container.querySelectorAll('.key'));
    expect(keys.length).toBeGreaterThan(0);
    // The Back link is a link styled with buttonClass.
    for (const el of keys) expect(['BUTTON', 'A']).toContain(el.tagName);
  });

  it('gives every action button type="button"', async () => {
    api.fetchFeatureConfig.mockResolvedValue({
      enable_cover_letter: true,
      enable_outreach_message: true,
      enable_interview_prep: false,
    });
    await renderLoaded();
    // Includes Test connection and both prompt Save / Reset pairs, section by section.
    expect(
      screen.getByRole('button', { name: 'settings.llmConfiguration.testConnection' })
    ).toHaveAttribute('type', 'button');
    for (const label of SECTION_LABELS) {
      openSection(label);
      if (label === 'settings.contentGeneration.title') {
        expect(
          screen.getAllByRole('button', {
            name: 'settings.contentGeneration.customPromptResetButton',
          })
        ).toHaveLength(2);
      }
      for (const button of screen.getAllByRole('button')) {
        expect(button).toHaveAttribute('type', 'button');
      }
    }
  });

  it('sets the footer on canvas, not panel', async () => {
    await renderLoaded();
    const footer = screen
      .getByText('settings.footer.status.setupRequired')
      .closest('.justify-between');
    expect(footer).toHaveClass('bg-canvas', 'border-t');
    expect(footer).not.toHaveClass('bg-panel');
    expect(footer).not.toHaveClass('bg-secondary');
  });

  it('renders health-check detail blocks in the mono face', async () => {
    api.testLlmConnection.mockResolvedValue({
      healthy: true,
      provider: 'openai',
      model: 'gpt-5-nano',
      test_prompt: 'ping prompt',
      model_output: 'pong output',
      reasoning_content: 'thinking trace',
    });
    await renderLoaded();
    await act(async () => {
      fireEvent.click(
        screen.getByRole('button', { name: 'settings.llmConfiguration.testConnection' })
      );
    });

    const label = await screen.findByText('settings.llmConfiguration.connectionSuccessful');
    // The result Alert is the one live region; the label inside it is not a second.
    const result = label.closest('[role="status"]') as HTMLElement;
    expect(result).toHaveAttribute('data-tone', 'success');
    expectStatusSquare(label, 'bg-success');
    for (const text of ['ping prompt', 'pong output', 'thinking trace']) {
      const block = within(result).getByText(text);
      expect(block.tagName).toBe('PRE');
      expect(block).toHaveClass('font-mono');
    }
  });
  it('keeps the reasoning trace closed until asked for', async () => {
    api.testLlmConnection.mockResolvedValue({
      healthy: true,
      provider: 'openai',
      model: 'gpt-5-nano',
      test_prompt: 'ping prompt',
      model_output: 'pong output',
      reasoning_content: 'thinking trace',
    });
    await renderLoaded();
    await act(async () => {
      fireEvent.click(
        screen.getByRole('button', { name: 'settings.llmConfiguration.testConnection' })
      );
    });

    const toggle = await screen.findByRole('button', {
      name: 'settings.llmConfiguration.reasoningContentLabel',
    });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(screen.getByText('thinking trace')).not.toBeVisible();
    expect(screen.getByText('pong output')).toBeVisible();

    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText('thinking trace')).toBeVisible();
  });
});

describe('settings page (accessibility)', () => {
  it('guards the credential and endpoint fields against autofill and spellcheck', async () => {
    await renderLoaded();

    const key = document.getElementById('apiKey') as HTMLInputElement;
    expect(key).toHaveAttribute('type', 'password');
    expect(key).toHaveAttribute('name', 'llm-api-key');
    // Browsers ignore autocomplete="off" on a password field; new-password stops the suggest popup.
    expect(key).toHaveAttribute('autocomplete', 'new-password');
    expect(key).toHaveAttribute('spellcheck', 'false');

    const model = screen.getByLabelText('settings.llmConfiguration.modelLabel');
    expect(model).toHaveAttribute('autocomplete', 'off');
    expect(model).toHaveAttribute('spellcheck', 'false');

    const base = document.getElementById('apiBase') as HTMLInputElement;
    expect(base).toHaveAttribute('type', 'url');
    expect(base).toHaveAttribute('inputmode', 'url');
    expect(base).toHaveAttribute('autocomplete', 'off');
    expect(base).toHaveAttribute('spellcheck', 'false');
    expect(base).toHaveAttribute('aria-required', 'false');
  });

  it('marks the base URL required for providers that need one', async () => {
    await renderLoaded();
    const providers = screen.getByRole('radiogroup', { name: 'settings.providerLabel' });
    fireEvent.click(within(providers).getByRole('radio', { name: 'Azure' }));
    expect(document.getElementById('apiBase')).toHaveAttribute('aria-required', 'true');
  });

  it('announces a rejected feature prompt and ties it to its textarea', async () => {
    api.fetchFeatureConfig.mockResolvedValue({
      enable_cover_letter: true,
      enable_outreach_message: true,
      enable_interview_prep: false,
    });
    api.updateFeaturePrompts.mockRejectedValue(
      new FeaturePromptsError({
        code: 'missing_placeholders',
        field: 'cover_letter_prompt',
        missing: ['{job_description}'],
      })
    );
    await renderLoaded();
    openSection('settings.contentGeneration.title');
    const cover = document.getElementById('coverLetterPrompt') as HTMLTextAreaElement;
    const outreach = document.getElementById('outreachPrompt') as HTMLTextAreaElement;
    expect(cover).not.toHaveAttribute('aria-invalid', 'true');

    await act(async () => {
      fireEvent.click(
        within(cover.closest('.ps-6') as HTMLElement).getByRole('button', { name: 'common.save' })
      );
    });

    const message = (await screen.findByText(
      'settings.contentGeneration.customPromptErrorMissing'
    )) as HTMLElement;
    expect(message).toHaveAttribute('id', 'coverLetterPrompt-error');
    expect(message).toHaveAttribute('role', 'alert');
    expect(cover).toHaveAttribute('aria-invalid', 'true');
    expect(cover).toHaveAttribute('aria-describedby', 'coverLetterPrompt-error');
    // The other field is untouched.
    expect(outreach).not.toHaveAttribute('aria-invalid', 'true');
    expect(outreach).not.toHaveAttribute('aria-describedby');
  });

  it('shows an unreachable backend as an error Alert with a retry, not a dashed box', async () => {
    currentStatus = null;
    render(<SettingsPage />);
    const alert = (await screen.findByText('settings.systemStatus.unableToConnect')).closest(
      '[role="alert"]'
    ) as HTMLElement;
    expect(alert).toHaveAttribute('data-tone', 'error');
    expect(alert).not.toHaveClass('border-dashed');
    expect(alert).toHaveTextContent('settings.systemStatus.expectedAt');

    fireEvent.click(within(alert).getByRole('button', { name: 'common.retry' }));
    expect(api.refreshStatus).toHaveBeenCalled();
  });

  it('keeps the Save button named while it is saving', async () => {
    api.updateLlmConfig.mockReturnValue(new Promise(() => {}));
    await renderLoaded();

    fireEvent.click(screen.getByRole('button', { name: 'common.save' }));
    expect(await screen.findByRole('button', { name: 'common.saving' })).toBeDisabled();
  });

  it('names the Test connection button while the check runs', async () => {
    api.testLlmConnection.mockReturnValue(new Promise(() => {}));
    await renderLoaded();

    fireEvent.click(
      screen.getByRole('button', { name: 'settings.llmConfiguration.testConnection' })
    );
    expect(await screen.findByRole('button', { name: 'common.checking' })).toBeDisabled();
  });

  it('leads every section heading, Display included, with a 16px icon', async () => {
    await renderLoaded();
    for (const label of SECTION_LABELS) {
      openSection(label);
      const heading = screen.getByRole('heading', { level: 2, name: label });
      const icon = heading.previousElementSibling;
      expect(icon?.tagName.toLowerCase(), label).toBe('svg');
      expect(icon).toHaveClass('w-4', 'h-4');
    }
  });
});

describe('settings page (round 2)', () => {
  it('reads status in one band: the label over the menu, three states, when, and Refresh', async () => {
    await renderLoaded();
    const strip = screen.getByRole('region', { name: 'settings.systemStatus.title' });
    const grid = strip.querySelector('.grid') as HTMLElement;
    const cells = Array.from(grid.children);
    expect(cells).toHaveLength(6);
    expect(cells[0]).toContainElement(
      screen.getByRole('heading', { level: 2, name: 'settings.systemStatus.title' })
    );
    expect(cells[1]).toHaveTextContent('settings.statusCards.llm');
    expect(cells[2]).toHaveTextContent('settings.statusCards.database');
    expect(cells[3]).toHaveTextContent('settings.statusCards.masterResume');
    expect(cells[4]).toHaveTextContent('settings.systemStatus.updated');
    expect(cells[5]).toContainElement(
      within(strip).getByRole('button', { name: 'settings.systemStatus.refresh' })
    );
    // The counts moved to About.
    expect(within(strip).queryByText('settings.statusCards.resumes')).toBeNull();
    openSection('community.aboutTitle');
    expect(
      screen.getByRole('heading', { level: 3, name: 'settings.yourData' })
    ).toBeInTheDocument();
  });

  it('goes back with the arrow alone, as on every page', async () => {
    await renderLoaded();
    const back = screen.getByRole('link', { name: 'nav.backToDashboard' });
    expect(back).toHaveAttribute('href', '/dashboard');
    expect(back).toHaveTextContent('');
  });

  it('groups the providers under four captions in one radiogroup, with no Selected line', async () => {
    await renderLoaded();
    const providers = screen.getByRole('radiogroup', { name: 'settings.providerLabel' });
    for (const group of ['apiKey', 'local', 'subscription', 'agent']) {
      expect(
        within(providers).getByText(`settings.llmConfiguration.providerGroups.${group}`)
      ).toBeInTheDocument();
    }
    const local = within(providers).getByText('settings.llmConfiguration.providerGroups.local');
    expect(local.nextElementSibling).toContainElement(
      within(providers).getByRole('radio', { name: 'Ollama' })
    );
    expect(screen.queryByText(/settings\.llmConfiguration\.selectedProvider/)).toBeNull();
  });

  it('keeps Base URL and reasoning effort in a closed Advanced block until needed', async () => {
    await renderLoaded();
    const advanced = screen.getByRole('button', { name: 'settings.llmConfiguration.advanced' });
    expect(advanced).toHaveAttribute('aria-expanded', 'false');
    expect(document.getElementById('apiBase')).not.toBeVisible();

    fireEvent.click(advanced);
    expect(advanced).toHaveAttribute('aria-expanded', 'true');
    expect(document.getElementById('apiBase')).toBeVisible();

    // Always open for a provider that needs a Base URL.
    fireEvent.click(advanced);
    const providers = screen.getByRole('radiogroup', { name: 'settings.providerLabel' });
    fireEvent.click(within(providers).getByRole('radio', { name: 'Azure' }));
    expect(document.getElementById('apiBase')).toBeVisible();
  });

  it('says there are unsaved changes in the action bar until they are saved', async () => {
    await renderLoaded();
    expect(screen.queryByText('settings.llmConfiguration.unsavedChanges')).toBeNull();
    fireEvent.change(screen.getByLabelText('settings.llmConfiguration.modelLabel'), {
      target: { value: 'gpt-5-mini' },
    });
    const unsaved = screen.getByText('settings.llmConfiguration.unsavedChanges');
    const bar = unsaved.closest('.sticky') as HTMLElement;
    expect(bar).toHaveClass('bottom-0', 'border-t', 'border-ink', 'bg-canvas');
    expect(within(bar).getByRole('button', { name: 'common.save' })).toBeInTheDocument();

    await act(async () => {
      fireEvent.click(within(bar).getByRole('button', { name: 'common.save' }));
    });
    await waitFor(() =>
      expect(screen.queryByText('settings.llmConfiguration.unsavedChanges')).toBeNull()
    );
  });

  it('brings a test result into view above the action bar', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView');
    api.testLlmConnection.mockResolvedValue({
      healthy: true,
      provider: 'openai',
      model: 'gpt-5-nano',
    });
    await renderLoaded();
    await act(async () => {
      fireEvent.click(
        screen.getByRole('button', { name: 'settings.llmConfiguration.testConnection' })
      );
    });
    const result = await screen.findByText('settings.llmConfiguration.connectionSuccessful');
    const target = scroll.mock.contexts.at(-1) as HTMLElement;
    expect(target).toContainElement(result);
    // Stops clear of the sticky bar.
    expect(target).toHaveClass('scroll-mb-16');
    scroll.mockRestore();
  });

  it('sets the content switches in one ruled list', async () => {
    api.fetchFeatureConfig.mockResolvedValue({
      enable_cover_letter: false,
      enable_outreach_message: false,
      enable_interview_prep: false,
    });
    await renderLoaded();
    openSection('settings.contentGeneration.title');
    const switches = screen.getAllByRole('switch');
    expect(switches).toHaveLength(3);
    const list = switches[0].closest('.divide-y') as HTMLElement;
    expect(list).toHaveClass('divide-ink', 'border', 'border-ink');
    for (const toggle of switches) expect(list).toContainElement(toggle);
    // Inline switches: the list draws the rules, not a shadowed card each.
    expect(list.querySelector('.shadow-sw-nested')).toBeNull();
  });

  it('shows a failed Reset database in the Danger section, where it was pressed', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    api.resetDatabase.mockRejectedValue(new Error('disk full'));
    await renderLoaded();
    openSection('settings.dangerZone');
    fireEvent.click(screen.getByRole('button', { name: 'settings.resetDatabase' }));
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'common.reset' }));
    });

    const panel = screen.getByRole('tabpanel');
    expect(await within(panel).findByText('settings.errors.failedToResetDatabase')).toBeVisible();
    expect(within(panel).getByRole('alert')).toHaveTextContent(
      'settings.errors.failedToResetDatabase'
    );
  });

  it('shows a failed prompt save in the Content section, where it was pressed', async () => {
    api.fetchFeatureConfig.mockResolvedValue({
      enable_cover_letter: true,
      enable_outreach_message: true,
      enable_interview_prep: false,
    });
    api.updateFeaturePrompts.mockRejectedValue(new Error('Service unavailable'));
    await renderLoaded();
    openSection('settings.contentGeneration.title');
    const cover = document.getElementById('coverLetterPrompt') as HTMLTextAreaElement;
    await act(async () => {
      fireEvent.click(
        within(cover.closest('.ps-6') as HTMLElement).getByRole('button', { name: 'common.save' })
      );
    });

    const panel = screen.getByRole('tabpanel');
    expect(await within(panel).findByText('Service unavailable')).toBeVisible();
    // It is not waiting in the LLM section instead.
    openSection('settings.llmConfigurationTitle');
    expect(screen.queryByText(/Service unavailable/)).toBeNull();
  });

  it('keeps Advanced open while its Base URL is cleared, and its toggle still closes it', async () => {
    api.fetchLlmConfig.mockResolvedValue({
      provider: 'openai',
      model: 'gpt-5-nano',
      api_base: 'https://proxy.example/v1',
      reasoning_effort: null,
    });
    await renderLoaded();
    const advanced = screen.getByRole('button', { name: 'settings.llmConfiguration.advanced' });
    const apiBase = document.getElementById('apiBase') as HTMLInputElement;
    // Open because the saved config uses it.
    expect(advanced).toHaveAttribute('aria-expanded', 'true');
    expect(apiBase).toBeVisible();

    // Cleared to retype: the field stays on screen.
    fireEvent.change(apiBase, { target: { value: '' } });
    expect(apiBase).toBeVisible();
    fireEvent.change(apiBase, { target: { value: 'https://other.example/v1' } });

    // The toggle works while a value is set, too.
    fireEvent.click(advanced);
    expect(advanced).toHaveAttribute('aria-expanded', 'false');
    expect(apiBase).not.toBeVisible();
  });

  it('gives a provider that needs a Base URL a heading, not a toggle that does nothing', async () => {
    await renderLoaded();
    const providers = screen.getByRole('radiogroup', { name: 'settings.providerLabel' });
    fireEvent.click(within(providers).getByRole('radio', { name: 'Azure' }));
    expect(screen.queryByRole('button', { name: 'settings.llmConfiguration.advanced' })).toBeNull();
    expect(
      screen.getByRole('heading', { name: 'settings.llmConfiguration.advanced' })
    ).toBeInTheDocument();
    expect(document.getElementById('apiBase')).toBeVisible();
  });

  it('still says there are unsaved changes after Test connection, which saves nothing', async () => {
    api.testLlmConnection.mockResolvedValue({
      healthy: true,
      provider: 'openai',
      model: 'gpt-5-mini',
    });
    await renderLoaded();
    fireEvent.change(screen.getByLabelText('settings.llmConfiguration.modelLabel'), {
      target: { value: 'gpt-5-mini' },
    });
    await act(async () => {
      fireEvent.click(
        screen.getByRole('button', { name: 'settings.llmConfiguration.testConnection' })
      );
    });
    await screen.findByText('settings.llmConfiguration.connectionSuccessful');
    expect(screen.getByText('settings.llmConfiguration.unsavedChanges')).toBeInTheDocument();
    expect(api.updateLlmConfig).not.toHaveBeenCalled();
  });

  it('says there are unsaved changes even when the saved config could not be read', async () => {
    api.fetchLlmConfig.mockRejectedValue(new Error('offline'));
    render(<SettingsPage />);
    const model = await screen.findByLabelText('settings.llmConfiguration.modelLabel');
    await act(async () => {});
    expect(screen.queryByText('settings.llmConfiguration.unsavedChanges')).toBeNull();
    fireEvent.change(model, { target: { value: 'gpt-5-mini' } });
    expect(screen.getByText('settings.llmConfiguration.unsavedChanges')).toBeInTheDocument();
  });

  it('says the saved settings could not be read, instead of showing defaults as if saved', async () => {
    api.fetchLlmConfig.mockRejectedValue(new Error('offline'));
    render(<SettingsPage />);
    await screen.findByLabelText('settings.llmConfiguration.modelLabel');
    expect(await screen.findByText('settings.errors.unableToConnectBackend')).toBeInTheDocument();
  });

  it('keeps unsaved LLM edits when the UI language changes', async () => {
    const { rerender } = render(<SettingsPage />);
    await screen.findByRole('button', { name: 'settings.apiKeys.deleteAria' });
    const model = screen.getByLabelText('settings.llmConfiguration.modelLabel');
    fireEvent.change(model, { target: { value: 'gpt-5-mini' } });

    const previous = t;
    t = (key: string) => key; // a new translator, as after switching language
    try {
      rerender(<SettingsPage />);
      await act(async () => {});
      expect(api.fetchLlmConfig).toHaveBeenCalledTimes(1);
      expect(screen.getByLabelText('settings.llmConfiguration.modelLabel')).toHaveValue(
        'gpt-5-mini'
      );
    } finally {
      t = previous;
    }
  });
});
