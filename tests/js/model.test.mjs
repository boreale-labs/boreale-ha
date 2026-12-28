// The day and the dashboard's views, from the data alone: node --test tests/js/*.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

import { played, rules, step, stops, today, week, weekday } from "../../custom_components/boreale/www/model.js";
import { Format } from "../../custom_components/boreale/www/format.js";
import { generate, section } from "../../custom_components/boreale/www/views.js";

const HOUR = 3600;
const DAY = 1_798_000_000; // midnight, for these tests
const NOW = DAY + 16 * HOUR;
const GAME = { app_id: "01", name: "Starlit Garden", icon: null };

const KART = { app_id: "02", name: "Comet Kart Racers", icon: null };
// Up to Wednesday 23 December 2026.
const WEEK = {
  days: ["2026-12-17", "2026-12-18", "2026-12-19", "2026-12-20", "2026-12-21", "2026-12-22", "2026-12-23"],
  minutes: [65, 145, 112, 0, 192, 105, 95],
  people: [
    { id: "a", name: "Léa", minutes: [25, 100, 40, 0, 96, 60, 53] },
    { id: "b", name: "Tom", minutes: [40, 45, 72, 0, 96, 45, 42] },
  ],
  games: [
    { ...KART, minutes: [20, 55, 48, 0, 72, 35, 0] },
    { ...GAME, minutes: [45, 90, 64, 0, 120, 70, 95] },
  ],
};
const LIMITS = { sun: 180, mon: 150, tue: 150, wed: 150, thu: 150, fri: 150, sat: null };
const RULES = { on: true, limits: LIMITS, waiting: {}, bed: null, profile: null, entities: {} };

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
    week: WEEK,
    rules: RULES,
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

const WORDS = { today: "Today", week: "Week", rules: "Rules", pulka: "Pulka", gone: "gone", empty: "none", silent: "no answer" };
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

test("the week: what everyone played against each day's limit", () => {
  const w = week(console_());
  assert.deepEqual([w.total, w.average, w.person], [714, 102, null]);
  assert.deepEqual(w.days.map((d) => d.limit), [150, 150, null, 180, 150, 150, 150]);
  assert.deepEqual(w.days.map((d) => d.over), [0, 0, 0, 0, 42, 0, 0]);
  assert.equal(week(console_({ limit: 210 })).days[6].limit, 210); // today's, with the time added
  assert.ok(week(console_({ rules: { ...RULES, on: false } })).days.every((d) => d.limit == null && !d.over));
});

test("the week of one player has no limit of its own, and an unknown player is everyone", () => {
  const w = week(console_(), "a");
  assert.deepEqual([w.person.name, w.total, w.days[4].minutes, w.days[4].all], ["Léa", 374, 96, 192]);
  assert.ok(w.days.every((d) => d.limit == null && !d.over));
  assert.equal(week(console_(), "gone").person, null);
});

test("the games of the week, or of a day, the most played first", () => {
  const names = (...args) => played(console_(), ...args).map((g) => [g.name, g.played]);
  assert.deepEqual(names(), [["Starlit Garden", 484], ["Comet Kart Racers", 230]]);
  assert.deepEqual(names(6), [["Starlit Garden", 95]]);
  assert.deepEqual(names(3), []);
});

test("the rules, from the user's first day of the week on", () => {
  const r = rules(console_(), 1);
  assert.deepEqual(r.days.map((d) => d.key), ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]);
  assert.equal(r.days.find((d) => d.today).key, weekday("2026-12-23"));
  assert.equal(r.all, null);
  assert.deepEqual(r.split, [{ minutes: 150 }, null]);
  const same = rules(console_({ rules: { ...RULES, limits: { ...LIMITS, sat: 180 } } }), 0);
  assert.deepEqual([same.days[0].key, same.split[1]], ["sun", { minutes: 180 }]);
});

test("a limit asked for and not applied yet is said apart", () => {
  const [mon, tue] = rules(console_({ rules: { ...RULES, waiting: { mon: null } } }), 1).days;
  assert.deepEqual([mon.minutes, mon.waits, mon.waiting, tue.waits], [150, true, null, false]);
});

test("the rules are changed by who may, on a console that takes orders", () => {
  assert.equal(rules(console_()).able, true);
  assert.equal(rules(console_({}, { control: false })).able, false);
  assert.equal(rules(console_({ refused: "policy_off" })).able, false);
  assert.equal(rules(console_({}, { online: false })).able, true); // its order waits
});

test("a new limit stops today's play once it is used up, time added included", () => {
  const r = rules(console_({ limit: 180 }));
  const [now, other] = [r.days.find((d) => d.today), r.days.find((d) => !d.today)];
  assert.deepEqual([stops(r, now, 60), stops(r, now, 75), stops(r, now, null), stops(r, other, 0)], [true, false, false, false]);
});

test("a limit moves by quarter hours, within a day", () => {
  assert.deepEqual([step(100, 1), step(100, -1), step(105, 1), step(0, -1), step(1425, 1)], [105, 90, 120, 0, 1425]);
  assert.deepEqual([step(null, -1), step(null, 1)], [240, null]);
});

test("the days and the hours in the user's words", () => {
  const format = (language, locale = {}) => new Format({ language, locale: { language, ...locale }, config: { time_zone: "Asia/Tokyo" } });
  const fr = format("fr", { time_format: "24", first_weekday: "language" });
  assert.deepEqual([fr.weekday("sun"), fr.weekday("2026-12-23"), fr.weekday("mon", "short"), fr.first], ["Dimanche", "Mercredi", "Lun", 1]);
  assert.deepEqual([fr.hour("21:30:00"), fr.short(65), fr.short(0)], ["21:30", "1:05", "0:00"]);
  assert.equal(format("en", { first_weekday: "saturday" }).first, 6);
});

test("the week and the rules have their views, for the consoles with PlayGuard", () => {
  const consoles = [console_(), console_({}, { name: "Upstairs", device_id: "u", playguard: null, pulka: PULKA })];
  const { views } = generate({}, consoles, WORDS, "en");
  assert.deepEqual(views.map((v) => [v.path, v.title, v.sections.length]), [["today", "Today", 2], ["week", "Week", 1], ["rules", "Rules", 1], ["pulka", "Pulka", 1]]);
  assert.deepEqual(views[2].sections[0].cards, [{ type: "custom:boreale-rules", device_id: "d1" }]);
  // Pulka's own view keeps its card there while it is closed, with the whole week.
  assert.deepEqual(views[3].sections[0].cards, [{ type: "custom:boreale-pulka", device_id: "u", full: true }]);
  assert.deepEqual(generate({}, consoles.slice(1), WORDS, "en").views.map((v) => v.path), ["today", "pulka"]);
  assert.equal(generate({}, consoles.slice(0, 1), WORDS, "en").views.length, 3);
});

test("a section shows one console: the one chosen, else the first with PlayGuard", () => {
  const upstairs = console_({}, { name: "Attic", device_id: "u", playguard: null, pulka: PULKA });
  const cards = (config, consoles) => section(config, consoles, WORDS, "en").cards.map((c) => c.device_id ?? c.content);
  assert.deepEqual(cards({}, [upstairs, console_()]), ["d1", "d1"]);
  assert.deepEqual(cards({ device_id: "u" }, [upstairs, console_()]), ["u"]);
  assert.deepEqual([cards({ device_id: "x" }, [upstairs]), cards({}, []), cards({}, null)], [["gone"], ["none"], ["no answer"]]);
});
