// The feasts of the dashboard are the sites' own: node --test tests/js/*.test.mjs
import assert from "node:assert/strict";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { test } from "node:test";

import { calendar } from "../../custom_components/boreale/www/calendar.js";

const WWW = new URL("../../custom_components/boreale/www/", import.meta.url);
const SITES = new URL("../../library/boreale-site/assets/feasts.js", import.meta.url);
const LANGUAGES = ["de", "en", "es", "es-419", "fr", "it", "ja", "ko", "nl", "pt", "pt-BR", "ru", "zh-Hans", "zh-Hant"];
const on = (text, language) => {
  const [year, month, day] = text.split("-").map(Number);
  return calendar(new Date(year, month - 1, day), language);
};

test("what tools/feasts.mjs makes is what is here", { skip: !existsSync(SITES) && "without the submodule" }, async () => {
  const { made } = await import("../../tools/feasts.mjs");
  const files = made();
  for (const [name, text] of Object.entries(files)) assert.equal(readFileSync(new URL(name, WWW), "utf8"), text, name);
  const drawings = readdirSync(new URL("feasts/", WWW)).map((name) => `feasts/${name}`);
  assert.deepEqual(drawings.sort(), Object.keys(files).filter((name) => name !== "calendar.js").sort());
});

test("each language has its feasts, and ordinary days", () => {
  assert.equal(on("2026-11-20", "fr"), null);
  assert.equal(on("2026-12-24", "fr").sky, "sleigh");
  assert.equal(on("2026-12-24", "ru").sky, "troika");
  assert.equal(on("2027-01-06", "fr").boat, "cake");
  assert.equal(on("2027-05-05", "ja").boat, "carps");
  assert.equal(on("2027-06-12", "pt-BR").boat, "roses");
  assert.equal(on("2027-06-12", "en"), null);
});

test("every drawing a day asks for is there", () => {
  const drawings = new Set(readdirSync(new URL("feasts/", WWW)));
  const asked = new Set();
  for (const language of LANGUAGES) {
    for (let day = 0; day < 731; day++) {
      const pieces = calendar(new Date(2027, 0, 1 + day), language) ?? {};
      if (pieces.shore) asked.add(`shore-${pieces.shore}.svg`);
      if (pieces.boat) asked.add(`boat-${pieces.boat}.svg`);
      if (pieces.sky) asked.add(`sky-${pieces.sky}.svg`);
    }
  }
  assert.ok(asked.size > 40);
  assert.deepEqual([...asked].filter((name) => !drawings.has(name)), []);
});
