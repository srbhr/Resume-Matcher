import type { SVGProps } from 'react';

export type IconProps = SVGProps<SVGSVGElement> & {
  /** Width and height. Defaults to 1em, the size of the surrounding text. */
  size?: number | string;
};

/**
 * The frame every icon in this folder draws in: a 24-unit box filled with the text colour.
 * Holes are cut by the path itself, so they show whatever is behind the icon. An accent
 * part (`.icon-accent`) paints in orange. Props such as `className` and `aria-hidden` go
 * on the <svg>.
 */
export function IconSvg({ size = '1em', children, ...props }: IconProps) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      width={size}
      height={size}
      fill="currentColor"
      viewBox="0 0 24 24"
      {...props}
    >
      {children}
    </svg>
  );
}
