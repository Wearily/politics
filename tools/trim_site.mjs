// Deletes files from a finished build that no page asks for. Next writes every
// page's data again as text files, for links that load a page's data in place
// of the page. This site's links are ordinary ones (web/components/Go.tsx), so
// nothing reads them, and they were a third of the site, which has to stay
// under GitHub Pages' 1 GB.
//   node tools/trim_site.mjs web/out
import { existsSync, readdirSync, statSync, unlinkSync } from "node:fs";
import path from "node:path";

const root = process.argv[2];
if (!root || !existsSync(path.join(root, "_next"))) throw new Error("Give the folder of a finished build.");
let files = 0, bytes = 0, kept = 0;
for (const entry of readdirSync(root, { recursive: true, withFileTypes: true })) {
  if (!entry.isFile()) continue;
  const file = path.join(entry.parentPath, entry.name);
  const size = statSync(file).size;
  // Only beside or below a finished page, and only the names Next gives them.
  if (entry.name === "index.txt" || /^__next\..*\.txt$/.test(entry.name)) {
    unlinkSync(file);
    files += 1; bytes += size;
  } else kept += size;
}
console.log(`Removed ${files} unused files (${Math.round(bytes / 1e6)} MB). The site is ${Math.round(kept / 1e6)} MB.`);
