// The rules: each day's limit as the light's way across the sky, to change in place.
import { DaysCard } from "./days.js";
import { STEP, rules, step, stops } from "./model.js";
import { h, land, s } from "./scene.js";

const PATIENCE = 45000; // how long a change nobody confirms stays on the screen
const ANSWER = 6000;
const DIAL = 240; // minutes: the whole arc, but for a longer limit

export class RulesCard extends DaysCard {
  #edit = null; // {key, minutes}: the day being changed, and to what
  #sent = null; // the same, until the console's own limits say it
  #answer = null;
  #busy = false;
  #undo = 0;

  disconnectedCallback() {
    super.disconnectedCallback();
    clearTimeout(this.#undo);
    this.#edit = this.#sent = this.#answer = null;
    this.picked = null;
  }

  start() {
    const button = (className, onclick) => h("button", { type: "button", className, onclick });
    this.less = button("", () => this.#change((m) => step(m, -1)));
    this.more = button("", () => this.#change((m) => step(m, 1)));
    this.less.textContent = "−";
    this.more.textContent = "+";
    this.value = h("div", { className: "value" });
    this.free = button("free", () => this.#change(() => null));
    this.save = button("chosen", () => this.#send());
    this.cancel = button("", () => this.#close());
    this.editor = h(
      "div",
      { className: "editor", role: "group" },
      h("div", { className: "stepper" }, this.less, this.value, this.more, this.free),
      h("div", { className: "confirm" }, this.save, this.cancel),
    );
    this.note = h("p", { className: "note", role: "status" });
    this.facts = h("div", { className: "row facts" });
    this.build(this.editor, this.note, this.facts);
  }

  show(c) {
    if (this.silent(c)) return;
    const { format } = this;
    const r = rules(c, format.first);
    if (!r.able) this.#edit = null;
    const at = r.days.findIndex((d) => d.key === this.#edit?.key);
    this.picked = at < 0 ? null : at;
    const landed = this.#sent && r.days.find((d) => d.key === this.#sent.key);
    if (landed && (landed.waits || (landed.minutes ?? null) === this.#sent.minutes)) this.#sent = null;

    this.head(c);
    this.days.setAttribute("aria-label", format.t("rules_each"));
    this.words.replaceChildren(...this.#say(c, r));
    const { step: width } = this.columns();
    const radius = Math.min(this.wide ? 42 : 30, width * 0.43);
    const shore = this.below(radius + 44, 172);
    this.frame(shore, 56);
    this.#paint(r, shore, radius);
    this.#form(r);
    this.#tell(c, r);
    this.#more(c, r);
  }

  #limit(minutes) {
    return minutes === null ? this.format.t("no_limit") : minutes === undefined ? "–" : this.format.duration(minutes);
  }

  #say(c, r) {
    const { format } = this;
    const [week, weekend] = r.split;
    let title = this.title(format.t("rules_each"));
    if (r.all) title.textContent = r.all.minutes === null ? format.t("no_limit") : format.t("rules_same", { a: this.#limit(r.all.minutes) });
    else if (week && weekend) {
      // One line, or two cut between the week and the weekend.
      const text = format.t("rules_split", { a: this.#limit(week.minutes), b: this.#limit(weekend.minutes) });
      const cut = text.indexOf(" · ") + 2;
      title = h("div", { className: "title split" }, h("span", {}, text.slice(0, cut)), h("span", {}, text.slice(cut + 1)));
    }
    const said = [title, this.line(format.t("rules_shared"), "detail")];
    if (!c.playguard.rules.on) said.push(this.line(format.t("timer_off")));
    else if (c.playguard.unlocked) said.push(this.line(format.t("unlocked")));
    return said;
  }

  // ---- The drawing.

  #paint(r, shore, radius) {
    const { format, wide } = this;
    const { at } = this.columns();
    const foot = shore - 7;
    const point = (x, share) => {
      const angle = Math.PI * (1 - share);
      return [x + radius * Math.cos(angle), foot - radius * Math.sin(angle)];
    };
    const arc = (x, share, stroke, more) => {
      const [x1, y1] = point(x, share);
      const d = `M${(x - radius).toFixed(1)} ${foot}A${radius.toFixed(1)} ${radius.toFixed(1)} 0 0 1 ${x1.toFixed(1)} ${y1.toFixed(1)}`;
      return s("path", { d, fill: "none", stroke, "stroke-width": wide ? "7" : "5", "stroke-linecap": "round", ...more });
    };
    const most = Math.max(DIAL, ...r.days.flatMap((d) => [d.minutes ?? 0, d.waiting ?? 0]), this.#edit?.minutes ?? 0);
    const front = [land(this.width, shore)];
    r.days.forEach((day, i) => {
      const x = at(i);
      const asked = [this.#edit, this.#sent].find((e) => e?.key === day.key);
      const minutes = asked ? asked.minutes : day.waits ? day.waiting : day.minutes;
      const other = asked ? asked.minutes !== (day.minutes ?? null) : day.waits;
      const share = minutes == null ? 1 : minutes / most;
      front.push(arc(x, 1, "var(--track)"));
      if (minutes !== undefined && share > 0) {
        const color = other ? "var(--more)" : "var(--accent)";
        front.push(arc(x, share, color, day.waits && !asked ? { "stroke-dasharray": ".1 9" } : {}));
      }
      if (minutes != null) {
        const [cx, cy] = point(x, share);
        front.push(s("circle", { cx, cy, r: wide ? 7 : 5.5, fill: "var(--light)", stroke: "var(--build)", "stroke-width": "1.5" }));
      }
      const figure = minutes === undefined ? "–" : minutes === null ? "∞" : this.columns().step > 92 ? format.duration(minutes) : format.short(minutes);
      front.push(
        s("text", { x, y: shore + 25, "text-anchor": "middle", class: other ? "number more" : "number" }, figure),
        s("text", { x, y: shore + 45, "text-anchor": "middle", class: day.today ? "today" : "muted" }, format.weekday(day.key, "short")),
      );
      const label = format.t("day", { d: format.weekday(day.key), a: this.#limit(day.minutes) });
      this.place(i, shore - radius - 20, radius + 74, label, r.able && !this.#busy);
    });
    this.back.replaceChildren();
    this.light.replaceChildren();
    this.front.replaceChildren(...front);
  }

  // ---- The change: shown first, sent by a second press.

  #form(r) {
    const { format } = this;
    const edit = this.#edit;
    this.editor.hidden = !edit;
    if (!edit) return;
    const day = r.days[this.picked];
    const by = format.duration(STEP);
    this.editor.setAttribute("aria-label", format.weekday(edit.key));
    this.less.setAttribute("aria-label", `−${by}`);
    this.more.setAttribute("aria-label", `+${by}`);
    this.less.disabled = edit.minutes === 0;
    this.more.disabled = edit.minutes === null || step(edit.minutes, 1) === edit.minutes;
    this.value.textContent = edit.minutes === null ? "∞" : this.#limit(edit.minutes);
    this.free.textContent = format.t("no_limit");
    this.free.hidden = edit.minutes === null;
    this.save.textContent = edit.minutes === null ? format.t("no_limit") : format.t("save", { a: this.#limit(edit.minutes) });
    this.save.disabled = edit.minutes === (day.waits ? day.waiting : (day.minutes ?? null));
    this.cancel.textContent = format.t("cancel");
  }

  #tell(c, r) {
    const { format } = this;
    let [text, strong] = ["", false];
    if (this.#answer) ({ text, strong = false } = this.#answer);
    else if (this.#edit) {
      const day = r.days[this.picked];
      const { minutes } = this.#edit;
      const said = format.t("day", { d: format.weekday(day.key), a: `${this.#limit(day.minutes)} → ${this.#limit(minutes)}` });
      if (minutes === (day.minutes ?? null)) text = format.t("day", { d: format.weekday(day.key), a: this.#limit(day.minutes) });
      else if (c.playguard.rules.on && stops(r, day, minutes)) [text, strong] = [`${said}. ${format.t("rule_stops", { a: format.duration(r.spent) })}`, true];
      else text = c.online ? said : `${said}. ${format.t("waits")}`;
    } else if (r.days.some((d) => d.waits)) {
      const a = r.days
        .filter((d) => d.waits)
        .map((d) => format.t("day", { d: format.weekday(d.key), a: this.#limit(d.waiting) }))
        .join(" · ");
      [text, strong] = [format.t(c.online ? "rules_ask" : "rules_wait", { a }), true];
    } else if (!c.control) text = format.t("read_only");
    else if (!r.able) text = format.t("refused");
    else text = format.t("rules_hint");
    if (this.note.textContent !== text) this.note.textContent = text;
    this.note.classList.toggle("strong", strong);
  }

  /** Bedtime and the profile: each opens Home Assistant's own dialog, where it is changed. */
  #more(c, r) {
    const { format } = this;
    const { bed, profile, entities } = c.playguard.rules;
    const facts = bed
      ? [
          [entities.bedtime_alarm, format.t("rule_bed", { t: format.hour(bed[0]) })],
          [entities.bedtime_end_time, format.t("until", { t: format.hour(bed[1]) })],
        ]
      : [[entities.bedtime_enabled, format.t("rule_no_bed")]];
    if (profile) facts.push([entities.profile, format.t("rule_profile", { a: profile })]);
    const shown = JSON.stringify([facts, r.able]);
    if (this.facts.dataset.shown === shown) return; // the one pressed keeps the focus
    this.facts.dataset.shown = shown;
    this.facts.replaceChildren(
      ...facts.map(([entityId, text]) => {
        if (!entityId || !r.able) return h("span", {}, text);
        const open = () => this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId }, bubbles: true, composed: true }));
        return h("button", { type: "button", onclick: open }, text);
      }),
    );
  }

  pick(i) {
    const day = rules(this.console, this.format.first).days[i];
    if (this.#edit?.key === day.key) return this.#close();
    const from = day.waits ? day.waiting : day.minutes;
    this.#answer = null;
    this.#edit = { key: day.key, minutes: from === undefined ? 120 : from };
    this.#later(PATIENCE);
    this.draw();
  }

  #change(to) {
    this.#edit = { ...this.#edit, minutes: to(this.#edit.minutes) };
    this.#later(PATIENCE);
    this.draw();
  }

  #close() {
    clearTimeout(this.#undo);
    const at = this.picked;
    this.#edit = this.#answer = this.#sent = null;
    this.draw();
    if (this.shadowRoot.activeElement === null && at != null) this.buttons[at].focus({ preventScroll: true });
  }

  #later(delay) {
    clearTimeout(this.#undo);
    this.#undo = setTimeout(() => this.#close(), delay);
  }

  async #send() {
    const { key, minutes } = this.#edit;
    clearTimeout(this.#undo);
    this.#sent = { key, minutes };
    this.#edit = null;
    this.#busy = true;
    this.#answer = { text: this.format.t("sending") };
    this.draw();
    this.#answer = await this.order(this.console, "set_limits", { day: key, minutes: minutes ?? 1440 });
    if (this.#answer.strong) this.#sent = null; // not sent: the day keeps its limit
    this.#busy = false;
    this.#later(this.#answer.strong ? 2 * ANSWER : ANSWER);
    this.draw();
  }
}
