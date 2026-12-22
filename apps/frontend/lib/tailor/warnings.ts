/** The extras a save writes beside the resume, as the server's warning codes name them. */
const EXTRAS = ['title', 'cover_letter', 'outreach', 'interview_prep'] as const;

/** Which extras a save could not write, from its `warnings` ("OUTREACH_FAILED: ..."). */
export const failedExtras = (warnings: string[] | undefined) =>
  EXTRAS.filter((extra) =>
    warnings?.some((warning) => warning.startsWith(`${extra.toUpperCase()}_FAILED:`))
  );

/** The refinement pass did not finish, so the result is the one before it. */
export const refinementFailed = (warnings: string[] | undefined) =>
  Boolean(warnings?.some((warning) => warning.startsWith('REFINEMENT_FAILED:')));
