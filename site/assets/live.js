// The home page's live dashboard: the integration's own cards (assets/cards/, a copy of
// custom_components/boreale/www/), over a made-up console (live-data.js). They are fetched when one comes near them.
import { Demo, ICONS } from "./live-data.js";

const CARDS = {
  today: () => import("./cards/today.js").then((m) => m.TodayCard),
  week: () => import("./cards/week.js").then((m) => m.WeekCard),
  rules: () => import("./cards/rules.js").then((m) => m.RulesCard),
  household: () => import("./cards/household.js").then((m) => m.HouseholdCard),
};
const ANSWER = 450; // how long the console takes to answer

const stage = document.querySelector(".live-stage");
const frame = stage.querySelector(".live-frame");
const buttons = [...stage.querySelectorAll("[data-view]")];
const demo = new Demo(stage.dataset.console, stage.dataset.profile);
const dark = matchMedia("(prefers-color-scheme: dark)");

let tell = () => {}; // the cards' subscription
let card = null;
let wanted = null;

// The part of Home Assistant that the cards call.
const connection = {
  addEventListener() {},
  removeEventListener() {},
  async subscribeMessage(callback) {
    tell = () => callback(demo.message());
    tell();
    return async () => {
      tell = () => {};
    };
  },
  async sendMessagePromise({ app_id }) {
    return { jpeg: ICONS[app_id] };
  },
};

async function callService(_, action, data) {
  await new Promise((resolve) => setTimeout(resolve, ANSWER));
  demo.order(action, data);
  tell();
}

const language = document.documentElement.lang;
const locale = { language, time_format: "language", first_weekday: "language" };
const config = { time_zone: demo.zone };
const hass = () => ({ connection, callService, language, locale, config, themes: { darkMode: dark.matches } });

async function show(view) {
  wanted = view;
  for (const button of buttons) button.setAttribute("aria-pressed", String(button.dataset.view === view));
  const element = await CARDS[view]();
  if (wanted !== view) return; // another one was pressed meanwhile
  demo.linked = view === "household" ? stage.dataset.other : null; // only there: the other views show one console
  tell();
  const name = `boreale-${view}`;
  if (!customElements.get(name)) customElements.define(name, element);
  card = document.createElement(name);
  card.setConfig({});
  card.hass = hass();
  frame.replaceChildren(card);
}

for (const button of buttons) {
  button.dataset.audience = `view:${button.dataset.view}`; // counted by its name (boreale-site's umami.js)
  button.addEventListener("click", () => show(button.dataset.view));
}
dark.addEventListener("change", () => {
  window.borealeCount?.("view", dark.matches ? "dark" : "light");
  if (card) card.hass = hass();
});
setInterval(() => {
  demo.minute();
  tell();
}, 60000);

const near = new IntersectionObserver(
  (entries) => {
    if (!entries.some((entry) => entry.isIntersecting)) return;
    near.disconnect();
    if (!wanted) show("today");
  },
  { rootMargin: "600px 0px" },
);
near.observe(stage);
