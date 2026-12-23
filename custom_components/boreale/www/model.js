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

/** The consoles in the order of the dashboard: by name, so that each keeps its place whoever plays. */
export function order(consoles, language) {
  return [...consoles].sort((a, b) => a.name.localeCompare(b.name, language));
}
