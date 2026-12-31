// Puts the issue drawings named in web/lib/icons.ts in one file, web/public/icons.svg.
//   cd web && node ../tools/build_icons.mjs
import { writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { pathToFileURL } from "node:url";

const need = createRequire(path.resolve("package.json"));
const drawings = need("lucide-react"), { createElement } = need("react"), { renderToStaticMarkup } = need("react-dom/server");
const { ICONS, LOCAL } = await import(pathToFileURL(path.resolve("lib/icons.ts")));

const names = [...new Set([...Object.values(ICONS), LOCAL])].sort();
const symbols = names.map((name) => {
  if (!drawings[name]) throw new Error(`Lucide has no drawing named ${name}.`);
  const inside = renderToStaticMarkup(createElement(drawings[name])).replace(/^<svg[^>]*>|<\/svg>$/g, "").replace(/><\/(path|circle|rect|line|ellipse|polyline|polygon)>/g, "/>");
  return `<symbol id="${name}" viewBox="0 0 24 24">${inside}</symbol>`;
});
writeFileSync("public/icons.svg", `<svg xmlns="http://www.w3.org/2000/svg">\n${symbols.join("\n")}\n</svg>\n`);
console.log(`${names.length} drawings.`);
