'use client';

import { lazy, Suspense, type ComponentProps } from 'react';
import { withFallback } from '@/components/common/lazy-fallback';
import type { WorkingRow as LoadedRow } from './progress-steps';

type Props = ComponentProps<typeof LoadedRow>;

/** The row in words only: shown until the animated one has loaded, and if it never does. */
function PlainRow({ label, description }: Props) {
  return (
    <div role="status" className="border border-ink bg-white p-3 text-sm shadow-sw-nested">
      <span className="font-bold text-ink">{label}</span>
      {description && <span className="block text-ink-soft">{description}</span>}
    </div>
  );
}

const Loaded = lazy(() =>
  withFallback(
    import('./progress-steps').then((m) => m.WorkingRow),
    'Working row',
    PlainRow
  ).then((row) => ({ default: row }))
);

/** WorkingRow, loaded when a request first runs: /builder has no first-load JS to spare. */
export function WorkingRow(props: Props) {
  return (
    <Suspense fallback={<PlainRow {...props} />}>
      <Loaded {...props} />
    </Suspense>
  );
}
