'use client';

import * as React from 'react';
import { tick } from '@/lib/haptics';
import { useTranslations } from '@/lib/i18n';
import { cn } from '@/lib/utils';

/**
 * Swiss toggle: the row's label (sentence case, with an optional description)
 * and a switch drawn as a slim, nearly flat pill with a plain knob (`.switch` in
 * hardware.css). It spells its state out in the track: OFF beside the knob, or
 * ON on a lime track once the knob has snapped across. Clicking the label or the
 * switch flips it, with a short vibration on phones that offer it.
 */

export interface ToggleSwitchProps {
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
  label: string;
  description?: string;
  disabled?: boolean;
  variant?: 'card' | 'inline';
  className?: string;
}

export const ToggleSwitch: React.FC<ToggleSwitchProps> = ({
  checked,
  onCheckedChange,
  label,
  description,
  disabled = false,
  variant = 'card',
  className,
}) => {
  const { t } = useTranslations();
  const switchId = React.useId();
  return (
    <div
      className={cn(
        'flex items-center justify-between gap-4',
        variant === 'card' && 'border border-ink bg-white p-4 shadow-sw-nested',
        disabled && 'cursor-not-allowed opacity-50',
        className
      )}
    >
      <label htmlFor={switchId} className={cn('min-w-0 flex-1', !disabled && 'cursor-pointer')}>
        <span className="block font-sans text-sm font-medium text-ink">{label}</span>
        {description && (
          <span className="mt-1 block font-sans text-xs text-steel">{description}</span>
        )}
      </label>
      <button
        id={switchId}
        type="button"
        role="switch"
        aria-checked={checked}
        disabled={disabled}
        onClick={() => {
          tick();
          onCheckedChange(!checked);
        }}
        className="switch font-mono text-xs font-bold uppercase tracking-wider disabled:cursor-not-allowed"
      >
        <span aria-hidden="true">{checked ? t('common.on') : t('common.off')}</span>
        <span aria-hidden="true" className="switch-knob" />
      </button>
    </div>
  );
};
