// Today: the day on the shore. The light stands as high as what is left, and sets when play ends.
import { BorealeCard } from "./base.js";
import { today } from "./model.js";
import { glow, h, s } from "./scene.js";
import { icon } from "./store.js";

const GIVES = [15, 30, 60];
const PREVIEW = 12000; // how long a first press waits for the second
const ANSWER = 6000; // how long what became of an order stays

export class TodayCard extends BorealeCard {
  #add = 0; // the minutes a first press shows
  #stopping = false; // a first press on Done for today
  #answer = null; // what became of the last order: {text, strong}
  #busy = false;
  #undo = 0;

  shows(console) {
    return console.playguard != null;
  }

  disconnectedCallback() {
    super.disconnectedCallback();
    clearTimeout(this.#undo);
    this.#clear();
  }

  start() {
    this.gives = GIVES.map((minutes) =>
      h("button", { type: "button", className: "grow", onclick: () => this.#give(minutes) }),
    );
    this.stop = h("button", { type: "button", onclick: () => this.#stop() });
    this.row = h("div", { className: "row", role: "group" }, ...this.gives, this.stop);
    this.note = h("p", { className: "note", role: "status" });
    this.build(this.row, this.note);
    this.played = h("ul", { className: "unseen" });
    this.card.append(this.played);
  }

  show(c) {
    const now = Date.now() / 1000;
    const { format, wide, width } = this;
    const day = today(c, now, this.#add);
    const calm = !c.online || !["left", "over", "free", "night", "locked"].includes(day.kind);
    const shore = wide ? 268 : calm ? 206 : 286;
    this.card.classList.toggle("calm", calm);
    this.frame(shore, 44);

    this.name.textContent = c.name;
    const image = icon(c, day.playing);
    this.now.replaceChildren(
      ...(image ? [h("img", { alt: "", src: image })] : []),
      h("span", {}, day.playing ? day.playing.name : c.online ? format.t("idle") : this.away(c)),
    );
    this.words.replaceChildren(...this.#say(c, day, now));
    this.played.replaceChildren(
      ...day.sessions.map((p) => h("li", {}, `${p.name}, ${format.clock(p.start)} – ${format.clock(p.end)}`)),
    );
    this.#paint(c, day, now, shore, width, wide, calm);
    this.#order(c, day, wide);
  }

  // ---- The words.

  #figure(minutes, more) {
    // The digits large, what the language writes around them small.
    const parts = this.format.duration(minutes).split(/(\d+)/).filter(Boolean);
    const pieces = parts.map((part) => (/\d/.test(part) ? part : h("small", {}, part)));
    return h("div", { className: more ? "figure more" : "figure" }, ...pieces);
  }

  #say(c, day, now) {
    const { format } = this;
    const title = (text) => h("div", { className: "title" }, text);
    const line = (text) => h("div", { className: "line" }, text);
    const detail = (text) => h("div", { className: "detail" }, text);
    if (day.kind === "waiting" || day.kind === "closed") return [title(format.t(day.kind))];
    const said = [];
    const heard = c.online || c.seen == null ? null : detail(format.t("seen", { t: format.since(c.seen, now) }));
    if (day.kind === "hidden") return [title(this.away(c)), heard];
    if (day.kind === "night") said.push(title(format.t("night")), line(format.t("until", { t: format.clock(day.until) })));
    else if (day.kind === "locked") said.push(title(format.t("locked")));
    else if (day.kind === "free") said.push(title(format.t("free")));
    else if (day.kind === "over" && !this.#add) said.push(title(format.t("over")));
    else said.push(this.#figure(day.left + this.#add, this.#add), line(format.t("left")));
    if (day.minutes != null) {
      const played = format.duration(day.minutes);
      const text = day.limit == null ? format.t("played", { a: played }) : format.t("played_of", { a: played, b: format.duration(day.limit) });
      said.push(detail(text));
    }
    // Linked to other consoles: its limit is what is left of the time they share.
    const shared = c.common;
    if (shared && !shared.stale && shared.played != null && shared.limit != null) {
      said.push(detail(format.t("common_played_of", { a: format.duration(shared.played), b: format.duration(shared.limit + (shared.extra ?? 0)) })));
    }
    if (day.unlocked) said.push(line(format.t("unlocked")));
    said.push(heard);
    return said.filter(Boolean);
  }

  // ---- The drawing.

  #paint(c, day, now, shore, width, wide, calm) {
    const { format } = this;
    const lit = c.online;
    const awake = ["left", "over", "free"].includes(day.kind);
    const x0 = 20;
    const x1 = width - (wide ? 86 : 62);
    const x = (time) => x0 + ((Math.min(Math.max(time, day.from), day.to) - day.from) / (day.to - day.from)) * (x1 - x0);
    const track = shore + 13;
    const bar = (a, b, fill) =>
      s("rect", { x: Math.min(x(a), x1 - 7), y: track - 4, width: Math.max(7, x(b) - x(a)), height: 8, rx: 4, fill });
    const text = (at, words, attributes) => s("text", { x: at, y: track + 24, ...attributes }, words);

    // The light, and the way it goes down to where play ends.
    const radius = wide ? 13 : 11;
    const at = awake ? x(now) : 0;
    // Over the games while there is time, on the horizon once there is none.
    const high = shore - (day.share > 0 ? (wide ? 62 + 94 * day.share ** 0.7 : 52 + 58 * day.share ** 0.7) : 6);
    const land_ = day.more ?? day.end;
    this.back.replaceChildren(
      ...(awake && land_ != null
        ? [
            s("path", {
              d: `M${at.toFixed(1)} ${high.toFixed(1)}Q${x(land_).toFixed(1)} ${high.toFixed(1)} ${x(land_).toFixed(1)} ${shore - 2}`,
              fill: "none",
              stroke: this.#add ? "var(--more)" : "var(--path)",
              "stroke-width": "2.4",
              "stroke-linecap": "round",
              "stroke-dasharray": ".1 7",
            }),
          ]
        : []),
    );
    if (awake && lit) {
      if (!this.light.childNodes.length) {
        const halo = glow(0, 0, radius * 4.2);
        halo.setAttribute("class", "halo");
        this.light.append(halo, s("circle", { cx: 0, cy: 0, r: radius }));
      }
      this.light.lastChild.setAttribute("fill", day.kind === "over" ? "var(--glow)" : "var(--light)");
      this.light.style.transform = `translate(${at.toFixed(1)}px, ${high.toFixed(1)}px)`;
    } else this.light.replaceChildren();

    // The shore: the house stands at bedtime, its windows lit while the console is on.
    const home = width - (wide ? 72 : 50);
    const front = [];
    if (lit) front.push(glow(home - 12, shore - 14, wide ? 74 : 56, 0.7));
    front.push(
      this.shore(shore, {
        home,
        size: wide ? 0.56 : 0.42,
        lit,
        pines: [[wide ? 34 : 14, 34], [wide ? 52 : 28, 22], [width - 6, wide ? 58 : 40]],
        beside: [home - (wide ? 84 : 58), wide ? 44 : 32],
      }),
    );
    this.dress({ shore, home, lane: shore - (wide ? 170 : calm ? 66 : 112) });
    if (!["waiting", "closed", "hidden"].includes(day.kind)) {
      front.push(s("rect", { x: x0, y: track - 4, width: x1 - x0, height: 8, rx: 4, fill: "var(--track)" }));
      const size = wide ? 34 : 28;
      let last = -size;
      day.sessions.forEach((p, i) => {
        front.push(bar(p.start, p.end, "var(--accent)"));
        const middle = Math.max(x0 + size / 2, (x(p.start) + x(p.end)) / 2);
        const image = icon(c, p);
        if (!image || middle - last < size + 5) return;
        if (awake && lit && !day.share && Math.abs(middle - at) < size) return; // the light sets there
        last = middle;
        const box = { x: middle - size / 2, y: shore - size - 8, width: size, height: size };
        front.push(
          s("rect", { x: box.x - 1.5, y: box.y - 1.5, width: size + 3, height: size + 3, rx: 9, fill: "var(--light)" }),
          s("clipPath", { id: `game-${i}` }, s("rect", { ...box, rx: 8 })),
          s("image", { ...box, href: image, "clip-path": `url(#game-${i})` }),
        );
      });
      if (day.end != null) front.push(bar(now, day.end, "var(--soon)"));
      if (day.more != null && day.more > (day.end ?? now)) front.push(bar(day.end ?? now, day.more, "var(--more)"));
      if (lit && awake) front.push(s("circle", { cx: at, cy: track, r: 7.5, fill: "var(--light)", stroke: "var(--accent)", "stroke-width": "3" }));

      // The times under it, the end of play first: the others give way.
      const ending = land_ == null ? null : x(land_);
      const bed = day.bed == null ? null : width - 20;
      const endsAtBed = land_ != null && land_ === day.bed;
      const middle = ending == null ? null : Math.max(ending, x0 + 20);
      if (ending == null || middle - x0 > 78) front.push(text(x0, format.clock(day.from), { class: "muted" }));
      if (ending != null && !endsAtBed && (bed == null || bed - ending > 82)) {
        front.push(text(middle, format.clock(land_), { "text-anchor": "middle", class: this.#add ? "strong more" : "strong" }));
      }
      if (bed != null) {
        const word = wide || ending == null || endsAtBed ? s("tspan", { class: "muted" }, ` ${format.t("bed")}`) : null;
        front.push(text(bed, "", { "text-anchor": "end" }));
        front.at(-1).append(s("tspan", { class: "strong" }, format.clock(day.bed)), ...(word ? [word] : []));
      }
    }
    this.front.replaceChildren(...front);
  }

  // ---- The orders.

  #order(c, day, wide) {
    const { format } = this;
    if ((this.#add && !day.give) || (this.#stopping && !day.stop)) this.#clear();
    this.row.setAttribute("aria-label", format.t("more"));
    this.gives.forEach((button, i) => {
      const minutes = GIVES[i];
      const chosen = this.#add === minutes;
      const time = `+${format.duration(minutes)}`;
      button.hidden = !day.give;
      button.disabled = this.#busy;
      button.classList.toggle("chosen", chosen);
      button.textContent = chosen ? format.t("give", { a: time }) : time;
    });
    this.row.classList.toggle("picked", !!this.#add);
    this.stop.hidden = !day.stop || (!wide && !!this.#add);
    this.stop.disabled = this.#busy;
    this.stop.className = `${wide && day.give ? "" : "grow whole"} ${this.#stopping ? "chosen" : ""}`.trim();
    this.stop.textContent = format.t(this.#stopping ? "stop_sure" : "stop");
    this.row.hidden = !day.give && !day.stop;

    const note = this.#note(c, day);
    if (this.note.textContent !== note) this.note.textContent = note;
    this.note.classList.toggle("strong", !!this.#add || !!this.#answer?.strong);
    this.note.classList.toggle("pending", !!note && !this.#add && !this.#answer && note === this.#pending(c));
    this.under.hidden = this.row.hidden && !note;
    this.card.classList.toggle("bare", this.under.hidden);
  }

  #note(c, day) {
    const { format } = this;
    if (this.#answer) return this.#answer.text;
    if (this.#add) {
      const a = format.duration(this.#add);
      if (day.bedFirst) return format.t("bed_first", { t: format.clock(day.more) });
      if (day.more != null) return format.t("with", { a, t: format.clock(day.more) });
      return format.t(c.online ? "with_left" : "waits", { a, b: format.duration(day.left + this.#add) });
    }
    const pending = this.#pending(c);
    if (pending) return pending;
    return day.refused && day.limit != null ? format.t("refused") : "";
  }

  /** What was sent and the console has not taken yet: extra time in all, else the stop. */
  #pending(c) {
    const { format } = this;
    const waiting = c.playguard.pending ?? [];
    const adds = waiting.filter((o) => o.minutes > 0 && !o.entity.startsWith("group_"));
    if (adds.length) {
      const a = `+${format.duration(adds.reduce((sum, o) => sum + o.minutes, 0))}`;
      return format.t(adds.some((o) => o.status === "confirm") ? "pending_asks" : "pending_give", { a });
    }
    return waiting.some((o) => o.entity === "stop_today") ? format.t("pending_stop") : "";
  }

  #clear() {
    this.#add = 0;
    this.#stopping = false;
    this.#answer = null;
  }

  #later(delay) {
    clearTimeout(this.#undo);
    this.#undo = setTimeout(() => {
      this.#clear();
      this.draw();
    }, delay);
  }

  /** A first press shows what it changes, the second one sends it. */
  #give(minutes) {
    if (this.#add === minutes) return this.#send("add_bonus_time", { minutes });
    this.#clear();
    this.#add = minutes;
    this.#later(PREVIEW);
    this.draw();
  }

  #stop() {
    if (this.#stopping) return this.#send("stop_today");
    this.#clear();
    this.#stopping = true;
    this.#later(PREVIEW);
    this.draw();
  }

  async #send(action, data = {}) {
    clearTimeout(this.#undo);
    this.#clear();
    this.#busy = true;
    this.#answer = { text: this.format.t("sending") };
    this.draw();
    this.#answer = await this.order(this.console, action, data);
    this.#busy = false;
    this.#later(this.#answer.strong ? 2 * ANSWER : ANSWER);
    this.draw();
  }
}
