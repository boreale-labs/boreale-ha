// Pulka: what downloads comes home along the shore, on a sled.
import { BorealeCard } from "./base.js";
import { glow, h, house, land, pine, s } from "./scene.js";

const ANSWER = 6000;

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
    this.pause = h("button", { type: "button", className: "push", onclick: () => this.#pause() });
    this.note = h("p", { className: "note strong", role: "status" });
    this.build(h("div", { className: "row" }, this.room, this.pause), this.note);
  }

  show(c) {
    const p = c.pulka;
    const { format, wide, width } = this;
    const shore = 172;
    const open = p.open && c.online;
    const busy = open && p.pending > 0;
    this.frame(shore, 34);
    this.name.textContent = this.config.device_id && !c.playguard ? `Pulka · ${c.name}` : "Pulka";
    this.now.replaceChildren(h("span", {}, c.online ? "" : format.t("asleep")));

    const title = (text) => h("div", { className: "title" }, text);
    const lines = [];
    if (!open) lines.push(title(format.t("pulka_closed")));
    else if (!busy) lines.push(title(format.t("nothing")));
    else {
      lines.push(title(p.progress == null ? format.t("downloads", { n: p.pending }) : format.percent(p.progress)));
      if (p.progress != null) {
        lines[0].classList.add("large");
        lines.push(h("div", { className: "line" }, format.t("downloads", { n: p.pending })));
      }
    }
    const more = open && p.failed ? format.t("failures", { n: p.failed }) : p.last_installed && format.t("last", { a: p.last_installed });
    if (more) lines.push(h("div", { className: "detail short" }, more));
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
    const standing = [pine(16, 30), pine(30, 19), pine(home - 58, 30), house(home, wide ? 0.48 : 0.42, open)];
    front.push(land(width, shore, ...standing, ...(busy ? [sled] : [])));
    if (busy) {
      const bar = (end, fill) => s("rect", { x: x0, y: shore + 9, width: Math.max(8, end - x0), height: 8, rx: 4, fill });
      front.push(bar(x1, "var(--track)"), bar(x, "var(--accent)"));
    }
    this.front.replaceChildren(...front);

    this.room.textContent = p.free == null ? "" : format.t("room", { a: format.gigabytes(p.free) });
    this.pause.hidden = !busy || !p.running || !p.pause || !c.control;
    this.pause.disabled = this.#busy;
    this.pause.textContent = format.t("pause");
    if (this.note.textContent !== this.#answer) this.note.textContent = this.#answer;
    this.under.hidden = !this.room.textContent && this.pause.hidden && !this.#answer;
  }

  async #pause() {
    this.#busy = true;
    this.draw();
    try {
      await this.hass.callService("button", "press", {}, { entity_id: this.console.pulka.pause }, false);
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
