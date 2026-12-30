// What a console's day says, from the integration's data (dashboard.py): no drawing, no text.
// Times are POSIX seconds, durations minutes.

const HOUR = 3600;

/** The console's day at `now`, with `add` minutes more being considered.
 *
 * `kind` is the one thing the card says: `waiting` (nothing heard yet), `closed` (PlayGuard is), `hidden` (asleep, and
 * its values are not kept), `night`, `locked`, `over`, `free` (no limit today) or `left`. */
export function today(console, now, add = 0) {
  const p = console.playguard;
  if (p.status !== "ok") return { kind: p.status, playing: null, sessions: [], give: false, stop: false };
  const limited = p.limit != null;
  const left = limited ? Math.max(0, p.left ?? 0) : null;
  const night = !p.unlocked && p.night_until != null && p.night_until > now;
  const kind = night ? "night" : p.locked && !p.unlocked ? "locked" : limited && left <= 0 ? "over" : limited ? "left" : "free";
  const playing = console.online && kind !== "night" && kind !== "locked" ? p.playing : null;

  // When play ends: the limit's end or bedtime, whichever comes first. With time to give, from now if none is left.
  const bed = !night && p.bed != null && p.bed > now ? p.bed : null;
  const ends = (minutes) => {
    const at = limited ? Math.max(now, p.as_of + (left + minutes) * 60) : Infinity;
    const end = Math.min(at, bed ?? Infinity);
    return Number.isFinite(end) ? end : null;
  };
  const running = playing != null && !p.unlocked && kind !== "over";
  const end = running ? ends(0) : null;
  const more = add && playing ? ends(add) : null;

  // The span drawn: from the hour before the first game, three hours back at least, to bedtime or midnight.
  const sessions = p.sessions.filter((s) => s.start < now).map((s) => ({ ...s, end: Math.min(s.end, now) }));
  const first = Math.min(now - 3 * HOUR, ...sessions.map((s) => s.start - HOUR / 2));
  const from = Math.max(p.day_start, p.day_start + Math.floor((first - p.day_start) / HOUR) * HOUR);
  const to = Math.max(night ? now : (bed ?? p.day_end), now + HOUR / 2);

  const able = console.control && !p.refused;
  return {
    kind,
    playing,
    sessions,
    left,
    limit: p.limit,
    minutes: p.minutes,
    end,
    more,
    bed,
    until: night ? p.night_until : null,
    bedFirst: add > 0 && more != null && more === end && more === bed,
    from,
    to,
    // How high the light stands: what is left of the day's limit.
    share: limited ? Math.min(1, (left + add) / Math.max(p.limit, 1)) : 1,
    give: able && limited && (kind === "left" || kind === "over"),
    stop: able && console.online && (kind === "left" || kind === "free"),
    refused: console.control && !!p.refused,
    unlocked: p.unlocked,
    asks: p.asks,
  };
}

const KEYS = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"];
const sum = (list) => list.reduce((a, b) => a + b, 0);

/** The day of the week of a "YYYY-MM-DD" date, by the console's names. */
export const weekday = (date) => KEYS[new Date(`${date}T12:00:00Z`).getUTCDay()];

/** The seven days up to today, for everyone or for the account `who` (its id).
 *
 * The limit is the console's: an account's days have none, and stand in everyone's (`all`). */
export function week(console, who = null) {
  const { week: w, rules, limit } = console.playguard;
  const person = w.people.find((p) => p.id === who) ?? null;
  const mine = person ? person.minutes : w.minutes;
  const days = w.days.map((date, i) => {
    const today = i === w.days.length - 1;
    const usual = today ? limit : rules.limits[weekday(date)];
    const max = person || !rules.on ? null : (usual ?? null);
    const over = max == null ? 0 : Math.max(0, mine[i] - max);
    return { date, today, minutes: mine[i], all: Math.max(w.minutes[i], mine[i]), limit: max, over };
  });
  const total = sum(mine);
  return { person, days, total, average: total / 7, top: Math.max(60, ...days.map((d) => Math.max(d.all, d.limit ?? 0))) };
}

/** The games most played on the day `i` of the week, or in all of it: [{...game, played}]. */
export function played(console, i = null, count = 4) {
  return console.playguard.week.games
    .map((game) => ({ ...game, played: i == null ? sum(game.minutes) : game.minutes[i] }))
    .filter((game) => game.played > 0)
    .sort((a, b) => b.played - a.played)
    .slice(0, count);
}

/** The week's limits from the day `first` (0 is Sunday) on.
 *
 * `minutes`: a number, null without a limit, undefined when the console does not say. `waiting`: the same for what it
 * was asked and has not applied. `able`: whether this user may ask, on a console that takes orders. */
export function rules(console, first = 1) {
  const { rules: r, week: w, refused, limit, minutes: spent } = console.playguard;
  const now = weekday(w.days.at(-1));
  const days = KEYS.map((_, i) => KEYS[(first + i) % 7]).map((key) => {
    const day = { key, today: key === now, minutes: r.limits[key], waits: key in r.waiting, waiting: r.waiting[key] };
    return day;
  });
  const same = (keys) => (keys.every((k) => k in r.limits && r.limits[k] === r.limits[keys[0]]) ? { minutes: r.limits[keys[0]] } : null);
  const usual = r.limits[now];
  return {
    days,
    all: same(KEYS),
    split: [same(KEYS.slice(1, 6)), same(["sat", "sun"])],
    able: console.control && !refused,
    // The minutes added to today's limit stay added when the day's limit changes.
    extra: limit != null && usual != null ? Math.max(0, limit - usual) : 0,
    spent: spent ?? 0,
  };
}

/** Whether today's play would stop with `minutes` as today's limit. */
export const stops = (r, day, minutes) => day.today && minutes != null && r.spent > 0 && r.spent >= minutes + r.extra;

export const STEP = 15;
const MOST = 1440 - STEP;

/** A limit one step up or down, on the quarter hours; from no limit, down to four hours. */
export function step(minutes, by) {
  if (minutes == null) return by < 0 ? 240 : null;
  const next = by < 0 ? Math.ceil(minutes / STEP) - 1 : Math.floor(minutes / STEP) + 1;
  return Math.min(MOST, Math.max(0, next * STEP));
}

/** The consoles in the order of the dashboard: by name, so that each keeps its place whoever plays. */
export function order(consoles, language) {
  return [...consoles].sort((a, b) => a.name.localeCompare(b.name, language));
}

// ---- The household: consoles linked in PlayGuard, which share one play time.

const groupOf = (c) => c.common.group ?? c.common.id;

/** The groups among `consoles`: each one's consoles that Home Assistant has, in the order given. */
export function households(consoles) {
  const groups = new Map();
  for (const c of consoles) {
    if (!c.common) continue;
    const key = groupOf(c);
    groups.set(key, [...(groups.get(key) ?? []), c]);
  }
  return [...groups.values()];
}

/** Who played on the group's consoles, today and over the seven days up to the latest day one of them tells.
 *
 * `table` is who is who (a parent says it in PlayGuard; null while no console told it). Each account counts once,
 * on its own console: under its person, else on its own, `matched` false. A person the table gives one account is
 * one the parent keeps apart. `parts` are the minutes on each console, by its row in `rows`. `uncounted` are the
 * consoles whose time by account is not known here. */
export function players(rows, table) {
  const weeks = rows.map((row) => row.console?.playguard?.week ?? null);
  const last = weeks.map((w) => w?.days.at(-1)).filter(Boolean).sort().at(-1) ?? null;
  const from = last && new Date(Date.parse(`${last}T12:00:00Z`) - 6 * 86400000).toISOString().slice(0, 10);
  const persons = new Map();
  const owner = new Map();
  for (const person of table ?? []) {
    for (const account of person.accounts) owner.set(`${account.console}/${account.uid.toUpperCase()}`, person);
  }
  const uncounted = [];
  rows.forEach((row, i) => {
    const week = weeks[i];
    if (!week?.accounts_known) {
      uncounted.push(row.name);
      return;
    }
    for (const account of week.people) {
      const key = `${row.id}/${account.id.toUpperCase()}`;
      const person = owner.get(key);
      const at = person ? `person:${person.id}` : `account:${key}`;
      let found = persons.get(at);
      if (!found) {
        found = { key: at, name: person?.name ?? account.name, matched: !!person, console: person ? null : i, today: new Map(), week: new Map() };
        persons.set(at, found);
      }
      week.days.forEach((day, d) => {
        const minutes = account.minutes[d] ?? 0;
        if (!minutes || day < from || day > last) return;
        found.week.set(i, (found.week.get(i) ?? 0) + minutes);
        if (day === last) found.today.set(i, (found.today.get(i) ?? 0) + minutes);
      });
    }
  });
  const played = (by) => [...by].sort(([a], [b]) => a - b).map(([console, minutes]) => ({ console, minutes }));
  const total = (by) => [...by.values()].reduce((sum, minutes) => sum + minutes, 0);
  return {
    matched: table != null,
    uncounted,
    persons: [...persons.values()].map(({ today, week, ...person }) => ({
      ...person,
      today: { minutes: total(today), parts: played(today) },
      week: { minutes: total(week), parts: played(week) },
    })),
  };
}

/** The orders for the group to be confirmed on one of its consoles, and what became of the last ones, oldest
 * first: {entity, payload, status, at, console}. Per order's entity, the newest one among the consoles. */
function asked(consoles) {
  const latest = new Map();
  for (const c of consoles)
    for (const order of c.common.orders ?? []) {
      if (!(latest.get(order.entity)?.at > order.at)) latest.set(order.entity, { ...order, console: c });
    }
  return [...latest.values()].sort((a, b) => a.at - b.at);
}

/** The play time a group shares, for the card of the console `id` (a device's; else the first group).
 *
 * Each console's agent tells the common time as it counts it, and Home Assistant works nothing out: the card says
 * what one of them tells, the `speaker`. It is the card's console while it is there, else the first of its group
 * that is, else the card's own, with what it last told. `kind` is the one thing the card says: `asleep` (no console
 * is there, and nothing is kept from today), `waiting`, `free` (no common limit), `over` or `left`.
 *
 * `rows` are the group's consoles, the speaker's first: `how` each one counts (`live`, `stale`: told on another
 * day, `unknown`: nothing told, `away`: out of reach), its minutes today, what is `kept` for it while it is away,
 * who played on it today and what is on, when Home Assistant has that console too. */
export function household(consoles, id = null) {
  const linked = (consoles || []).filter((c) => c.common);
  const mine = id ? linked.find((c) => c.device_id === id) : linked[0];
  if (!mine) return null;
  const here = [mine, ...linked.filter((c) => c !== mine && groupOf(c) === groupOf(mine))];
  const speaker = here.find((c) => c.online && !c.common.stale) ?? here.find((c) => !c.common.stale) ?? mine;
  const said = speaker.common;
  const row = (console_id, name, how, minutes, kept) => {
    const c = here.find((one) => one.common.id === console_id) ?? null;
    const there = how === "live" && (c ? c.online : true);
    return { id: console_id, name: c?.name ?? name, console: c, how, there, minutes, kept, playing: (there && c?.playguard?.playing) || null };
  };
  const rows = [
    row(said.id, speaker.name, speaker.online ? "live" : "away", said.own, 0),
    ...said.consoles.map((member) => row(member.id, member.name, member.how, member.minutes, member.set_aside)),
  ];
  const limited = said.limit != null;
  // What the group shares today: the day's limit and the extra time given to all.
  const extra = limited ? (said.extra ?? 0) : 0;
  const limit = limited ? said.limit + extra : null;
  const left = limited ? Math.max(0, said.left ?? 0) : null;
  const waiting = said.status === "waiting" || said.status == null || said.played == null;
  const kind = said.stale ? "asleep" : waiting ? "waiting" : !limited ? "free" : left <= 0 ? "over" : "left";
  const told = kind !== "asleep" && kind !== "waiting";
  return {
    speaker,
    consoles: here,
    rows,
    players: players(rows, said.people),
    kind,
    status: said.stale ? null : said.status,
    played: told ? said.played : null,
    left: told ? left : null,
    limit,
    quota: said.limit,
    extra,
    buffer: said.buffer,
    reserved: said.reserved ?? 0,
    // How high the light stands: what is left of the common limit.
    share: told && limited ? Math.min(1, left / Math.max(limit, 1)) : told ? 1 : 0,
    away: told ? rows.slice(1).filter((one) => one.how === "away") : [],
    conflict: said.conflict,
    pending: told && limited && !said.applied && speaker.online,
    asked: asked(here),
  };
}
