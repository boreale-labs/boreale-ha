// The dashboard Home Assistant makes from the consoles it has: Settings › Dashboards › Add dashboard › Boréale.
import { texts } from "./format.js";
import { order } from "./model.js";
import { h } from "./scene.js";
import { first } from "./store.js";
import { generate, section } from "./views.js";

const DOCS = "https://github.com/boreale-labs/boreale-ha/blob/main/docs/features.md#the-boréale-dashboard";
const language = (hass) => hass?.locale?.language || hass?.language || document.documentElement.lang;

export class BorealeDashboard extends HTMLElement {
  static registryDependencies = ["entities", "devices"];

  static getCreateSuggestions() {
    return { title: "Boréale", icon: "mdi:home-variant-outline" };
  }

  static getConfigElement() {
    return document.createElement("boreale-dashboard-editor");
  }

  static async generate(config, hass) {
    const lang = language(hass);
    return generate(config, await first(hass), texts(lang), lang);
  }
}

/** A section of a dashboard of one's own: a console's day and week. */
export class BorealeSection extends HTMLElement {
  static registryDependencies = ["entities", "devices"];

  static getStubConfig() {
    return { type: "custom:boreale-console" };
  }

  static getConfigElement() {
    return document.createElement("boreale-section-editor");
  }

  static async generate(config, hass) {
    const lang = language(hass);
    return section(config, await first(hass), texts(lang), lang);
  }
}

/** The dashboard's settings: the drawn landscape or the theme's colours, and the feasts in the landscape. */
export class DashboardEditor extends HTMLElement {
  #config = {};
  #hass = null;
  consoles = null; // to choose one of them (SectionEditor)

  setConfig(config) {
    this.#config = config;
    this.#draw();
  }

  set hass(hass) {
    const before = this.#hass;
    this.#hass = hass;
    if (language(before) !== language(hass)) this.#draw();
  }

  #draw() {
    const words = texts(language(this.#hass));
    const look = this.#config.look === "theme" ? "theme" : "landscape";
    const looks = this.#group("look", words.look, look, [["landscape", words.look_landscape], ["theme", words.look_theme]]);
    const consoles = this.consoles?.length
      ? this.#group("device_id", words.console, this.#config.device_id ?? this.consoles[0].device_id, this.consoles.map((c) => [c.device_id, c.name]))
      : null;
    const feasts = look === "landscape" && this.#group("feasts", words.feasts, this.#config.feasts ?? true, [[true, words.feasts_on], [false, words.feasts_off]]);
    this.replaceChildren(...[consoles, looks, feasts].filter(Boolean));
  }

  /** One setting: its choices, one under the other. */
  #group(key, title, chosen, choices) {
    const option = ([value, text]) => {
      const input = h("input", { type: "radio", name: key, value, checked: value === chosen });
      input.onchange = () => this.#choose(key, value);
      const label = h("label", {}, input, ` ${text}`);
      label.style.cssText = "display:flex;align-items:center;gap:8px;min-height:44px;cursor:pointer";
      return label;
    };
    const legend = h("legend", {}, title);
    legend.style.cssText = "font-weight:500;padding:0";
    const group = h("fieldset", {}, legend, ...choices.map(option));
    group.style.cssText = "border:0;margin:0 0 12px;padding:0";
    return group;
  }

  #choose(key, value) {
    const { [key]: _, ...config } = this.#config;
    this.#config = value === "landscape" || value === true ? config : { ...config, [key]: value };
    if (key === "look") this.#draw();
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: this.#config }, bubbles: true, composed: true }));
  }

  redraw() {
    this.#draw();
  }
}

/** The section's settings: which console, and the same. */
export class SectionEditor extends DashboardEditor {
  set hass(hass) {
    super.hass = hass;
    if (this.consoles) return;
    this.consoles = [];
    first(hass).then((all) => {
      this.consoles = order(all || [], language(hass)).filter((c) => c.playguard || c.pulka);
      this.redraw();
    });
  }
}

const strategy = (type, strategyType, text) => ({
  type,
  strategyType,
  name: "Boréale",
  // Read when the dialog opens: the page has the user's language by then.
  get description() {
    return texts(document.documentElement.lang)[text];
  },
  documentationURL: DOCS,
});
export const STRATEGIES = [strategy("boreale", "dashboard", "description"), strategy("boreale-console", "section", "about_section")];

const card = (type, name, text) => ({
  type,
  get name() {
    return `Boréale · ${name ?? texts(document.documentElement.lang)[type.slice(8)]}`;
  },
  get description() {
    return texts(document.documentElement.lang)[text];
  },
  preview: true,
  documentationURL: DOCS,
});
/** The cards, as the picker offers them. */
export const CARDS = [
  card("boreale-today", null, "about_today"),
  card("boreale-week", null, "about_week"),
  card("boreale-rules", null, "about_rules"),
  card("boreale-pulka", "Pulka", "about_pulka"),
  card("boreale-household", null, "about_household"),
];
