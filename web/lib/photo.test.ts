import assert from "node:assert/strict";
import { test } from "node:test";
import { photoFiles } from "./photo.ts";

const COMMONS = "https://commons.wikimedia.org/wiki/Special:FilePath/Pat%20Doe%2C%202020.jpg";
const widths = (size: number) => { const { src, srcSet } = photoFiles(COMMONS, size); return [...(srcSet ?? src).matchAll(/width=(\d+)/g)].map((m) => Number(m[1])); };

test("a small photo asks for a small file, and a dense screen for one size up", () => {
  assert.deepEqual(widths(40), [60, 120]);
  assert.deepEqual(widths(48), [60, 120]);
  assert.deepEqual(widths(64), [60, 120]);
  assert.deepEqual(widths(96), [120, 250]);
});
test("the file name survives, and the original is never asked for", () => {
  assert.match(photoFiles(COMMONS, 48).src, /file\/Pat_Doe%2C_2020\.jpg&width=60$/);
});
test("a photo on another site is asked for as it is, over https", () => {
  assert.deepEqual(photoFiles("http://a.gov/02B.gif?v=1", 48), { src: "https://a.gov/02B.gif?v=1" });
});
