// The folder the site is served from ("" at the root of a domain). Links made
// with next/link get this added for them; fetches and plain redirects do not.
export const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? "";
export const at = (path: string) => `${BASE}${path}`;
