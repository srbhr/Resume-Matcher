import type { CSSProperties } from 'react';

/** How thick the rule is, in px; the ticks stand on its inner edge. */
export const RULER_THICKNESS = 24;

/**
 * A drafting rule in millimetres along one edge of the sheet: a tick every 5 mm, a
 * longer one every 10, a number every 50. Its spacing follows the zoom (`pxPerMm`);
 * its ticks and numbers keep their size. The inner edge faces the sheet: the bottom
 * of a horizontal rule, the right of a vertical one. Pale grey, so the eye stays on
 * the sheet. Decorative. Server-safe.
 */
export function MmRuler({
  mm,
  pxPerMm,
  vertical = false,
  style,
}: {
  mm: number;
  pxPerMm: number;
  vertical?: boolean;
  style?: CSSProperties;
}) {
  const length = Math.round(mm * pxPerMm);
  const edge = RULER_THICKNESS - 0.5;
  let ticks = vertical ? `M${edge} 0V${length}` : `M0 ${edge}H${length}`;
  const numbers: { mm: number; at: number }[] = [];
  for (let m = 0; m < mm; m += 5) {
    const at = Math.round(m * pxPerMm) + 0.5;
    const from = RULER_THICKNESS - (m % 10 === 0 ? 9 : 5);
    ticks += vertical ? `M${from} ${at}H${RULER_THICKNESS}` : `M${at} ${from}V${RULER_THICKNESS}`;
    if (m > 0 && m % 50 === 0) numbers.push({ mm: m, at });
  }
  return (
    <svg
      aria-hidden="true"
      width={vertical ? RULER_THICKNESS : length}
      height={vertical ? length : RULER_THICKNESS}
      className="pointer-events-none absolute hidden overflow-visible font-mono text-xs tabular-nums print:hidden md:block"
      style={style}
    >
      <path d={ticks} className="stroke-shade" />
      {numbers.map(({ mm: label, at }) =>
        vertical ? (
          <text
            key={label}
            x="7"
            y={at}
            textAnchor="middle"
            dominantBaseline="central"
            transform={`rotate(-90 7 ${at})`}
            className="fill-key-edge"
          >
            {label}
          </text>
        ) : (
          <text key={label} x={at} y="11" textAnchor="middle" className="fill-key-edge">
            {label}
          </text>
        )
      )}
    </svg>
  );
}
