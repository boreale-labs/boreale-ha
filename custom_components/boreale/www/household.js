// The household: consoles linked in PlayGuard share one play time. Each has its house on the shore, lit while it
// is there; the light stands as high as what is left for all of them.
import { BorealeCard } from "./base.js";
import { roof } from "./feasts.js";
import { household } from "./model.js";
import { glow, h, house, s } from "./scene.js";
import { store } from "./store.js";

const HOUSES = 4; // on the shore, at most: the list under it has them all
const PARTS = ["var(--part-1)", "var(--part-2)", "var(--part-3)", "var(--part-4)"];
const part = (i) => PARTS[i % PARTS.length];
// How the common time stands, as the agents say it.
const STATUS = { ok: "common_ok", degraded: "common_degraded", waiting: "common_waiting", isolated: "common_isolated" };

export class HouseholdCard extends BorealeCard {
  shows(console) {
    return console.common != null;
  }

  start() {
    this.heading = h("h3", {});
    this.list = h("ul", { className: "games parts" });
    // What is set for the group. Read only: the consoles take no order for it yet, the buttons will stand here.
    this.facts = h("div", { className: "settings" });
    this.where = h("p", { className: "note" });
    this.note = h("div", { role: "status" });
    this.build(this.note, this.heading, this.list, this.facts, this.where);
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
    this.#rows(home);
    this.#settings(home);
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

  /** Each console: its part of the day, how it counts, who played on it. */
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
          ...row.people.map((person) => `${person.name} ${format.duration(person.minutes)}`),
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
        home.limit != null && fact("common_limit", home.limit),
        home.buffer != null && fact("common_buffer", home.buffer),
        home.reserved > 0 && fact("common_reserved", home.reserved),
      ].filter(Boolean),
    );
    this.facts.hidden = !this.facts.childNodes.length;
    this.where.textContent = this.facts.hidden ? "" : format.t("common_where");
  }
}
