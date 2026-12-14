'use client';

import React from 'react';
import { Editor } from '@tiptap/react';
import { TextB } from '@/components/ui/icons/text-b';
import { TextItalic } from '@/components/ui/icons/text-italic';
import { TextUnderline } from '@/components/ui/icons/text-underline';
import { Link } from '@/components/ui/icons/link';
import { Button } from './button';
import { cn } from '@/lib/utils';
import { useTranslations } from '@/lib/i18n';

interface RichTextToolbarProps {
  editor: Editor;
  onLinkClick: () => void;
}

/**
 * Rich Text Toolbar Component
 *
 * Swiss International Style formatting toolbar with B/I/U/Link buttons.
 * Active states shown with an ink fill (selection = ink; blue is for actions).
 */
export const RichTextToolbar: React.FC<RichTextToolbarProps> = ({ editor, onLinkClick }) => {
  const { t } = useTranslations();
  const tools = [
    {
      icon: TextB,
      label: t('richText.bold'),
      action: () => editor.chain().focus().toggleBold().run(),
      isActive: editor.isActive('bold'),
      shortcut: 'Ctrl+B',
    },
    {
      icon: TextItalic,
      label: t('richText.italic'),
      action: () => editor.chain().focus().toggleItalic().run(),
      isActive: editor.isActive('italic'),
      shortcut: 'Ctrl+I',
    },
    {
      icon: TextUnderline,
      label: t('richText.underline'),
      action: () => editor.chain().focus().toggleUnderline().run(),
      isActive: editor.isActive('underline'),
      shortcut: 'Ctrl+U',
    },
    {
      icon: Link,
      label: t('richText.link'),
      action: onLinkClick,
      isActive: editor.isActive('link'),
      shortcut: 'Ctrl+K',
    },
  ];

  return (
    <div className="flex items-center gap-3 border-b border-ink bg-panel p-1">
      {tools.map((tool) => (
        <Button
          key={tool.shortcut}
          type="button"
          variant="ghost"
          size="icon-sm"
          onClick={(e) => {
            e.preventDefault();
            tool.action();
          }}
          aria-label={tool.label}
          aria-pressed={tool.isActive}
          title={`${tool.label} (${tool.shortcut})`}
          className={cn(
            tool.isActive
              ? 'bg-ink text-white hover:bg-ink hover:text-white active:bg-ink active:text-white'
              : 'hover:bg-panel-hover'
          )}
        >
          <tool.icon className="w-4 h-4" />
        </Button>
      ))}
    </div>
  );
};
