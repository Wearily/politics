// Deletes files from a finished build that no page asks for. Next writes every
// page's data again as text files, for links that load a page's data in place
// of the page. This site's links are ordinary ones (web/components/Go.tsx), so
// nothing reads them, and they were a third of the site, which has to stay
// under GitHub Pages' 1 GB.
//   node tools/trim_site.mjs web/out
import { existsSync, mkdirSync, readFileSync, readdirSync, statSync, unlinkSync, writeFileSync } from "node:fs";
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

// Two records that turned out to be one person leave a page number behind. Its
// address goes on working: a small page there sends the reader to the page kept.
const numbers = JSON.parse(readFileSync(new URL("../data/person_numbers.json", import.meta.url), "utf8"));
const people = path.join(root, "candidate");
let moved = 0;
for (const key of Object.keys(numbers).filter((key) => key.startsWith("merged:"))) {
  const old = key.slice("merged:".length);
  let kept = numbers[key];
  while (numbers[`merged:${kept}`]) kept = numbers[`merged:${kept}`];      // joined, and then joined again
  const place = path.join(people, old);
  if (existsSync(place) || !existsSync(path.join(people, String(kept)))) continue;
  mkdirSync(place);
  writeFileSync(path.join(place, "index.html"), `<!doctype html><html lang="en"><meta charset="utf-8"><title>Moved · Politics</title>`
    + `<meta name="robots" content="noindex"><link rel="canonical" href="../${kept}/"><meta http-equiv="refresh" content="0; url=../${kept}/">`
    + `<p><a href="../${kept}/">This person’s page has moved.</a></p></html>\n`);
  moved += 1;
}
console.log(`${moved} old addresses send people to the page that was kept.`);
