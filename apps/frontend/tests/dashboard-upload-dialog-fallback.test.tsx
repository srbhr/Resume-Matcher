import { fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import DashboardPage from '@/app/(default)/dashboard/page';
import { StatusCacheProvider } from '@/lib/context/status-cache';

vi.mock('next/navigation', () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock('@/lib/i18n', () => ({
  useTranslations: () => ({ t: (key: string) => key, locale: 'en' }),
}));
vi.mock('@/lib/api/config', () => ({
  fetchSystemStatus: vi.fn().mockResolvedValue({
    status: 'ready',
    llm_configured: true,
    llm_healthy: true,
    has_master_resume: false,
    database_stats: {
      total_resumes: 0,
      total_jobs: 0,
      total_improvements: 0,
      has_master_resume: false,
    },
  }),
}));
vi.mock('@/lib/api/resume', () => ({
  MAX_MASTER_RESUMES: 5,
  fetchResume: vi.fn(),
  fetchResumeList: vi.fn().mockResolvedValue([]),
  deleteResume: vi.fn(),
  retryProcessing: vi.fn(),
  fetchJobDescription: vi.fn(),
  setDefaultMasterResume: vi.fn(),
}));
// The upload dialog loads after the page. Its code failing to load (a tab left open
// across an upgrade, a dropped connection) must not take the dashboard down.
vi.mock('@/components/dashboard/resume-upload-dialog', () => {
  throw new Error('ChunkLoadError');
});

afterEach(() => vi.restoreAllMocks());

describe('dashboard upload dialog whose code failed to load', () => {
  it('keeps the dashboard and says so when the user opens the upload', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    render(
      <StatusCacheProvider>
        <DashboardPage />
      </StatusCacheProvider>
    );

    fireEvent.click(
      await screen.findByRole('button', { name: 'dashboard.initializeMasterResume' })
    );
    fireEvent.click(screen.getByRole('button', { name: 'resumeWizard.entry.upload.action' }));

    const dialog = await screen.findByRole('alertdialog');
    expect(dialog).toHaveTextContent('common.partLoadFailed');
    expect(warn).toHaveBeenCalledWith('Upload dialog failed to load.', expect.anything());

    fireEvent.click(within(dialog).getByRole('button', { name: 'common.ok' }));
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'dashboard.initializeMasterResume' })
    ).toBeInTheDocument();
  });
});
