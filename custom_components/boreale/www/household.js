// The household: consoles linked in PlayGuard share one play time. Each has its house on the shore, lit while it
// is there; the light stands as high as what is left for all of them. Extra time and the offline buffer are set
// from here for all of them: the order goes to one console, and the others follow.
import { BorealeCard } from "./base.js";
import { roof } from "./feasts.js";
import { household } from "./model.js";
import { glow, h, house, s } from "./scene.js";
import { store } from "./store.js";

const GIVES = [15, 30, 60];
const PREVIEW = 12000; // how long a first press waits for the second
const ANSWER = 6000; // how long what became of an order stays
const BUFFER_STEP = 5;
const HOUSES = 4; // on the shore, at most: the list under it has them all
const ASKED = { waiting: "ask_waiting", applied: "ask_applied", refused: "ask_refused", expired: "ask_expired" };
const PARTS = ["var(--part-1)", "var(--part-2)", "var(--part-3)", "var(--part-4)"];
const part = (i) => PARTS[i % PARTS.length];
// How the common time stands, as the agents say it.
const STATUS = { off: "common_off", ok: "common_ok", degraded: "common_degraded", waiting: "common_waiting", isolated: "common_isolated" };

export class HouseholdCard extends BorealeCard {
  #add = 0; // the minutes a first press shows
  #buffer = null; // the offline buffer being changed, to what
  #answer = null; // what became of the last order: {text, strong}
  #busy = false;
  #undo = 0;
  #home = null;
  #period = "today"; // of who played: "today" or "week"

  disconnectedCallback() {
    super.disconnectedCallback();
    clearTimeout(this.#undo);
    this.#clear();
  }

  shows(console) {
    return console.common != null;
  }

  start() {
    this.heading = h("h3", {});
    this.whoTitle = h("h3", {});
    const period = (name) => h("button", { type: "button", onclick: () => this.#see(name) });
    this.periods = { today: period("today"), week: period("week") };
    this.tabs = h("div", { className: "periods", role: "group" }, this.periods.today, this.periods.week);
    this.people = h("ul", { className: "games parts who" });
    this.apartTitle = h("h3", {});
    this.apart = h("ul", { className: "games parts who" });
    this.whoNote = h("div", {});
    this.who = h("div", { className: "players" }, h("div", { className: "head" }, this.whoTitle, this.tabs), this.people, this.apartTitle, this.apart, this.whoNote);
    this.list = h("ul", { className: "games parts" });
    // What is set for the group, and the two things that can be from here.
    this.facts = h("div", { className: "settings" });
    this.where = h("p", { className: "note" });
    this.note = h("div", { role: "status" });
    const button = (className, onclick) => h("button", { type: "button", className, onclick });
    this.gives = GIVES.map((minutes) => button("grow", () => this.#give(minutes)));
    this.givesTitle = h("h3", {});
    this.row = h("div", { className: "row", role: "group" }, ...this.gives);
    this.extra = h("div", { className: "give" }, this.givesTitle, this.row);
    this.less = button("", () => this.#step(-BUFFER_STEP));
    this.less.textContent = "−";
    this.value = h("span", { className: "value" });
    this.more = button("", () => this.#step(BUFFER_STEP));
    this.more.textContent = "+";
    this.set = button("chosen free", () => this.#setBuffer());
    this.bufferTitle = h("h3", {});
    this.stepper = h("div", { className: "stepper", role: "group" }, this.less, this.value, this.more, this.set);
    this.buffer = h("div", { className: "buffer" }, this.bufferTitle, this.stepper);
    this.answer = h("p", { className: "note", role: "status" });
    // The orders a console is to confirm, then what became of them.
    this.asked = h("ul", { className: "asked", role: "status" });
    this.build(this.note, this.who, this.heading, this.list, this.facts, this.extra, this.buffer, this.asked, this.answer, this.where);
  }

  show(c) {
    const { format, wide, width } = this;
    const home = household(store.consoles, c.device_id);
    const quiet = home.kind === "asleep" || home.kind === "waiting";
    const shore = wide ? 252 : quiet ? 206 : 276;
    this.card.classList.toggle("calm", quiet);
    this.frame(shore, 44);

    this.name.textContent = format.t("household");
    this.badge.hidden = this.kaihen.hidden = true; // several consoles: each one's is in the list
    const state = STATUS[home.status];
    this.now.replaceChildren(h("span", {}, home.kind === "asleep" ? this.away(home.speaker) : state ? format.t(state) : ""));
    this.words.replaceChildren(...this.#say(home));
    this.#paint(home, shore, width, wide);
    this.#tell(home);
    this.#players(home);
    this.#rows(home);
    this.#settings(home);
    this.#home = home;
    this.#orders(home);
  }

  // ---- The words.

  #figure(minutes) {
    const parts = this.format.duration(minutes).split(/(\d+)/).filter(Boolean);
    return h("div", { className: "figure" }, ...parts.map((piece) => (/\d/.test(piece) ? piece : h("small", {}, piece))));
  }

  #say(home) {
    const { format } = this;
    const title = (text) => h("div", { className: "title" }, text);
    if (home.kind === "asleep") return [title(this.away(home.speaker))];
    if (home.kind === "waiting") return [title(format.t("common_waiting"))];
    const said = [];
    if (home.kind === "free") said.push(title(format.t("free")));
    else if (home.kind === "over") said.push(title(format.t("over")));
    else said.push(this.#figure(home.left), h("div", { className: "line" }, format.t("common_left")));
    const played = format.duration(home.played);
    const text = home.limit == null ? format.t("common_played", { a: played }) : format.t("common_played_of", { a: played, b: format.duration(home.limit) });
    said.push(h("div", { className: "detail" }, text));
    return said;
  }

  // ---- The drawing.

  #paint(home, shore, width, wide) {
    const told = home.played != null;
    const rows = home.rows.slice(0, HOUSES);
    const size = (wide ? [0.5, 0.44, 0.38, 0.34] : [0.42, 0.36, 0.3, 0.26])[rows.length - 1];
    const step = 204 * size;
    // The houses, the first console's on the left; the last one's foot is where the others' cards have theirs.
    const last = width - 102 * size - (wide ? 22 : 10);
    const foot = (i) => last - (rows.length - 1 - i) * step;
    const lit = rows.map((row) => row.there);
    const strength = 0.7 / Math.sqrt(lit.filter(Boolean).length || 1);
    const front = rows.flatMap((_, i) => (lit[i] ? [glow(foot(i) - 12 * size, shore - 14, (wide ? 130 : 110) * size, strength)] : []));
    // The last one comes with the shore, and its feast; on a feast's day the others have their roof too.
    const others = rows.slice(0, -1).flatMap((_, i) => [house(foot(i), size, lit[i]), roof(this.feast, foot(i), size)].filter(Boolean));
    const place = { home: last, size, lit: lit.at(-1), pines: [[wide ? 34 : 14, 34], [wide ? 52 : 28, 22]], beside: [foot(0) - 112 * size, wide ? 40 : 30] };
    front.push(this.shore(shore, place, ...others));
    this.dress({ shore, home: last, lane: shore - (wide ? 160 : 108) });

    // Under the shore, the common limit: each console's part of it, what is kept for one that is away, the rest.
    const x0 = 20;
    const x1 = Math.max(x0 + 80, foot(0) - 102 * size - 18);
    const track = shore + 13;
    let at = x0;
    if (told && home.limit) {
      const px = (minutes) => ((x1 - x0) * Math.max(0, minutes)) / home.limit;
      front.push(s("clipPath", { id: "parts" }, s("rect", { x: x0, y: track - 4, width: x1 - x0, height: 8, rx: 4 })));
      const bars = [s("rect", { x: x0, y: track - 4, width: x1 - x0, height: 8, fill: "var(--track)" })];
      home.rows.forEach((row, i) => {
        for (const [minutes, fill] of [[row.minutes ?? 0, part(i)], [row.kept, "var(--late)"]]) {
          if (!minutes) continue;
          bars.push(s("rect", { x: at, y: track - 4, width: px(minutes) + 0.5, height: 8, fill }));
          at += px(minutes);
        }
      });
      front.push(s("g", { "clip-path": "url(#parts)" }, ...bars));
      at = Math.min(at, x1);
      const text = (x, words, attributes) => s("text", { x, y: track + 24, ...attributes }, words);
      front.push(text(x0, this.format.duration(home.played), { class: "strong" }));
      front.push(text(x1, this.format.duration(home.limit), { "text-anchor": "end", class: "muted" }));
    }

    // The light: over the shore while there is time, on the horizon once there is none.
    const awake = told && lit.some(Boolean);
    this.back.replaceChildren();
    if (awake) {
      const radius = wide ? 13 : 11;
      const high = shore - (home.share > 0 ? (wide ? 62 + 84 * home.share ** 0.7 : 52 + 50 * home.share ** 0.7) : 6);
      const x = home.limit ? Math.max(x0 + radius, at) : (x0 + x1) / 2;
      if (!this.light.childNodes.length) {
        const halo = glow(0, 0, radius * 4.2);
        halo.setAttribute("class", "halo");
        this.light.append(halo, s("circle", { cx: 0, cy: 0, r: radius }));
      }
      this.light.lastChild.setAttribute("fill", home.kind === "over" ? "var(--glow)" : "var(--light)");
      this.light.style.transform = `translate(${x.toFixed(1)}px, ${high.toFixed(1)}px)`;
      if (home.limit) front.push(s("circle", { cx: x, cy: track, r: 7.5, fill: "var(--light)", stroke: "var(--accent)", "stroke-width": "3" }));
    } else this.light.replaceChildren();
    this.front.replaceChildren(...front);
  }

  // ---- Under the shore.

  /** What a parent should know now: the settings in conflict first, then a console the others wait for. */
  #tell(home) {
    const { format } = this;
    const said = [];
    if (home.conflict) said.push(format.t("common_conflict"));
    // A console away with nothing kept for it changes no figure: its line in the list says it.
    for (const row of home.away) if (row.kept) said.push(format.t("common_away", { a: row.name, b: format.duration(row.kept) }));
    if (home.status === "isolated") said.push(format.t("common_isolated"));
    if (home.pending) said.push(format.t("common_pending", { a: home.speaker.name }));
    if (this.note.dataset.said === said.join("\n")) return; // a screen reader is told once
    this.note.dataset.said = said.join("\n");
    this.note.replaceChildren(...said.map((text) => h("p", { className: "note strong" }, text)));
  }

  #see(period) {
    this.#period = period;
    this.draw();
  }

  /** Who played, on every console together: each person's time, in the consoles' colours; then the accounts
   * nobody matched yet, each on its console. */
  #players(home) {
    const { format } = this;
    const { persons, matched, uncounted } = home.players;
    this.whoTitle.textContent = format.t("who");
    this.tabs.setAttribute("aria-label", format.t("who"));
    for (const [name, button] of Object.entries(this.periods)) {
      const on = name === this.#period;
      button.textContent = format.t(name);
      button.classList.toggle("chosen", on);
      button.setAttribute("aria-pressed", String(on));
    }
    const shown = persons
      .map((person) => ({ ...person, ...person[this.#period] }))
      .filter((person) => person.minutes > 0)
      .sort((a, b) => b.minutes - a.minutes || a.name.localeCompare(b.name, format.language));
    const most = Math.max(1, ...shown.map((person) => person.minutes));
    // An account is "not matched" only where matching could add it to another console's.
    const several = new Set(persons.flatMap((person) => person.week.parts.map((one) => one.console))).size > 1;
    const loose = several ? shown.filter((person) => !person.matched) : [];
    const known = several ? shown.filter((person) => person.matched) : shown;
    const item = (person) => {
      const letter = h("i", {}, person.name.trim().charAt(0).toLocaleUpperCase(format.language));
      const where = person.parts.map((one) => {
        const name = home.rows[one.console].name;
        return person.parts.length > 1 ? `${name} ${format.duration(one.minutes)}` : name;
      });
      const bar = h("div", { className: "split" });
      for (const one of person.parts) {
        const piece = h("div");
        piece.style.width = `${(100 * one.minutes) / most}%`;
        piece.style.background = part(one.console);
        bar.append(piece);
      }
      return h("li", {}, letter, h("b", {}, person.name), h("span", {}, format.duration(person.minutes)), h("small", {}, where.join(" · ")), bar);
    };
    this.people.replaceChildren(...known.map(item));
    this.apartTitle.textContent = format.t("who_apart");
    this.apartTitle.hidden = this.apart.hidden = !loose.length;
    this.apart.replaceChildren(...loose.map(item));
    const notes = [];
    if (!shown.length && uncounted.length < home.rows.length) notes.push(format.t(this.#period === "today" ? "who_nobody" : "week_empty"));
    if (loose.length) notes.push(format.t("who_match"));
    if (uncounted.length) notes.push(format.t("who_uncounted", { a: uncounted.join(", ") }));
    this.whoNote.replaceChildren(...notes.map((text) => h("p", { className: "note" }, text)));
    // Nothing to say of anyone: no section.
    this.who.hidden = !persons.length && !matched;
  }

  /** Each console: its part of the day, how it counts. */
  #rows(home) {
    const { format } = this;
    this.heading.textContent = format.t("common_consoles");
    const most = Math.max(home.limit ?? 0, ...home.rows.map((row) => (row.minutes ?? 0) + row.kept), 1);
    this.list.replaceChildren(
      ...home.rows.map((row, i) => {
        const letter = h("i", {}, row.name.trim().charAt(0).toLocaleUpperCase(format.language));
        letter.style.background = part(i);
        const how = { away: "common_out", stale: "common_stale", unknown: "common_unknown" }[row.how];
        const about = [
          how ? format.t(how) : row.playing?.name,
          row.kept ? format.t("common_kept", { a: format.duration(row.kept) }) : null,
        ].filter(Boolean);
        const share = h("div");
        share.style.width = `${(100 * (row.minutes ?? 0)) / most}%`;
        share.style.background = part(i);
        const name = h("b", {}, row.name, row.console?.switch2 ? h("em", { className: "badge" }, "Switch 2") : null);
        const minutes = row.minutes == null ? "–" : format.duration(row.minutes);
        return h("li", {}, letter, name, h("span", {}, minutes), about.length ? h("small", {}, about.join(" · ")) : null, h("div", {}, share));
      }),
    );
  }

  #settings(home) {
    const { format } = this;
    const fact = (key, minutes) => h("div", {}, h("span", {}, format.t(key)), h("b", {}, format.duration(minutes)));
    this.facts.replaceChildren(
      ...[
        home.quota != null && fact("common_limit", home.quota),
        home.extra > 0 && fact("common_extra", home.extra),
        home.reserved > 0 && fact("common_reserved", home.reserved),
      ].filter(Boolean),
    );
    this.facts.hidden = !this.facts.childNodes.length;
    this.where.textContent = home.quota == null ? "" : format.t("common_where");
  }

  // ---- The orders: extra time for everyone, and the offline buffer.

  #orders(home) {
    const { format } = this;
    // Under "ask" each order is confirmed on the console; an older agent or PlayGuard cannot, and takes none.
    const asks = !!home.speaker.playguard?.asks;
    const confirms = asks && !!home.speaker.playguard.confirms;
    const off = this.#busy || (asks && !confirms);
    this.givesTitle.textContent = format.t("common_extra");
    this.row.setAttribute("aria-label", format.t("common_extra"));
    this.extra.hidden = home.quota == null;
    this.gives.forEach((button, i) => {
      const chosen = this.#add === GIVES[i];
      const time = `+${format.duration(GIVES[i])}`;
      button.disabled = off;
      button.classList.toggle("chosen", chosen);
      button.textContent = chosen ? format.t("give", { a: time }) : time;
    });
    this.row.classList.toggle("picked", !!this.#add);
    this.buffer.hidden = home.buffer == null;
    const minutes = this.#buffer ?? home.buffer ?? 0;
    this.bufferTitle.textContent = format.t("common_buffer");
    this.stepper.setAttribute("aria-label", format.t("common_buffer"));
    this.value.textContent = format.duration(minutes);
    this.less.setAttribute("aria-label", `−${format.duration(BUFFER_STEP)}`);
    this.more.setAttribute("aria-label", `+${format.duration(BUFFER_STEP)}`);
    this.less.disabled = off || minutes <= 0;
    this.more.disabled = off || minutes >= 1440;
    this.set.hidden = this.#buffer === null || this.#buffer === home.buffer;
    this.set.disabled = off;
    this.set.textContent = format.t("save", { a: format.duration(minutes) });
    this.#asked(home);
    const usable = !this.extra.hidden || !this.buffer.hidden;
    // Once the list says what the console is asked, "sent" has nothing to add.
    const answer = this.#answer && (this.#answer.strong || this.#busy || !home.asked.length) ? this.#answer : null;
    const hint = asks && usable ? format.t(confirms ? "common_confirm" : "common_asks", { a: home.speaker.name }) : "";
    const said = answer?.text ?? hint;
    if (this.answer.textContent !== said) this.answer.textContent = said;
    this.answer.classList.toggle("strong", !!answer?.strong);
  }

  #asked(home) {
    const { format } = this;
    const mark = { waiting: "…", applied: "✓", refused: "✕", expired: "✕" };
    const said = home.asked.map((order) => {
      // The amount is in the name of the fixed buttons, else in the value.
      const amount = format.duration(Number(order.entity.match(/_(\d+)$/)?.[1] ?? order.payload));
      const what = format.t(order.entity === "group_offline_cap" ? "ask_buffer" : "ask_extra", { a: amount });
      return { status: order.status, text: format.t(ASKED[order.status], { a: order.console.name, b: what }) };
    });
    const key = JSON.stringify(said);
    if (this.asked.dataset.said === key) return; // a screen reader is told once
    this.asked.dataset.said = key;
    this.asked.replaceChildren(
      ...said.map(({ status, text }) => h("li", { className: status }, h("i", { "aria-hidden": "true" }, mark[status]), h("span", {}, text))),
    );
  }

  #clear() {
    this.#add = 0;
    this.#buffer = null;
    this.#answer = null;
  }

  #later(delay) {
    clearTimeout(this.#undo);
    this.#undo = setTimeout(() => {
      this.#clear();
      this.draw();
    }, delay);
  }

  /** A first press shows what it would give, the second one sends it. */
  #give(minutes) {
    if (this.#add === minutes) return this.#send("add_group_bonus_time", { minutes });
    this.#clear();
    this.#add = minutes;
    this.#later(PREVIEW);
    this.draw();
  }

  #step(by) {
    const from = this.#buffer ?? this.#home.buffer ?? 0;
    this.#clear();
    this.#buffer = Math.min(1440, Math.max(0, from + by));
    this.#later(PREVIEW);
    this.draw();
  }

  #setBuffer() {
    return this.#send("set_group_offline_buffer", { minutes: this.#buffer });
  }

  async #send(action, data) {
    clearTimeout(this.#undo);
    this.#clear();
    this.#busy = true;
    this.#answer = { text: this.format.t("sending") };
    this.draw();
    this.#answer = await this.order(this.#home.speaker, action, data);
    this.#busy = false;
    this.#later(this.#answer.strong ? 2 * ANSWER : ANSWER);
    this.draw();
  }
}
