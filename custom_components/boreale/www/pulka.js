// Pulka: what downloads comes home along the shore, on a sled.
import { BorealeCard } from "./base.js";
import { glow, h, s } from "./scene.js";
import { icon } from "./store.js";

const ANSWER = 6000;
const PARCELS = 3; // at the door, at most
const BESIDE = 4; // games listed beside the day; `full` (Pulka's own view) lists all it is given
// Pulka's own codes (its download::cause_name). Another one, "other" too, is left unsaid.
const CAUSES = [
  "cause_network",
  "cause_server",
  "cause_auth",
  "cause_gone",
  "cause_certificate",
  "cause_no_space",
  "cause_corrupt",
  "cause_server_gone",
  "cause_unsigned",
];

/** A game that came home, its corner at (x, 0). */
const parcel = (x, size) =>
  s(
    "g",
    { transform: `translate(${x} 0)` },
    s("rect", { class: "window", y: -size, width: 8, height: size, rx: 1 }),
    s("rect", { x: 3, y: -size, width: 2, height: size, fill: "var(--build-2)" }),
  );

export class PulkaCard extends BorealeCard {
  #answer = "";
  #busy = false;
  #undo = 0;

  shows(console) {
    return console.pulka != null;
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    clearTimeout(this.#undo);
  }

  start() {
    this.room = h("span", { className: "detail" });
    this.pause = h("button", { type: "button", className: "push", onclick: () => this.#order("pause") });
    this.resume = h("button", { type: "button", className: "push", onclick: () => this.#order("resume") });
    this.note = h("p", { className: "note", role: "status" });
    this.heading = h("h3", {});
    this.games = h("ul", { className: "games" });
    this.build(h("div", { className: "row" }, this.room, this.pause, this.resume), this.note, this.heading, this.games);
  }

  show(c) {
    const p = c.pulka;
    const { format, wide, width } = this;
    const shore = 172;
    const open = p.open && c.online;
    const busy = open && p.pending > 0;
    const paused = busy && !p.running && p.paused === p.pending;
    const full = this.config.full === true;
    const all = p.arrived ?? [];
    const arrived = full ? all : all.slice(0, BESIDE);
    this.frame(shore, 34);
    this.name.textContent = full || (this.config.device_id && !c.playguard) ? `Pulka · ${c.name}` : "Pulka";
    this.now.replaceChildren(h("span", {}, c.online ? "" : this.away(c)));

    const title = (text) => h("div", { className: "title" }, text);
    const lines = [];
    if (!open) lines.push(title(format.t("pulka_closed")));
    else if (!busy) lines.push(title(format.t("nothing")));
    else if (paused) lines.push(title(format.t("paused")), h("div", { className: "line" }, format.t("downloads", { n: p.pending })));
    else {
      lines.push(title(p.progress == null ? format.t("downloads", { n: p.pending }) : format.percent(p.progress)));
      if (p.progress != null) {
        lines[0].classList.add("large");
        lines.push(h("div", { className: "line" }, format.t("downloads", { n: p.pending })));
      }
    }
    if (busy && p.current) lines.push(h("div", { className: "detail short" }, p.current));
    // The last game is said here when the list below does not have it.
    if (p.last_installed && !arrived.length) lines.push(h("div", { className: "detail short" }, format.t("last", { a: p.last_installed })));
    this.words.replaceChildren(...lines);

    const x0 = 20;
    const x1 = width - (wide ? 100 : 82);
    const share = busy ? Math.min(100, Math.max(0, p.progress ?? 0)) / 100 : 1;
    const x = x0 + (x1 - x0) * share;
    const home = width - (wide ? 62 : 48);
    const sled = s(
      "g",
      { transform: `translate(${Math.max(x, x0 + 20).toFixed(1)} 0)` },
      s("path", { d: "M-17 -3Q-20 -3 -21 -7M-17 -3H15Q20 -3 21 -9", fill: "none", stroke: "var(--sled)", "stroke-width": "2.5", "stroke-linecap": "round" }),
      s("rect", { x: -13, y: -19, width: 26, height: 13, rx: 2.5, fill: "var(--accent)" }),
      s("rect", { class: "window", x: -2, y: -19, width: 4, height: 13 }),
    );
    const front = [];
    if (open) front.push(glow(home - 10, shore - 14, 54, 0.7));
    const today = arrived.filter((game) => game.today).length;
    const parcels = Array.from({ length: Math.min(PARCELS, today) }, (_, i) => parcel(home - 5 + i * 9, i === 1 ? 10 : 7));
    const place = { home, size: wide ? 0.48 : 0.42, lit: open, pines: [[16, 30], [30, 19]], beside: [home - 58, 30] };
    front.push(this.shore(shore, place, ...parcels, ...(busy ? [sled] : [])));
    this.dress({ shore, home, lane: wide || (busy && !paused) ? shore - 62 : null });
    if (busy) {
      const bar = (end, fill) => s("rect", { x: x0, y: shore + 9, width: Math.max(8, end - x0), height: 8, rx: 4, fill });
      front.push(bar(x1, "var(--track)"), bar(x, "var(--accent)"));
    }
    this.front.replaceChildren(...front);

    this.room.textContent = p.free == null ? "" : format.t("room", { a: format.gigabytes(p.free) });
    this.pause.hidden = !busy || !p.running || !p.pause || !c.control;
    this.pause.disabled = this.#busy;
    this.pause.textContent = format.t("pause");
    this.resume.hidden = !paused || !p.resume || !c.control;
    this.resume.disabled = this.#busy;
    this.resume.textContent = format.t("take_up");
    // Why, when Pulka says it and this card knows the word.
    const why = CAUSES.find((key) => key === `cause_${p.cause}`);
    const cause = why ? ` · ${format.t(why)}` : "";
    const missed = p.missed ? format.t("missed", { a: p.missed }) + cause : format.t("failures", { n: p.failed });
    const wrong = open && p.failed > 0;
    const note = this.#answer || (wrong && missed) || (paused && !p.resume && format.t("resume")) || "";
    if (this.note.textContent !== note) this.note.textContent = note;
    this.note.classList.toggle("strong", !!this.#answer || wrong);
    this.heading.textContent = full && p.week ? `${format.t("arrived")} · ${format.t("arrived_week", { n: p.week })}` : format.t("arrived");
    this.heading.hidden = this.games.hidden = !arrived.length;
    const now = Date.now() / 1000;
    this.games.replaceChildren(
      ...arrived.map((game) => {
        const image = icon(c, game);
        const picture = image ? h("img", { alt: "", src: image }) : h("i", {}, game.name.trim().charAt(0).toLocaleUpperCase(format.language));
        return h("li", {}, picture, h("b", {}, game.name), h("small", {}, format.since(game.at, now)));
      }),
    );
    this.under.hidden = !this.room.textContent && this.pause.hidden && this.resume.hidden && !note && !arrived.length;
    this.card.classList.toggle("bare", this.under.hidden);
  }

  async #order(name) {
    this.#busy = true;
    this.draw();
    try {
      await this.hass.callService("button", "press", {}, { entity_id: this.console.pulka[name] }, false);
      this.#answer = this.format.t("sent");
    } catch (error) {
      this.#answer = error?.message || this.format.t("failed");
    }
    this.#busy = false;
    clearTimeout(this.#undo);
    this.#undo = setTimeout(() => {
      this.#answer = "";
      this.draw();
    }, ANSWER);
    this.draw();
  }
}
