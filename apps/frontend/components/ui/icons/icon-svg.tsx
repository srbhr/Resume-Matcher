import type { SVGProps } from 'react';

export type IconProps = SVGProps<SVGSVGElement> & {
  /** Width and height. Defaults to 1em, the size of the surrounding text. */
  size?: number | string;
};

/**
 * The frame every icon in this folder draws in: Phosphor's 256-unit box, filled with the
 * text colour, as @phosphor-icons/react drew it. Props such as `className` and
 * `aria-hidden` go on the <svg>.
 */
export function IconSvg({ size = '1em', children, ...props }: IconProps) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      width={size}
      height={size}
      fill="currentColor"
      viewBox="0 0 256 256"
      {...props}
    >
      {children}
    </svg>
  );
}
