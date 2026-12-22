'use client';

import dynamic from 'next/dynamic';
import { NothingLoaded, withFallback } from '@/components/common/lazy-fallback';

/** WorkingRow, loaded when a request first runs: /builder has no first-load JS to spare. */
export const WorkingRow = dynamic(() =>
  withFallback(
    import('./progress-steps').then((m) => m.WorkingRow),
    'Working row',
    NothingLoaded
  )
);
