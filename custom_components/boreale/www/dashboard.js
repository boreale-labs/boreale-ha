// The dashboard Home Assistant makes from the consoles it has: Settings › Dashboards › Add dashboard › Boréale.
import { texts } from "./format.js";
import { h } from "./scene.js";
import { first } from "./store.js";
import { generate } from "./views.js";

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

/** The dashboard's one setting: the drawn landscape, or the theme's colours. */
export class DashboardEditor extends HTMLElement {
  #config = {};
  #hass = null;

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
    const option = (value, text) => {
      const input = h("input", { type: "radio", name: "look", value, checked: (this.#config.look === "theme" ? "theme" : "landscape") === value });
      input.onchange = () => this.#choose(value);
      const label = h("label", {}, input, ` ${text}`);
      label.style.cssText = "display:flex;align-items:center;gap:8px;min-height:44px;cursor:pointer";
      return label;
    };
    const legend = h("legend", {}, words.look);
    legend.style.cssText = "font-weight:500;padding:0";
    const group = h("fieldset", {}, legend, option("landscape", words.look_landscape), option("theme", words.look_theme));
    group.style.cssText = "border:0;margin:0;padding:0";
    this.replaceChildren(group);
  }

  #choose(value) {
    const { look: _, ...config } = this.#config;
    this.#config = value === "theme" ? { ...config, look: value } : config;
    this.dispatchEvent(new CustomEvent("config-changed", { detail: { config: this.#config }, bubbles: true, composed: true }));
  }
}

export const REGISTRATION = {
  type: "boreale",
  strategyType: "dashboard",
  name: "Boréale",
  // Read when the dialog opens: the page has the user's language by then.
  get description() {
    return texts(document.documentElement.lang).description;
  },
  documentationURL: DOCS,
};
