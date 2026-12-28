// What the cards share: Home Assistant's calls, the data, when to draw, the frame.
import { air, around, feast, roof } from "./feasts.js";
import { Format, texts } from "./format.js";
import { STYLE, WIDE, definitions, h, house, land, place, s } from "./scene.js";
import { join, leave, store } from "./store.js";

const TICK = 30000; // the time goes on without news

let sheet = null; // one for all the cards; a page whose policy refuses <style> (ha.boreale.dev) takes it too

function dress(root) {
  if (!("adoptedStyleSheets" in root)) return root.append(h("style", { textContent: STYLE })); // Safari before 16.4
  if (!sheet) (sheet = new CSSStyleSheet()).replaceSync(STYLE);
  root.adoptedStyleSheets = [sheet];
}

export class BorealeCard extends HTMLElement {
  #hass = null;
  #format = null;
  #observer = null;
  #tick = 0;
  #frame = null;
  config = {};
  width = 0;
  feast = null; // today's, when there is one
  #dressed = "";
  connectedWhileHidden = true; // Home Assistant keeps the card in the page: it is told when there is something again

  /** The card's settings, as Home Assistant's own form. */
  static getConfigForm() {
    const words = texts(document.documentElement.lang);
    const looks = ["landscape", "theme"].map((value) => ({ value, label: words[`look_${value}`] }));
    return {
      schema: [
        { name: "device_id", selector: { device: { integration: "boreale", manufacturer: "Nintendo" } } },
        { name: "look", default: "landscape", selector: { select: { mode: "list", options: looks } } },
        { name: "feasts", default: true, selector: { boolean: {} } },
      ],
      computeLabel: ({ name }) => words[name === "device_id" ? "console" : name],
    };
  }

  /** What the picker shows and starts with: the first console this card can show. */
  static getStubConfig() {
    return {};
  }

  setConfig(config) {
    if (config.device_id != null && typeof config.device_id !== "string") throw new Error("device_id: a device's id");
    this.config = config;
    this.#request();
  }

  set hass(hass) {
    const before = this.#hass;
    this.#hass = hass;
    if (before && before.locale === hass.locale && before.language === hass.language && before.themes === hass.themes) return;
    this.#format = new Format(hass);
    if (this.isConnected) join(this, hass);
    this.#request();
  }

  get hass() {
    return this.#hass;
  }

  connectedCallback() {
    if (!this.shadowRoot) this.start(); // its style makes it a block: before that, it has no width
    if (this.#hass) join(this, this.#hass);
    this.#observer = new ResizeObserver(([entry]) => {
      const width = Math.round(entry.contentRect.width);
      if (width && width !== this.width) {
        this.width = width;
        this.#request(); // not here: a drawing changes the card's height, which this observer watches
      }
    });
    this.#observer.observe(this);
    this.#tick = setInterval(() => this.#request(), TICK);
  }

  disconnectedCallback() {
    this.#observer.disconnect();
    clearInterval(this.#tick);
    leave(this);
  }

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: "full", rows: "auto", min_columns: 6 };
  }

  changed() {
    this.#request();
  }

  /** One drawing for everything that changed at once. */
  #request() {
    if (this.#frame != null) return;
    this.#frame = requestAnimationFrame(() => {
      this.#frame = null;
      this.draw();
    });
  }

  /** Why a console says nothing. A Switch 2 does not start its agent by itself: PlayGuard does. */
  away(c) {
    return this.format.t(c.switch2 ? "offline_switch2" : "asleep");
  }

  get format() {
    return this.#format;
  }

  get wide() {
    return this.width > WIDE;
  }

  get dark() {
    return !!this.#hass.themes?.darkMode;
  }

  /** The console of the card: the one of its `device_id`, else the first one it can show. */
  get console() {
    const consoles = store.consoles || [];
    const id = this.config.device_id;
    return id ? consoles.find((c) => c.device_id === id) : consoles.find((c) => this.shows(c));
  }

  /** Builds what does not change; once. */
  build(...under) {
    this.attachShadow({ mode: "open" });
    this.sky = h("img", { className: "sky", alt: "" });
    this.back = s("g");
    this.light = s("g", { class: "light" });
    this.front = s("g");
    this.air = s("g"); // what moves by itself: built once for a feast, not at each drawing
    this.definitions = s("defs");
    this.scene = s("svg", { class: "scene", "aria-hidden": "true" }, this.definitions, this.air, this.back, this.light, this.front);
    this.name = h("span", { className: "name" });
    this.badge = h("span", { className: "badge", hidden: true }, "Switch 2");
    this.kaihen = h("div", { className: "kaihen", hidden: true }); // a Switch 2's, under its name
    this.now = h("span", { className: "now" });
    this.words = h("div");
    this.controls = h("div", {}, ...under);
    this.reload = h("button", { type: "button", className: "chosen", hidden: true, onclick: () => location.reload() });
    this.under = h("div", { className: "under" }, this.controls, this.reload);
    this.upper = h("div", { className: "top" }, h("div", { className: "head" }, this.name, this.badge, this.now), this.kaihen, this.words);
    const veil = h("div", { className: "veil" });
    this.card = h("div", { className: "card", hidden: true }, this.sky, veil, this.scene, this.upper, this.under);
    dress(this.shadowRoot);
    this.shadowRoot.append(this.card);
  }

  draw() {
    if (!this.#hass || !this.shadowRoot || (this.width < 80 && !this.hidden)) return;
    const c = store.outdated ? null : this.console;
    this.#away(!!c && !this.shows(c) && !this.preview);
    if (this.hidden) return;
    this.card.hidden = !store.consoles && !store.outdated; // no data yet: nothing to say
    if (this.card.hidden) return;
    this.card.classList.toggle("night", this.dark);
    this.card.classList.toggle("plain", this.config.look === "theme");
    this.card.classList.toggle("wide", this.wide);
    const shown = !!c && this.shows(c);
    this.feast = shown ? feast(this.config, this.#format) : null;
    if (!this.feast) this.dress();
    this.controls.hidden = !shown;
    this.badge.hidden = !(shown && c.switch2);
    this.kaihen.hidden = !(shown && c.kaihen);
    this.kaihen.textContent = this.kaihen.hidden ? "" : `kaiHEN ${c.kaihen}`;
    this.reload.hidden = !store.outdated;
    this.under.hidden = !shown && !store.outdated;
    if (shown) this.show(c);
    else this.missing();
  }

  /** The console is there, without the app of this card: no card, as Home Assistant's own do. */
  #away(away) {
    if (this.hidden === away) return;
    this.hidden = away;
    const detail = { value: !away };
    this.dispatchEvent(new CustomEvent("card-visibility-changed", { detail, bubbles: true, composed: true }));
  }

  /** The frame for a shore `shore` px down and `below` px of the lake under it. */
  frame(shore, below) {
    place(this.sky, this.width, shore, this.dark);
    this.upper.style.height = `${shore + below}px`;
    const height = shore + 60;
    for (const [name, value] of Object.entries({ width: this.width, height, viewBox: `0 0 ${this.width} ${height}` })) {
      this.scene.setAttribute(name, value);
    }
    const defined = definitions(this.width, shore);
    this.definitions.replaceWith(defined);
    this.definitions = defined;
  }

  /** A drawing of the feast has come. */
  #again = () => {
    this.#dressed = "";
    this.#request();
  };

  /** The shore and its house, `pines` and the one `beside` it as [x, height]; on its days, a feast. */
  shore(shore, { home, size, lit, pines, beside }, ...more) {
    const standing = around(this.feast, { home, size, pines, beside }, this.#again);
    return land(this.width, shore, ...standing, house(home, size, lit), ...[roof(this.feast, home, size)].filter(Boolean), ...more);
  }

  /** What the feast has in the air, `lane` px down for who crosses it; nothing without one. */
  dress(place) {
    const key = JSON.stringify([this.feast, place, this.width]);
    if (key === this.#dressed) return;
    this.#dressed = key;
    this.air.replaceChildren(...air(place && this.feast, { width: this.width, ...place }, this.#again));
  }

  /** Sends an order to `c`; what became of it, in words: {text, strong}. */
  async order(c, action, data) {
    const { format } = this;
    try {
      await this.hass.callService("boreale", action, data, { device_id: c.device_id }, false);
      return { text: format.t(!c.online ? "sent_waits" : c.playguard.asks ? "sent_asks" : "sent") };
    } catch (error) {
      const said = error?.message === "Unauthorized" ? format.t("read_only") : error?.message;
      return { text: said || format.t("failed"), strong: true };
    }
  }

  /** The integration was updated under an open page, or the card's console is gone. */
  missing() {
    this.frame(120, 0);
    this.back.replaceChildren();
    this.light.replaceChildren();
    this.front.replaceChildren();
    this.name.textContent = "Boréale";
    this.now.replaceChildren();
    const { format } = this;
    this.words.replaceChildren(h("div", { className: "title" }, format.t(store.outdated ? "outdated" : "gone")));
    this.reload.textContent = format.t("reload");
  }
}
