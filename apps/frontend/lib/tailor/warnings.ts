/** The extras a save writes beside the resume, as the server's warning codes name them. */
const EXTRAS = ['title', 'cover_letter', 'outreach', 'interview_prep'] as const;

/** Which extras a save could not write, from its `warnings` ("OUTREACH_FAILED: ..."). */
export const failedExtras = (warnings: string[] | undefined) =>
  EXTRAS.filter((extra) =>
    warnings?.some((warning) => warning.startsWith(`${extra.toUpperCase()}_FAILED:`))
  );
