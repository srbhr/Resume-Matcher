'use client';

import React, { useState } from 'react';
import { Button } from '@/components/ui/button';
import { Hint } from '@/components/ui/hint';
import { Input } from '@/components/ui/input';
import { ConfirmDialog } from '@/components/ui/confirm-dialog';
import { CaretUp } from '@/components/ui/icons/caret-up';
import { CaretDown } from '@/components/ui/icons/caret-down';
import { Trash } from '@/components/ui/icons/trash';
import { Eye } from '@/components/ui/icons/eye';
import { EyeSlash } from '@/components/ui/icons/eye-slash';
import { PencilSimple } from '@/components/ui/icons/pencil-simple';
import { Check } from '@/components/ui/icons/check';
import { X } from '@/components/ui/icons/x';
import { Copy } from '@/components/ui/icons/copy';
import type { SectionMeta } from '@/components/dashboard/resume-component';
import { useTranslations } from '@/lib/i18n';
import { isImeComposing } from '@/lib/utils/keyboard';

interface SectionHeaderProps {
  section: SectionMeta;
  onRename: (newName: string) => void;
  onDelete: () => void;
  onMoveUp: () => void;
  onMoveDown: () => void;
  onToggleVisibility: () => void;
  /** Custom sections only: renders a Copy button that duplicates the whole section. */
  onDuplicate?: () => void;
  isFirst: boolean;
  isLast: boolean;
  canDelete: boolean;
  children?: React.ReactNode;
}

/**
 * SectionHeader Component
 *
 * Provides controls for section management:
 * - Editable display name
 * - Move up/down buttons for reordering
 * - Delete button with confirmation
 * - Visibility toggle
 * - Optional duplicate button (custom sections)
 */
export const SectionHeader: React.FC<SectionHeaderProps> = ({
  section,
  onRename,
  onDelete,
  onMoveUp,
  onMoveDown,
  onToggleVisibility,
  onDuplicate,
  isFirst,
  isLast,
  canDelete,
  children,
}) => {
  const { t } = useTranslations();
  const [isEditing, setIsEditing] = useState(false);
  const [editedName, setEditedName] = useState(section.displayName);
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);

  const handleStartEdit = () => {
    setEditedName(section.displayName);
    setIsEditing(true);
  };

  const handleSaveEdit = () => {
    if (editedName.trim()) {
      onRename(editedName.trim());
    }
    setIsEditing(false);
  };

  const handleCancelEdit = () => {
    setEditedName(section.displayName);
    setIsEditing(false);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (isImeComposing(e)) return;
    if (e.key === 'Enter') {
      handleSaveEdit();
    } else if (e.key === 'Escape') {
      handleCancelEdit();
    }
  };

  const isPersonalInfo = section.id === 'personalInfo';
  const isHidden = !section.isVisible;

  return (
    <div
      className={`space-y-0 border p-6 bg-white shadow-sw-nested ${
        isHidden ? 'border-dashed border-steel opacity-60' : 'border-ink'
      }`}
    >
      {/* Section Header */}
      <div className="flex flex-wrap justify-between items-center gap-y-2 border-b border-ink pb-2 mb-4">
        {/* Section Name (editable) */}
        <div className="flex items-center gap-2">
          {isEditing ? (
            <div className="flex items-center gap-3">
              <Input
                value={editedName}
                onChange={(e) => setEditedName(e.target.value)}
                onKeyDown={handleKeyDown}
                aria-label={t('builder.sectionHeader.renameSection')}
                className="h-8 w-48 font-serif text-lg font-bold"
                autoFocus
              />
              <Hint label={t('common.save')}>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  className="text-success hover:text-success-hover hover:bg-success-tint"
                  onClick={handleSaveEdit}
                  aria-label={t('common.save')}
                >
                  <Check aria-hidden="true" />
                </Button>
              </Hint>
              <Hint label={t('common.cancel')}>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  className="text-steel hover:text-ink-soft"
                  onClick={handleCancelEdit}
                  aria-label={t('common.cancel')}
                >
                  <X aria-hidden="true" />
                </Button>
              </Hint>
            </div>
          ) : (
            <>
              <h3 className="font-serif text-xl font-bold">{section.displayName}</h3>
              {!isPersonalInfo && (
                <Hint label={t('builder.sectionHeader.renameSection')}>
                  <Button
                    variant="ghost"
                    size="icon-xs"
                    // Visible 24×24 next to the section title; the touch area is
                    // extended to 44×44 via -inset-[10px] (house target, WCAG 2.5.5).
                    className="text-steel hover:text-ink-soft before:-inset-[10px]"
                    onClick={handleStartEdit}
                    aria-label={t('builder.sectionHeader.renameSection')}
                  >
                    <PencilSimple aria-hidden="true" size={16} />
                  </Button>
                </Hint>
              )}
              {!section.isDefault && (
                <span className="font-mono text-xs uppercase tracking-wider text-steel bg-paper px-2 py-1 border border-paper">
                  {t('builder.sectionHeader.customTag')}
                </span>
              )}
              {isHidden && (
                <span className="font-mono text-xs uppercase tracking-wider text-warning-text bg-white px-2 py-1 border border-warning">
                  {t('builder.sectionHeader.hiddenFromPdfTag')}
                </span>
              )}
            </>
          )}
        </div>

        {/* Section Controls */}
        <div className="flex items-center gap-3">
          {/* Visibility Toggle. The parent container already applies
              opacity-60 when hidden, which carries the visual "faded" cue for
              the hidden state. The name stays static; aria-pressed carries the
              state, and the hint says what a press does now. */}
          {!isPersonalInfo && (
            <Hint
              label={
                section.isVisible
                  ? t('builder.sectionHeader.hideSection')
                  : t('builder.sectionHeader.showSection')
              }
            >
              <Button
                variant="ghost"
                size="icon-sm"
                className="text-steel"
                onClick={onToggleVisibility}
                aria-label={t('builder.sectionHeader.hideSection')}
                aria-pressed={!section.isVisible}
              >
                {section.isVisible ? <Eye aria-hidden="true" /> : <EyeSlash aria-hidden="true" />}
              </Button>
            </Hint>
          )}

          {/* Move Up. A disabled button gets no pointer events, so the hint
              lives on a wrapping span. */}
          {!isPersonalInfo && (
            <Hint label={t('builder.sectionHeader.moveUp')}>
              <span>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  className="text-steel hover:text-ink-soft disabled:opacity-30"
                  onClick={onMoveUp}
                  disabled={isFirst}
                  aria-label={t('builder.sectionHeader.moveUp')}
                >
                  <CaretUp aria-hidden="true" />
                </Button>
              </span>
            </Hint>
          )}

          {/* Move Down */}
          {!isPersonalInfo && (
            <Hint label={t('builder.sectionHeader.moveDown')}>
              <span>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  className="text-steel hover:text-ink-soft disabled:opacity-30"
                  onClick={onMoveDown}
                  disabled={isLast}
                  aria-label={t('builder.sectionHeader.moveDown')}
                >
                  <CaretDown aria-hidden="true" />
                </Button>
              </span>
            </Hint>
          )}

          {/* Duplicate (custom sections only) */}
          {onDuplicate && (
            <Hint label={t('builder.sectionHeader.duplicateSection')}>
              <Button
                variant="ghost"
                size="icon-sm"
                className="text-steel hover:text-ink-soft"
                onClick={onDuplicate}
                aria-label={t('builder.sectionHeader.duplicateSection')}
              >
                <Copy aria-hidden="true" />
              </Button>
            </Hint>
          )}

          {/* Delete: custom sections only. Default sections are hidden, never deleted,
              and the visibility toggle above is their one control for that. */}
          {canDelete && !section.isDefault && (
            <Hint label={t('builder.sectionHeader.deleteSection')}>
              <Button
                variant="ghost"
                size="icon-sm"
                className="text-destructive hover:text-destructive hover:bg-destructive-tint"
                onClick={() => setShowDeleteConfirm(true)}
                aria-label={t('builder.sectionHeader.deleteSection')}
              >
                <Trash aria-hidden="true" />
              </Button>
            </Hint>
          )}
        </div>
      </div>

      {/* Section Content */}
      {children}

      {/* Delete Confirmation Dialog */}
      <ConfirmDialog
        open={showDeleteConfirm}
        onOpenChange={setShowDeleteConfirm}
        title={t('builder.sectionHeader.deleteTitle')}
        description={t('builder.sectionHeader.deleteDescription', { name: section.displayName })}
        confirmLabel={t('common.delete')}
        cancelLabel={t('common.cancel')}
        variant="danger"
        onConfirm={onDelete}
      />
    </div>
  );
};
