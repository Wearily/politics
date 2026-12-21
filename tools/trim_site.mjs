// Deletes files from a finished build that no page asks for. Next writes every
// page's data twice: once whole (index.txt) and once in the segments the
// browser really fetches when a link is followed (__next.*.txt). The whole
// copies were a quarter of the site, which has to stay under GitHub Pages'
// 1 GB. If a browser ever did ask for one, it would load the page in full.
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
  // Only where the segments that replace it are there.
  if (entry.name === "index.txt" && existsSync(path.join(entry.parentPath, "__next._tree.txt"))) {
    unlinkSync(file);
    files += 1; bytes += size;
  } else kept += size;
}
console.log(`Removed ${files} unused files (${Math.round(bytes / 1e6)} MB). The site is ${Math.round(kept / 1e6)} MB.`);
