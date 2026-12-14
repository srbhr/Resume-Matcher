/**
 * Why the AI couldn't read an uploaded resume, as the backend records it
 * (apps/backend/app/services/processing_errors.py). Each has a sentence in
 * `processingErrors.*` that says what went wrong and what to do about it.
 */
export const PROCESSING_ERRORS = [
  'model_output',
  'model_unreachable',
  'model_auth',
  'model_timeout',
  'model_rate_limited',
  'model_rejected',
  'model_setup',
  'unknown',
] as const;

export type ProcessingError = (typeof PROCESSING_ERRORS)[number];

/**
 * The translation key for a failure's explanation, or null when there is nothing
 * more to say than "it failed" (no reason recorded, or one this app doesn't know).
 */
export function processingErrorKey(code: string | null | undefined): string | null {
  if (!code || code === 'unknown') return null;
  return (PROCESSING_ERRORS as readonly string[]).includes(code)
    ? `processingErrors.${code}`
    : null;
}
