// What the week and the rules share: seven days side by side on the shore, each one a button.
import { BorealeCard } from "./base.js";
import { h } from "./scene.js";

const DAYS = [0, 1, 2, 3, 4, 5, 6];
const EDGE = 14;

export class DaysCard extends BorealeCard {
  picked = null; // the day looked at, by its place

  shows(console) {
    return console.playguard != null;
  }

  build(...under) {
    super.build(...under);
    this.buttons = DAYS.map((i) => h("button", { type: "button", onclick: () => this.pick(i) }));
    this.days = h("div", { className: "days", role: "group" }, ...this.buttons);
    this.upper.after(this.days);
  }

  missing() {
    super.missing();
    this.days.hidden = true;
  }

  /** PlayGuard has nothing to show now: says why. True when that is all there is to say. */
  silent(c) {
    const { status } = c.playguard;
    this.days.hidden = this.controls.hidden = this.under.hidden = status !== "ok";
    this.card.classList.toggle("bare", status !== "ok");
    if (status === "ok") {
      this.dress(); // the days have the whole shore
      return false;
    }
    this.name.textContent = c.name;
    this.now.replaceChildren();
    this.frame(172, 34);
    this.back.replaceChildren();
    this.light.replaceChildren();
    this.front.replaceChildren(this.silence(172, c.online));
    this.words.replaceChildren(this.title(this.format.t(status === "hidden" ? "asleep" : status)));
    return true;
  }

  head(c) {
    this.name.textContent = c.name;
    this.now.replaceChildren(h("span", {}, c.online ? "" : this.format.t("asleep")));
  }

  title(text) {
    return h("div", { className: "title" }, text);
  }

  line(text, name = "line") {
    return h("div", { className: name }, text);
  }

  /** The shore for what stands `room` px high on it, under the words however many lines they take. */
  below(room, least) {
    this.upper.style.height = "auto";
    return Math.max(least, Math.round(this.upper.getBoundingClientRect().height) + room);
  }

  /** The place, with nothing to say on it. */
  silence(shore, lit) {
    const { wide, width } = this;
    const home = width - (wide ? 72 : 50);
    const size = wide ? 0.56 : 0.42;
    this.dress({ shore, home, lane: shore - 66 });
    return this.shore(shore, { home, size, lit, pines: [[8, 26], [width - 6, 34]], beside: [home - 145 * size, 28] });
  }

  /** The middle of each day, and the width one has. */
  columns() {
    const step = (this.width - 2 * EDGE) / 7;
    return { step, at: (i) => EDGE + step * (i + 0.5) };
  }

  /** The button over the day `i`, from `top` down `height` px; `label` is read out. */
  place(i, top, height, label, enabled = true) {
    const { step, at } = this.columns();
    const button = this.buttons[i];
    const box = { left: at(i) - step / 2 + 1, top, width: step - 2, height };
    for (const [name, value] of Object.entries(box)) button.style[name] = `${value.toFixed(1)}px`;
    button.setAttribute("aria-label", label);
    button.setAttribute("aria-pressed", String(this.picked === i));
    button.disabled = !enabled;
  }
}
