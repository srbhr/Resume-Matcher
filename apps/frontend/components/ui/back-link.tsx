import Link from 'next/link';
import { ArrowLeft } from '@/components/ui/icons/arrow-left';
import { buttonClass } from './button';
import { Hint } from './hint';

/**
 * The arrow-only Back that opens every page's toolbar row: an outline icon button,
 * named by its label, which is also its hint.
 */
export function BackLink({ label, href = '/dashboard' }: { label: string; href?: string }) {
  return (
    <Hint label={label}>
      <Link
        href={href}
        aria-label={label}
        className={buttonClass({ variant: 'outline', size: 'icon-sm', className: 'shrink-0' })}
      >
        <ArrowLeft aria-hidden="true" />
      </Link>
    </Hint>
  );
}
