import assert from "node:assert/strict";
import { test } from "node:test";
import { iconFile } from "./icon.ts";

test("a Commons photo is read from the server that lets scripts use it", () => {
  assert.equal(iconFile("https://commons.wikimedia.org/wiki/Special:FilePath/Alexandria%20Ocasio-Cortez%20Official%20Portrait.jpg"),
    "https://upload.wikimedia.org/wikipedia/commons/thumb/4/4a/Alexandria_Ocasio-Cortez_Official_Portrait.jpg/120px-Alexandria_Ocasio-Cortez_Official_Portrait.jpg");
});

test("other sites' photos are used as they are, and none stays none", () => {
  assert.equal(iconFile("http://example.gov/a.jpg"), "https://example.gov/a.jpg");
  assert.equal(iconFile(null), null);
});
