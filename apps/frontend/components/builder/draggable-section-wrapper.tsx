'use client';

import React from 'react';
import { useSortable } from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import { useReducedMotion } from 'motion/react';
import { DotsSixVertical } from '@/components/ui/icons/dots-six-vertical';
import { Hint } from '@/components/ui/hint';
import { useTranslations } from '@/lib/i18n';

interface DraggableSectionWrapperProps {
  id: string;
  children: React.ReactNode;
  disabled?: boolean;
}

/**
 * DraggableSectionWrapper Component
 *
 * Wraps resume sections to make them draggable using @dnd-kit.
 * Provides:
 * - Drag handle (grip icon) for initiating drag operations
 * - Visual feedback during drag (opacity, cursor)
 * - Keyboard accessibility for drag operations
 * - Swiss International Style aesthetic (square corners, high contrast)
 */
export const DraggableSectionWrapper: React.FC<DraggableSectionWrapperProps> = ({
  id,
  children,
  disabled = false,
}) => {
  const { t } = useTranslations();
  const reducedMotion = useReducedMotion();
  const handleLabel = t('builder.sectionHeader.dragSection');
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({
    id,
    disabled,
    transition: reducedMotion ? null : { duration: 200, easing: 'cubic-bezier(0.16, 1, 0.3, 1)' },
  });

  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
    opacity: isDragging ? 0.5 : 1,
  };

  return (
    // data-section-id: where a click on this section in the preview scrolls the editor.
    // scroll-mt: a jump lands the section below the sticky section rail.
    <div ref={setNodeRef} style={style} className="relative scroll-mt-20" data-section-id={id}>
      {/* Drag Handle */}
      {!disabled && (
        <Hint label={handleLabel}>
          <div
            {...attributes}
            {...listeners}
            className="absolute start-0 top-0 h-full w-4 flex items-start justify-center cursor-grab active:cursor-grabbing z-10"
            aria-label={handleLabel}
          >
            <DotsSixVertical
              aria-hidden="true"
              className="size-4 text-steel hover:text-ink-soft transition-colors"
            />
          </div>
        </Hint>
      )}

      {/* Section Content - add left padding to make room for drag handle */}
      <div className={!disabled ? 'ps-4' : ''}>{children}</div>
    </div>
  );
};
