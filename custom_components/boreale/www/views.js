// The views of the dashboard, as Home Assistant reads them, from the data: no page, no call.
import { households, order } from "./model.js";

const styled = ({ look, feasts }) => ({ ...(look === "theme" && { look }), ...(feasts === false && { feasts }) });
const card = (config, c, type, more) => ({ type: `custom:boreale-${type}`, device_id: c.device_id, ...styled(config), ...more });

/** A console's day: PlayGuard's, then Pulka's. */
function day(config, c) {
  const cards = [];
  if (c.playguard) cards.push(card(config, c, "today"));
  if (c.pulka) {
    // Beside PlayGuard's day, Pulka shows while it is open; alone, always.
    const entity = c.playguard && c.pulka.entity;
    cards.push(card(config, c, "pulka", entity && { visibility: [{ condition: "state", entity, state_not: "unavailable" }] }));
  }
  return cards;
}

/** `consoles` is the integration's data (null: it did not come), `words` the language's texts. */
export function generate(config, consoles, words, lang) {
  const shown = order(consoles || [], lang).filter((c) => c.playguard || c.pulka);
  const guarded = shown.filter((c) => c.playguard);
  const view = (path, list, cards) => {
    const sections = list.map((c) => ({ type: "grid", ...(list.length === 1 && { column_span: 2 }), cards: cards(c) }));
    if (!sections.length) sections.push({ type: "grid", cards: [{ type: "markdown", content: words[consoles ? "empty" : "silent"] }] });
    return { title: words[path], path, type: "sections", max_columns: Math.min(4, Math.max(2, list.length)), sections };
  };
  const views = [view("today", shown, (c) => day(config, c))];
  // The household: one card for each group of linked consoles, held by the first of its consoles.
  const homes = households(shown).map((group) => group[0]);
  if (homes.length) views.push(view("household", homes, (c) => [card(config, c, "household")]));
  if (guarded.length) {
    views.push(view("week", guarded, (c) => [card(config, c, "week")]), view("rules", guarded, (c) => [card(config, c, "rules")]));
  }
  // Pulka's own view: its card stays there while it is closed, with all that came home this week.
  const shelved = shown.filter((c) => c.pulka);
  if (shelved.length) views.push(view("pulka", shelved, (c) => [card(config, c, "pulka", { full: true })]));
  return { title: "Boréale", views };
}

/** One console in a dashboard of one's own: its day, then its week. */
export function section(config, consoles, words, lang) {
  const all = order(consoles || [], lang).filter((c) => c.playguard || c.pulka);
  const c = config.device_id ? all.find((one) => one.device_id === config.device_id) : (all.find((one) => one.playguard) ?? all[0]);
  if (!c) return { type: "grid", cards: [{ type: "markdown", content: words[!consoles ? "silent" : config.device_id ? "gone" : "empty"] }] };
  return { type: "grid", cards: [...day(config, c), ...(c.playguard ? [card(config, c, "week")] : [])] };
}
