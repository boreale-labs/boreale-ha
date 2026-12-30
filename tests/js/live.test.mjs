// The site's made-up console (site/assets/live-data.js), read by the cards' own model.
import assert from "node:assert/strict";
import { test } from "node:test";

import { household, rules, today, week } from "../../custom_components/boreale/www/model.js";
import { SCHEMA as READ } from "../../custom_components/boreale/www/store.js";
import { Demo, ICONS, SCHEMA } from "../../site/assets/live-data.js";

const HOUR = 3600;
const NOON = Date.UTC(2026, 11, 23, 12) / 1000; // a Wednesday

function demo(at = NOON) {
  const clock = { now: at };
  const one = new Demo("Living room", "School week", () => clock.now);
  return { one, clock, console: () => one.message().consoles[0], day: () => today(one.message().consoles[0], clock.now) };
}

test("the cards read its data", () => {
  assert.equal(SCHEMA, READ);
  const { console } = demo();
  assert.ok(console().playguard.sessions.every((s) => ICONS[s.app_id]));
  const w = week(console());
  assert.equal(w.days.length, 7);
  assert.equal(w.days.at(-1).minutes, console().playguard.minutes);
  assert.ok(w.days.some((d) => d.over));
  for (const i of w.days.keys()) {
    const { minutes, people, games } = console().playguard.week;
    assert.equal(people[0].minutes[i] + people[1].minutes[i], minutes[i]);
    assert.equal(games[0].minutes[i] + games[1].minutes[i], minutes[i]);
  }
});

test("it is the afternoon there at any hour, in a zone browsers know", () => {
  for (let hour = 0; hour < 24; hour += 1) {
    const at = NOON - 12 * HOUR + hour * HOUR + 1234;
    const { one, day } = demo(at);
    const there = new Intl.DateTimeFormat("en", { hour: "numeric", hourCycle: "h23", timeZone: one.zone });
    assert.equal(there.format(at * 1000), "16", one.zone);
    assert.equal(there.format(day().bed * 1000), "21", one.zone);
    assert.equal(day().kind, "left");
    assert.ok(day().end < day().bed);
  }
});

test("time given moves the end of play, and brings the game back", () => {
  const { one, day } = demo();
  const { left, end } = day();
  one.order("add_bonus_time", { minutes: 30 });
  assert.deepEqual([day().left, day().end], [left + 30, end + 30 * 60]);
  one.order("stop_today");
  assert.deepEqual([day().kind, day().playing, day().give], ["over", null, true]);
  one.order("add_bonus_time", { minutes: 15 });
  assert.deepEqual([day().kind, day().left], ["left", 15]);
  assert.ok(day().playing);
});

test("a limit set is the day's, and today's counts at once", () => {
  const { one, console, day } = demo();
  one.order("set_limits", { day: "sat", minutes: 1440 });
  one.order("set_limits", { day: "wed", minutes: 60 });
  const limits = Object.fromEntries(rules(console()).days.map((d) => [d.key, d.minutes]));
  assert.deepEqual([limits.sat, limits.wed], [null, 60]);
  assert.equal(day().kind, "over");
  one.order("set_limits", { day: "wed", minutes: 1440 });
  assert.equal(day().kind, "free");
  assert.throws(() => one.order("unknown"));
});

test("the minutes that pass are played, until none is left", () => {
  const { one, clock, day } = demo();
  const { left, minutes } = day();
  for (let i = 0; i < left + 5; i += 1) {
    clock.now += 60;
    one.minute();
  }
  assert.deepEqual([day().kind, day().minutes], ["over", minutes + left]);
});

test("linked to another console, it shares its time with it", () => {
  const { one, console } = demo();
  assert.equal(console().common, null);
  one.linked = "Kids room";
  const home = household([console()]);
  const { minutes, limit, left } = console().playguard;
  assert.deepEqual([home.kind, home.left, home.played, home.limit], ["left", left, minutes + 40, limit + 40]);
  assert.equal(home.played + home.left, home.limit);
  assert.deepEqual(home.rows.map((row) => [row.name, row.minutes, row.there]), [["Living room", minutes, true], ["Kids room", 40, true]]);
  one.order("add_bonus_time", { minutes: 30 });
  assert.equal(household([console()]).left, left + 30);
});
