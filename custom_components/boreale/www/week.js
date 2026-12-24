// The week: seven days standing on the shore, everyone's or one account's.
import { DaysCard } from "./days.js";
import { played, week } from "./model.js";
import { h, land, s } from "./scene.js";
import { icon } from "./store.js";

const chosen = new Map(); // the account each console's card shows, kept when Home Assistant makes the card again

export class WeekCard extends DaysCard {
  start() {
    this.people = h("div", { className: "row chips", role: "group" });
    this.games = h("ul", { className: "games" });
    this.build(this.people, this.games);
  }

  pick(i) {
    this.picked = this.picked === i ? null : i;
    this.draw();
  }

  show(c) {
    if (this.silent(c)) return;
    const { format } = this;
    const w = week(c, chosen.get(c.entry_id));
    this.head(c);
    this.days.setAttribute("aria-label", format.t("week"));
    this.words.replaceChildren(...this.#say(w));
    const shore = this.below(this.wide ? 150 : 138, this.wide ? 268 : 256);
    this.frame(shore, 38);
    this.#paint(w, shore);
    this.#filter(c, w);
    this.#list(c, w);
    this.under.hidden = this.people.hidden && this.games.hidden;
  }

  #say(w) {
    const { format } = this;
    const total = this.title(w.total ? format.t("week_total", { a: format.duration(w.total) }) : format.t("week_empty"));
    const day = w.days[this.picked];
    if (!day) return [total, this.line(format.t("week_average", { a: format.duration(w.average) }), "detail")];
    const a = format.duration(day.minutes);
    const said = day.limit == null ? a : format.t("of", { a, b: format.duration(day.limit) });
    const over = day.over ? h("span", { className: "over" }, ` · ${format.t("over_by", { a: format.duration(day.over) })}`) : null;
    return [total, h("div", { className: "detail" }, format.t("day", { d: format.weekday(day.date), a: said }), over)];
  }

  #paint(w, shore) {
    const { format, wide } = this;
    const { at, step } = this.columns();
    const room = wide ? 112 : 100;
    const bar = Math.min(46, step * 0.6);
    const high = (minutes) => (minutes / w.top) * room;
    const block = (x, from, to, attributes) =>
      s("rect", { x: x - bar / 2, y: shore - high(to), width: bar, height: Math.max(0, high(to) - high(from)), ...attributes });
    const front = [land(this.width, shore)];
    w.days.forEach((day, i) => {
      const x = at(i);
      const base = day.minutes - day.over;
      if (w.person && day.all > day.minutes) front.push(block(x, 0, day.all, { rx: 6, fill: "var(--track)" }));
      if (day.minutes) {
        // One rounded shape, cut where the limit was passed; its reflection in the lake.
        const id = `day-${i}`;
        const shape = { x: x - bar / 2, y: shore - high(day.minutes), width: bar, height: high(day.minutes) + 8, rx: 6 };
        front.push(
          s("clipPath", { id }, s("rect", shape)),
          s(
            "g",
            { "clip-path": `url(#${id})` },
            block(x, 0, base, { fill: "var(--accent)" }),
            day.over ? block(x, base, day.minutes, { fill: "var(--late)" }) : null,
          ),
          s("rect", { x: x - bar / 2, y: shore + 4, width: bar, height: Math.min(26, high(day.minutes) * 0.3), fill: "var(--accent)", opacity: "0.16" }),
        );
      }
      if (day.limit != null) {
        const y = (shore - high(day.limit)).toFixed(1);
        const line = { d: `M${(x - bar / 2 - 4).toFixed(1)} ${y}h${(bar + 8).toFixed(1)}`, stroke: "var(--text)", "stroke-width": "2.2" };
        front.push(s("path", { ...line, "stroke-linecap": "round", "stroke-dasharray": ".1 5" }));
      }
      // The figure stands on the bar, or on the dotted limit when it would cross it.
      const top = high(day.minutes);
      const limit = day.limit == null ? -99 : high(day.limit);
      const foot = limit > top - 4 && limit - top < 24 ? limit : top;
      const figure = day.minutes ? (step > 92 ? format.duration(day.minutes) : format.short(day.minutes)) : "–";
      const kind = day.over ? "number more" : day.minutes ? "number" : "muted";
      front.push(
        s("text", { x, y: shore - foot - 9, "text-anchor": "middle", class: kind }, figure),
        s("text", { x, y: shore + 25, "text-anchor": "middle", class: day.today ? "today" : null }, format.weekday(day.date, "short")),
      );
      const said = day.limit == null ? format.duration(day.minutes) : format.t("of", { a: format.duration(day.minutes), b: format.duration(day.limit) });
      this.place(i, shore - room - 26, room + 64, format.t("day", { d: format.weekday(day.date), a: said }));
    });
    this.back.replaceChildren();
    this.light.replaceChildren();
    this.front.replaceChildren(...front);
  }

  /** Whose days: with one account alone, there is nothing to choose. */
  #filter(c, w) {
    const { people } = c.playguard.week;
    this.people.hidden = people.length < 2;
    this.people.setAttribute("aria-label", this.format.t("players"));
    const all = [{ id: null, name: this.format.t("everyone") }, ...people];
    // The buttons stay while the accounts do: the one pressed keeps the focus.
    while (this.people.children.length > all.length) this.people.lastChild.remove();
    while (this.people.children.length < all.length) this.people.append(h("button", { type: "button" }));
    all.forEach((person, i) => {
      const button = this.people.children[i];
      const on = person.id === (w.person?.id ?? null);
      button.textContent = person.name;
      button.classList.toggle("chosen", on);
      button.setAttribute("aria-pressed", String(on));
      button.onclick = () => {
        chosen.set(c.entry_id, person.id);
        for (const card of document.querySelectorAll(this.localName)) card.changed();
        this.draw();
      };
    });
  }

  /** The console says the games of a day, not whose they were: only for everyone. */
  #list(c, w) {
    const games = w.person ? [] : played(c, this.picked);
    this.games.hidden = !games.length;
    this.games.replaceChildren(
      ...games.map((game) => {
        const image = icon(c, game);
        const share = h("div");
        share.style.width = `${(100 * game.played) / games[0].played}%`;
        const picture = image ? h("img", { alt: "", src: image }) : h("i");
        return h("li", {}, picture, h("b", {}, game.name), h("span", {}, this.format.duration(game.played)), h("div", {}, share));
      }),
    );
  }
}
