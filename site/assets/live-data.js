// The made-up living room behind the home page's live cards: what the integration would send them
// (custom_components/boreale/dashboard.py), and what the console would make of their orders. Nothing leaves the page.

export const SCHEMA = 1; // the data's, as dashboard.py writes it
const HOUR = 3600;
const AFTERNOON = 16; // it is a little after four there, whatever the visitor's hour
const DAYS = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"];
const GARDEN = { app_id: "0100A00000010000", name: "Starlit Garden", icon: "1" };
const KARTS = { app_id: "0100A00000020000", name: "Comet Kart Racers", icon: "1" };
// tools/capture_home_assistant.py's icon() of each game, at 96 px.
export const ICONS = {
  [GARDEN.app_id]: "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",
  [KARTS.app_id]: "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",
};
// The six days before today, the oldest first: minutes of each game, and Léa's share.
const ELSEWHERE = 40; // minutes played today on the console linked to the living room
const BEFORE = [
  { garden: 45, karts: 20, lea: 25 },
  { garden: 90, karts: 55, lea: 100 },
  { garden: 64, karts: 48, lea: 40 },
  { garden: 0, karts: 0, lea: 0 },
  { garden: 120, karts: 72, lea: 96 },
  { garden: 70, karts: 35, lea: 60 },
];

/** How many hours the living room is ahead of UTC, for it to be the afternoon there. */
const ahead = (now) => {
  const hours = AFTERNOON - Math.floor((now / HOUR) % 24);
  return hours > 12 ? hours - 24 : hours;
};

export class Demo {
  #now;
  #start; // midnight there
  #playing = true;
  #given = 0;
  #shared = 0; // extra time given to the whole household
  #buffer = 15;
  #limits = { sun: 180, mon: 150, tue: 150, wed: 150, thu: 150, fri: 150, sat: 180 };
  #left;
  #garden = 63;
  #karts = 32;
  #sessions;
  linked = null; // the name of a console linked to this one: they share their play time (the household's card)

  /** `name` is the console's, `profile` its profile's, `now` a function giving the time in seconds. */
  constructor(name, profile, now = () => Date.now() / 1000) {
    this.name = name;
    this.profile = profile;
    this.#now = now;
    const at = now();
    const offset = ahead(at);
    // The time zones named after an offset have its sign the other way round.
    this.zone = offset ? `Etc/GMT${offset > 0 ? "-" : "+"}${Math.abs(offset)}` : "UTC";
    this.#start = Math.floor((at + offset * HOUR) / (24 * HOUR)) * 24 * HOUR - offset * HOUR;
    this.offset = offset;
    this.#left = this.#limits[this.today] - this.#played;
    const session = (game, from, to) => ({ ...game, start: at - from * 60, end: to ? at - to * 60 : Infinity });
    this.#sessions = [session(KARTS, 330, 298), session(GARDEN, 214, 176), session(GARDEN, 25, 0)];
  }

  #date(back) {
    return new Date((this.#start + this.offset * HOUR - back * 24 * HOUR) * 1000);
  }

  get today() {
    return DAYS[this.#date(0).getUTCDay()];
  }

  get #played() {
    return this.#garden + this.#karts;
  }

  /** The limit of today, with the time added. */
  get #limit() {
    const usual = this.#limits[this.today];
    return usual == null ? null : usual + this.#given;
  }

  /** What `boreale/dashboard/subscribe` answers. */
  message() {
    const now = this.#now();
    const days = [...BEFORE, { garden: this.#garden, karts: this.#karts, lea: this.#garden - 10 }];
    const week = {
      days: days.map((_, i) => this.#date(6 - i).toISOString().slice(0, 10)),
      minutes: days.map((d) => d.garden + d.karts),
      people: [
        { id: "a", name: "Léa", minutes: days.map((d) => d.lea) },
        { id: "b", name: "Tom", minutes: days.map((d) => d.garden + d.karts - d.lea) },
      ],
      games: [
        { ...GARDEN, minutes: days.map((d) => d.garden) },
        { ...KARTS, minutes: days.map((d) => d.karts) },
      ],
    };
    const playguard = {
      status: "ok",
      minutes: this.#played,
      limit: this.#limit,
      left: this.#limit == null ? null : this.#left,
      playing: this.#playing ? GARDEN : null,
      as_of: now,
      bed: this.#start + 21 * HOUR,
      night_until: null,
      locked: false,
      unlocked: false,
      refused: null,
      asks: false,
      day_start: this.#start,
      day_end: this.#start + 24 * HOUR,
      sessions: this.#sessions.map((s) => ({ ...s })),
      week: { ...week, accounts_known: true },
      rules: {
        on: true,
        limits: { ...this.#limits },
        waiting: {},
        bed: ["21:00:00", "07:00:00"],
        profile: this.profile,
        entities: {}, // none to open here
      },
    };
    // Linked, the living room's limit is what the other console left of the common one.
    const common = this.linked && {
      id: "demo",
      group: "home",
      status: "ok",
      stale: false,
      played: this.#played + ELSEWHERE,
      left: this.#limit == null ? null : this.#left,
      limit: this.#limit == null ? null : this.#limit + ELSEWHERE,
      extra: this.#shared,
      buffer: this.#buffer,
      reserved: 0,
      own: this.#played,
      applied: true,
      conflict: false,
      // Who is who, said in PlayGuard: Léa's account on each console is one person. Tom's two are not matched yet.
      people: [{ id: "p1", name: "Léa", accounts: [{ console: "demo", uid: "a" }, { console: "other", uid: "a" }] }],
      consoles: [{ id: "other", name: this.linked, how: "live", minutes: ELSEWHERE, set_aside: 0 }],
    };
    const console = { entry_id: "demo", device_id: "demo", name: this.name, online: true, seen: now, control: true };
    const consoles = [{ ...console, playguard, common: common || null, pulka: null }];
    if (common) consoles.push(this.#other(console, week.days, common));
    return { schema: SCHEMA, consoles };
  }

  /** The console linked to this one, as the household's card reads it: who played there, today and before. */
  #other(console, days, common) {
    const played = (today, before) => [...days.slice(1).map((_, i) => before[i % before.length]), today];
    const people = [
      { id: "a", name: "Léa", minutes: played(ELSEWHERE - 15, [30, 0, 45]) },
      { id: "b", name: "Tom", minutes: played(15, [0, 20, 0]) },
    ];
    const week = { days, accounts_known: true, people };
    return { ...console, entry_id: "other", device_id: "other", name: this.linked, playguard: { week }, common: { ...common, id: "other" }, pulka: null };
  }

  /** A minute goes by. */
  minute() {
    if (!this.#playing) return;
    this.#garden += 1;
    if (this.#limit == null) return;
    this.#left = Math.max(0, this.#left - 1);
    if (!this.#left) this.#stop();
  }

  /** An order of the cards, by its action's name (services.yaml). */
  order(action, data) {
    if (action === "add_bonus_time") {
      this.#given += data.minutes;
      this.#left += data.minutes;
      this.#play();
    } else if (action === "add_group_bonus_time") {
      this.#shared += data.minutes;
      this.#left += data.minutes;
      this.#play();
    } else if (action === "set_group_offline_buffer") {
      this.#buffer = data.minutes;
    } else if (action === "stop_today") {
      this.#left = 0;
      this.#stop();
    } else if (action === "set_limits") {
      this.#limits[data.day] = data.minutes >= 1440 ? null : data.minutes;
      if (data.day !== this.today) return;
      this.#left = Math.max(0, (this.#limit ?? 0) - this.#played);
      if (this.#limit == null || this.#left) this.#play();
      else this.#stop();
    } else throw new Error(action);
  }

  #play() {
    if (this.#playing) return;
    this.#playing = true;
    this.#sessions.push({ ...GARDEN, start: this.#now(), end: Infinity });
  }

  #stop() {
    if (this.#playing) this.#sessions.at(-1).end = this.#now();
    this.#playing = false;
  }
}
