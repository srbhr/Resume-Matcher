/** A short click under the finger, on phones whose browser offers it (Android; not iOS). */
export function tick(): void {
  if (typeof navigator !== 'undefined') navigator.vibrate?.(8);
}
