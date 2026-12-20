import type { KeyboardEvent as ReactKeyboardEvent } from 'react';

/**
 * Whether this keydown belongs to an IME composition (Chinese, Japanese, Korean
 * input). There Enter confirms a conversion candidate and Escape cancels it, so a
 * handler must not treat either as submit or cancel. Safari clears `isComposing`
 * before the confirming keydown reaches script, but still reports keyCode 229.
 * Takes React's event or the DOM's (a document listener gets the DOM's).
 */
export function isImeComposing(event: ReactKeyboardEvent | KeyboardEvent): boolean {
  const native = 'nativeEvent' in event ? event.nativeEvent : event;
  return native.isComposing || event.keyCode === 229;
}

/**
 * How far an arrow key moves along a row of options: 1 forward, -1 back, 0 for any
 * other key. In a right-to-left page the row starts on the right, so ArrowLeft is forward.
 */
export function inlineStep(key: string, element: Element): number {
  const rtl = element.closest('[dir]')?.getAttribute('dir') === 'rtl';
  if (key === 'ArrowRight') return rtl ? -1 : 1;
  if (key === 'ArrowLeft') return rtl ? 1 : -1;
  return 0;
}
