import { cn } from '@/lib/utils';

// 5×7 glyphs, one string per row; '.' is one column wide.
const GLYPHS: Record<string, string[]> = {
  '0': ['01110', '10001', '10011', '10101', '11001', '10001', '01110'],
  '1': ['00100', '01100', '00100', '00100', '00100', '00100', '01110'],
  '2': ['01110', '10001', '00001', '00010', '00100', '01000', '11111'],
  '3': ['11111', '00010', '00100', '00010', '00001', '10001', '01110'],
  '4': ['00010', '00110', '01010', '10010', '11111', '00010', '00010'],
  '5': ['11111', '10000', '11110', '00001', '00001', '10001', '01110'],
  '6': ['00110', '01000', '10000', '11110', '10001', '10001', '01110'],
  '7': ['11111', '00001', '00010', '00100', '01000', '01000', '01000'],
  '8': ['01110', '10001', '10001', '01110', '10001', '10001', '01110'],
  '9': ['01110', '10001', '10001', '01111', '00001', '00010', '01100'],
  '.': ['0', '0', '0', '0', '0', '0', '1'],
  '%': ['11001', '11010', '00010', '00100', '01000', '01011', '10011'],
};

/**
 * A number drawn in dot-matrix (the hero of its block: a match score, a count),
 * in the current text colour. Digits, '.' and '%' only. `dot` is the dot
 * diameter and `gap` the space between dots, in px. Read out as `label`, else
 * the value itself. Server-safe.
 */
export function DotMatrix({
  value,
  label,
  dot = 4,
  gap = 1.6,
  className,
}: {
  value: string;
  label?: string;
  dot?: number;
  gap?: number;
  className?: string;
}) {
  const pitch = dot + gap;
  const dots: Array<{ x: number; y: number }> = [];
  let x = 0;
  for (const char of value) {
    const glyph = GLYPHS[char];
    if (!glyph) throw new Error(`DotMatrix has no glyph for "${char}"`);
    glyph.forEach((row, r) =>
      [...row].forEach((bit, c) => {
        if (bit === '1') dots.push({ x: x + c * pitch + dot / 2, y: r * pitch + dot / 2 });
      })
    );
    x += (glyph[0].length + 1) * pitch;
  }
  const width = Math.max(0, x - pitch + dot);
  const height = 6 * pitch + dot;
  return (
    <svg
      role="img"
      aria-label={label ?? value}
      width={Math.round(width)}
      height={Math.round(height)}
      viewBox={`0 0 ${width.toFixed(1)} ${height.toFixed(1)}`}
      className={cn('h-auto max-w-full', className)}
    >
      {dots.map((d) => (
        <circle
          key={`${d.x.toFixed(1)}-${d.y.toFixed(1)}`}
          cx={d.x.toFixed(1)}
          cy={d.y.toFixed(1)}
          r={dot / 2}
          fill="currentColor"
        />
      ))}
    </svg>
  );
}
