import { labelClass } from '@/components/ui/label';
import { cn } from '@/lib/utils';

// Dropdown's native select and ui-sdk's Select (select.tsx) share these, so the field
// looks the same before and after the swap.
export const DROPDOWN_LABEL_CLASS = cn('block', labelClass);
export const DROPDOWN_TRIGGER_CLASS =
  'flex h-10 w-full items-center justify-between gap-2 rounded-none border border-ink bg-white px-3 text-left font-mono text-sm focus-visible:border-primary focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary disabled:cursor-not-allowed disabled:opacity-50';
