'use client';

import './ui-sdk.css';
import * as React from 'react';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectItemIndicator,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from '@ui-sdk/react/select';
import { CaretDown } from './icons/caret-down';
import { Check } from './icons/check';
import type { DropdownProps } from './dropdown';
import { DROPDOWN_LABEL_CLASS, dropdownTriggerClass } from './dropdown-style';
import { cn } from '@/lib/utils';
import { useTranslations } from '@/lib/i18n';

/**
 * Dropdown drawn with ui-sdk's Select: a combobox trigger, a listbox in the top layer
 * (never clipped by a scrolling dialog), and typeahead on the closed trigger. Loaded by
 * Dropdown after paint, so its runtime stays out of every page's first load.
 */
export function SwissSelect({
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
}: DropdownProps) {
  const { t } = useTranslations();
  const descriptionId = React.useId();
  const items = React.useMemo(
    () => options.map((option) => ({ value: option.id, label: option.label })),
    [options]
  );
  const known = options.some((option) => option.id === value);
  const placeholderText = placeholder ?? t('common.selectOption');

  return (
    // A gap, not space-y: Select appends a hidden form input, and space-y would count it
    // as the last child and put a margin under the trigger, moving the field at the swap.
    <div className={cn('flex flex-col gap-1', className)}>
      <Select<string>
        items={items}
        value={known ? value : null}
        onValueChange={(next) => {
          if (next !== null) onChange(next);
        }}
        placeholder={placeholderText}
        disabled={disabled}
      >
        {label && (
          <SelectLabel className={hideLabel ? 'sr-only' : DROPDOWN_LABEL_CLASS}>
            {label}
          </SelectLabel>
        )}
        {description && (
          <p id={descriptionId} className="text-sm text-ink-soft">
            {description}
          </p>
        )}
        {/* Without a label, the placeholder says what it is for ("Move to"). */}
        <SelectTrigger
          aria-label={label ? undefined : placeholderText}
          aria-describedby={description ? descriptionId : undefined}
          className={cn(dropdownTriggerClass(size), 'group')}
        >
          <SelectValue className="min-w-0 flex-1 truncate font-bold text-ink data-placeholder:font-normal data-placeholder:text-steel" />
          <CaretDown
            aria-hidden="true"
            className="size-4 shrink-0 transition-transform group-data-open:rotate-180"
          />
        </SelectTrigger>
        {/* Menus fade in over 120ms and out over 80ms. */}
        <SelectContent
          sideOffset={4}
          className="w-(--anchor-width) max-h-[min(16rem,var(--available-height))] divide-y divide-ink overflow-y-auto rounded-none border border-ink bg-white p-0 text-ink shadow-sw-default transition-opacity duration-120 data-starting-style:opacity-0 data-ending-style:opacity-0 data-ending-style:duration-80"
        >
          {options.map((option) => (
            <SelectItem
              key={option.id}
              value={option.id}
              label={option.label}
              className="group/item flex min-h-0 w-full cursor-default items-start justify-between gap-2 rounded-none px-3 py-2 text-start font-mono text-sm text-ink focus-visible:outline-none data-selected:not-data-highlighted:bg-panel data-selected:font-bold data-highlighted:bg-ink data-highlighted:text-white"
            >
              <span className="min-w-0 flex-1">
                <span className="block">{option.label}</span>
                {option.description && (
                  <span className="mt-1 block text-xs font-normal text-ink-soft group-data-highlighted/item:text-white">
                    {option.description}
                  </span>
                )}
              </span>
              <SelectItemIndicator className="mt-0.5 shrink-0">
                <Check aria-hidden="true" className="size-4" />
              </SelectItemIndicator>
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  );
}
