import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { ICONS, LOCAL } from "./icons.ts";

test("every issue's drawing is in the shared file", () => {
  const file = readFileSync("public/icons.svg", "utf8");
  for (const name of [...Object.values(ICONS), LOCAL]) assert.ok(file.includes(`<symbol id="${name}"`), name);
});

test("every issue in the quiz has a drawing", () => {
  const bank = JSON.parse(readFileSync("public/data/bank.json", "utf8"));
  for (const axis of bank.axes) assert.ok(ICONS[axis.id], axis.id);
});
