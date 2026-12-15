/** @type {import('next').NextConfig} */
export default {
  output: "export",        // plain files, served from a CDN
  trailingSlash: true,     // /race/tx/ is a folder with an index.html, which any file host can serve
};
