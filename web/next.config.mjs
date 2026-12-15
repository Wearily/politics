// On GitHub Pages the site lives under /<repository>/, not at the root of a
// domain. BASE_PATH says where; it is empty everywhere else.
const basePath = process.env.BASE_PATH || "";

/** @type {import('next').NextConfig} */
export default {
  output: "export",        // plain files, served from a CDN
  trailingSlash: true,     // /race/tx/ is a folder with an index.html, which any file host can serve
  basePath,
  env: { NEXT_PUBLIC_BASE_PATH: basePath },
};
