'use client';

import { useState } from 'react';
import { Check } from '@/components/ui/icons/check';
import { Plus } from '@/components/ui/icons/plus';
import { SpinnerGap } from '@/components/ui/icons/spinner-gap';
import { Warning } from '@/components/ui/icons/warning';
import { FadePresence } from '@/components/common/presence';
import { Alert } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import type { ForcedKeywordInput } from '@/lib/api/resume';
import { tick } from '@/lib/haptics';
import { useTranslations } from '@/lib/i18n';

/** Keywords one preview can carry; matches the confirm request's limit. */
export const MAX_FORCED_KEYWORDS = 30;

interface KeywordForcingPanelProps {
  /** Job keywords the master resume does not show: need "I have this". */
  unsupported: string[];
  /** Job keywords the master shows but the tailored resume does not use yet. */
  supported: string[];
  onApply: (keywords: ForcedKeywordInput[], addToMaster: boolean) => void;
  busy?: boolean;
  error?: string | null;
  /** How many more keywords this preview may take (the server keeps at most 30). */
  remaining?: number;
}

/** Keywords as chips: grey with a plus while off, lime with a tick once picked. */
function Chips({
  keywords,
  selected,
  canAdd,
  busy,
  onToggle,
}: {
  keywords: string[];
  selected: ReadonlySet<string>;
  canAdd: boolean;
  busy: boolean;
  onToggle: (keyword: string) => void;
}) {
  return (
    <ul className="flex flex-wrap gap-2">
      {keywords.map((keyword) => {
        const on = selected.has(keyword);
        const Icon = on ? Check : Plus;
        return (
          <li key={keyword}>
            <button
              type="button"
              className="chip"
              aria-pressed={on}
              disabled={busy || (!on && !canAdd)}
              onClick={() => {
                tick();
                onToggle(keyword);
              }}
            >
              <Icon aria-hidden="true" />
              {keyword}
            </button>
          </li>
        );
      })}
    </ul>
  );
}

/**
 * Pick missing job keywords to work into the preview. Keywords the master does
 * not show are applied only after the user says "I have this".
 */
export function KeywordForcingPanel({
  unsupported,
  supported,
  onApply,
  busy = false,
  error,
  remaining = MAX_FORCED_KEYWORDS,
}: KeywordForcingPanelProps) {
  const { t } = useTranslations();
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [addToMaster, setAddToMaster] = useState(true);

  if (unsupported.length === 0 && supported.length === 0) return null;

  const toggle = (keyword: string) =>
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(keyword)) next.delete(keyword);
      else next.add(keyword);
      return next;
    });

  const selectAll = () => {
    const all = [...new Set([...selected, ...supported, ...unsupported])];
    setSelected(new Set(all.slice(0, remaining)));
    // Claiming every skill at once is for this resume; the master takes a separate yes.
    setAddToMaster(false);
  };
  const clear = () => {
    setSelected(new Set());
    setAddToMaster(true);
  };

  const unsupportedSet = new Set(unsupported);
  const chips = { selected, canAdd: selected.size < remaining, busy, onToggle: toggle };
  const full = selected.size >= remaining;
  const anyAttested = [...selected].some((k) => unsupportedSet.has(k));

  const apply = () => {
    const keywords = [...selected].map((keyword) => ({
      keyword,
      attested: unsupportedSet.has(keyword),
    }));
    onApply(keywords, anyAttested && addToMaster);
    clear();
  };

  return (
    <section
      aria-labelledby="keyword-forcing-heading"
      className="space-y-4 border border-ink bg-white p-4 shadow-sw-nested"
    >
      <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0 flex-1 basis-72">
          <h3
            id="keyword-forcing-heading"
            className="font-serif text-lg font-bold leading-tight text-ink"
          >
            {t('tailor.forceKeywords.title')}
          </h3>
          <p className="mt-1 text-sm text-ink-soft text-pretty">
            {t('tailor.forceKeywords.description')}
          </p>
        </div>
        <div className="flex gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={selectAll}
            disabled={busy || full || selected.size === supported.length + unsupported.length}
          >
            {t('tailor.forceKeywords.selectAll')}
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={clear}
            disabled={busy || selected.size === 0}
          >
            {t('tailor.forceKeywords.clear')}
          </Button>
        </div>
      </div>

      {supported.length > 0 && (
        <div className="space-y-2">
          <p className="flex items-center gap-2 text-sm font-bold text-success">
            <Check aria-hidden="true" className="size-4 shrink-0" />
            {t('tailor.forceKeywords.supported')}
          </p>
          <Chips keywords={supported} {...chips} />
        </div>
      )}

      {unsupported.length > 0 && (
        <div className="space-y-2">
          <div>
            <p className="flex items-center gap-2 text-sm font-bold text-warning-text">
              <Warning aria-hidden="true" className="size-4 shrink-0" />
              {t('tailor.forceKeywords.unsupported')}
            </p>
            <p className="text-sm text-ink-soft">{t('tailor.forceKeywords.attestNote')}</p>
          </div>
          <Chips keywords={unsupported} {...chips} />
        </div>
      )}

      {anyAttested && (
        <label className="flex items-center gap-2 text-sm text-ink">
          <input
            type="checkbox"
            checked={addToMaster}
            onChange={(event) => setAddToMaster(event.target.checked)}
            disabled={busy}
            className="size-4 rounded-none border border-ink accent-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 focus-visible:ring-offset-canvas"
          />
          {t('tailor.forceKeywords.addToMaster')}
        </label>
      )}

      {full && (
        <p className="text-sm text-ink-soft">
          {t('tailor.forceKeywords.limitReached', { max: MAX_FORCED_KEYWORDS })}
        </p>
      )}

      <FadePresence show={Boolean(error)}>
        <Alert tone="error">{error}</Alert>
      </FadePresence>

      <Button onClick={apply} disabled={busy || selected.size === 0}>
        {busy ? (
          <>
            <SpinnerGap className="size-4 animate-spin" aria-hidden="true" />
            {t('tailor.forceKeywords.applying')}
          </>
        ) : (
          t('tailor.forceKeywords.applyButton', { count: selected.size })
        )}
      </Button>
    </section>
  );
}
