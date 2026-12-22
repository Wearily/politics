// The folder the site is served from ("" at the root of a domain). Links made
// with components/Go get this added for them; fetches and plain redirects do not.
export const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? "";
export const at = (path: string) => `${BASE}${path}`;

// The address of a page: pages are folders, so the path ends in a slash.
export const page = (href: string) => !href.startsWith("/") ? href : at(href.replace(/^([^?#]*[^/?#])(?=$|[?#])/, "$1/"));
