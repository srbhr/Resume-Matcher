'use client';

import * as React from 'react';
import type { SwissSelect } from './select';
import { DROPDOWN_LABEL_CLASS, dropdownTriggerClass } from './dropdown-style';
import { CaretDown } from '@/components/ui/icons/caret-down';
import { cn } from '@/lib/utils';
import { useTranslations } from '@/lib/i18n';

export interface DropdownOption {
  id: string;
  label: string;
  description?: string;
}

export interface DropdownProps {
  options: DropdownOption[];
  value: string;
  onChange: (value: string) => void;
  label?: string;
  /** Keep the label for assistive technology only, where the row around it says what it is. */
  hideLabel?: boolean;
  description?: string;
  /** Shown, and nothing is marked selected, when `value` matches no option. */
  placeholder?: string;
  disabled?: boolean;
  /** `sm` is 32px tall, to sit in a row of small keys (`SegmentedControl size="sm"`). */
  size?: 'sm' | 'default';
  className?: string;
}

type Loaded = typeof SwissSelect;
let loadedSelect: Loaded | null = null;
let loadingSelect: Promise<Loaded | null> | null = null;

function loadSelect(): Promise<Loaded | null> {
  loadingSelect ??= import('./select')
    .then((module) => (loadedSelect = module.SwissSelect))
    .catch((error: unknown) => {
      console.warn('Select failed to load; keeping the native select.', error);
      return null;
    });
  return loadingSelect;
}

/** A native select drawn like the Swiss trigger, until ui-sdk's Select has loaded. */
function NativeSelect({
  options,
  value,
  onChange,
  label,
  hideLabel = false,
  description,
  placeholder,
  disabled = false,
  size,
  className,
  selectRef,
}: DropdownProps & { selectRef: React.Ref<HTMLSelectElement> }) {
  const { t } = useTranslations();
  const id = React.useId();
  const descriptionId = `${id}-description`;
  const known = options.some((option) => option.id === value);
  const placeholderText = placeholder ?? t('common.selectOption');

  return (
    <div className={cn('space-y-1', className)}>
      {label && (
        <label htmlFor={id} className={hideLabel ? 'sr-only' : DROPDOWN_LABEL_CLASS}>
          {label}
        </label>
      )}
      {description && (
        <p id={descriptionId} className="text-sm text-ink-soft">
          {description}
        </p>
      )}
      <div className="relative">
        <select
          ref={selectRef}
          id={id}
          value={known ? value : ''}
          disabled={disabled}
          aria-label={label ? undefined : placeholderText}
          aria-describedby={description ? descriptionId : undefined}
          onChange={(event) => onChange(event.target.value)}
          className={cn(
            dropdownTriggerClass(size),
            'appearance-none truncate pr-9',
            known ? 'font-bold text-ink' : 'text-steel'
          )}
        >
          {!known && (
            <option value="" disabled hidden>
              {placeholderText}
            </option>
          )}
          {options.map((option) => (
            <option key={option.id} value={option.id}>
              {option.label}
            </option>
          ))}
        </select>
        <CaretDown
          aria-hidden="true"
          className="pointer-events-none absolute right-3 top-1/2 size-4 -translate-y-1/2"
        />
      </div>
    </div>
  );
}

/**
 * Swiss select. It paints as a native select drawn like the field, then becomes
 * ui-sdk's Select (select.tsx) once that code has loaded after paint, which keeps
 * ui-sdk's runtime out of every page's first load. The swap waits while the native
 * one is in use (focused, or its list open), and if the code never arrives the
 * native one stays, working.
 */
export function Dropdown(props: DropdownProps) {
  const [Loaded, setLoaded] = React.useState<Loaded | null>(() => loadedSelect);
  const nativeRef = React.useRef<HTMLSelectElement>(null);

  React.useEffect(() => {
    if (Loaded) return;
    let cancelled = false;
    const swap = (component: Loaded) => {
      if (!cancelled) setLoaded(() => component);
    };
    void loadSelect().then((component) => {
      if (!component || cancelled) return;
      const native = nativeRef.current;
      if (native && document.activeElement === native) {
        native.addEventListener('blur', () => swap(component), { once: true });
      } else {
        swap(component);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [Loaded]);

  if (Loaded) return <Loaded {...props} />;
  return <NativeSelect {...props} selectRef={nativeRef} />;
}
