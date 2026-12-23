// The day and the dashboard's views, from the data alone: node --test tests/js/*.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

import { today } from "../../custom_components/boreale/www/model.js";
import { generate } from "../../custom_components/boreale/www/views.js";

const HOUR = 3600;
const DAY = 1_798_000_000; // midnight, for these tests
const NOW = DAY + 16 * HOUR;
const GAME = { app_id: "01", name: "Starlit Garden", icon: null };

function console_(day = {}, more = {}) {
  const playguard = {
    status: "ok",
    minutes: 95,
    limit: 150,
    left: 55,
    playing: GAME,
    as_of: NOW,
    bed: DAY + 21 * HOUR,
    night_until: null,
    locked: false,
    unlocked: false,
    refused: null,
    asks: false,
    day_start: DAY,
    day_end: DAY + 24 * HOUR,
    sessions: [{ ...GAME, start: NOW - HOUR, end: NOW + 5 }],
    ...day,
  };
  return { device_id: "d1", name: "Living room", online: true, seen: NOW, control: true, playguard, pulka: null, ...more };
}

test("play ends with the limit, or at bedtime when it comes first", () => {
  assert.equal(today(console_(), NOW).end, NOW + 55 * 60);
  const late = today(console_({ bed: NOW + 40 * 60 }), NOW, 30);
  assert.equal(late.end, NOW + 40 * 60);
  assert.equal(late.more, NOW + 40 * 60);
  assert.equal(late.bedFirst, true);
});

test("a minute that passes without news from the console does not move the end", () => {
  assert.equal(today(console_({ as_of: NOW - 600 }), NOW).end, NOW + 45 * 60);
});

test("more time is counted from the end, or from now when none is left", () => {
  assert.equal(today(console_(), NOW, 30).more, NOW + 85 * 60);
  const over = today(console_({ left: 0, as_of: NOW - 600 }), NOW, 15);
  assert.equal(over.kind, "over");
  assert.equal(over.end, null);
  assert.equal(over.more, NOW + 5 * 60);
});

test("no end without a limit nor a bedtime, nor while nobody plays", () => {
  assert.equal(today(console_({ limit: null, left: null, bed: null }), NOW).end, null);
  assert.equal(today(console_({ playing: null }), NOW).end, null);
  assert.equal(today(console_({ unlocked: true }), NOW).end, null);
  assert.equal(today(console_({}, { online: false }), NOW).end, null);
});

test("the night says until when, not tomorrow's bedtime", () => {
  const night = today(console_({ night_until: NOW + HOUR, bed: NOW + 20 * HOUR }), NOW);
  assert.deepEqual([night.kind, night.until, night.bed, night.give, night.stop], ["night", NOW + HOUR, null, false, false]);
  assert.equal(today(console_({ night_until: NOW + HOUR, unlocked: true }), NOW).kind, "left");
});

test("the buttons are for who may press them, on a console that takes them", () => {
  const can = (day, more) => {
    const { give, stop } = today(console_(day, more), NOW);
    return [give, stop];
  };
  assert.deepEqual(can(), [true, true]);
  assert.deepEqual(can({}, { control: false }), [false, false]);
  assert.deepEqual(can({ refused: "closed" }), [false, false]);
  assert.deepEqual(can({ limit: null, left: null }), [false, true]);
  assert.deepEqual(can({}, { online: false }), [true, false]);
  assert.deepEqual(can({ locked: true }), [false, false]);
});

test("the shore goes from before the first game to bedtime, and holds now", () => {
  const day = today(console_(), NOW);
  assert.equal(day.from, DAY + 13 * HOUR);
  assert.equal(day.to, DAY + 21 * HOUR);
  assert.equal(day.sessions[0].end, NOW);
  const early = today(console_({ sessions: [] }), DAY + 60);
  assert.equal(early.from, DAY);
  assert.ok(today(console_({ bed: null }), DAY + 24 * HOUR - 60).to > DAY + 24 * HOUR - 60);
});

test("a console that said nothing yet has nothing but that", () => {
  const day = today(console_({ status: "waiting" }), NOW);
  assert.deepEqual([day.kind, day.give, day.stop], ["waiting", false, false]);
});

const WORDS = { today: "Today", empty: "none", silent: "no answer" };
const PULKA = { open: true, entity: "sensor.progress" };

test("a console has its section, by name, whoever plays", () => {
  const consoles = [console_({}, { name: "Playroom", device_id: "b" }), console_({ playing: null }, { device_id: "a", pulka: PULKA })];
  const [view] = generate({}, consoles, WORDS, "en").views;
  assert.deepEqual(
    view.sections.map((s) => s.cards.map((c) => [c.type, c.device_id])),
    [[["custom:boreale-today", "a"], ["custom:boreale-pulka", "a"]], [["custom:boreale-today", "b"]]],
  );
  assert.deepEqual(view.sections[0].cards[1].visibility, [{ condition: "state", entity: "sensor.progress", state_not: "unavailable" }]);
});

test("Pulka alone always shows, and one console takes the width", () => {
  const { sections } = generate({ look: "theme" }, [console_({}, { playguard: null, pulka: PULKA })], WORDS, "en").views[0];
  assert.equal(sections[0].column_span, 2);
  assert.deepEqual(sections[0].cards, [{ type: "custom:boreale-pulka", device_id: "d1", look: "theme" }]);
});

test("without a console, the dashboard says where to add one, or that nothing answers", () => {
  const says = (consoles) => generate({}, consoles, WORDS, "en").views[0].sections[0].cards[0].content;
  assert.equal(says([]), "none");
  assert.equal(says(null), "no answer");
});
