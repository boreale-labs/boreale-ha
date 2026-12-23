// The views of the dashboard, as Home Assistant reads them, from the data: no page, no call.
import { order } from "./model.js";

/** `consoles` is the integration's data (null: it did not come), `words` the language's texts. */
export function generate(config, consoles, words, lang) {
  const look = config.look === "theme" ? { look: "theme" } : {};
  const shown = order(consoles || [], lang).filter((c) => c.playguard || c.pulka);
  const sections = shown.map((c) => {
    const card = (type, more) => ({ type: `custom:boreale-${type}`, device_id: c.device_id, ...look, ...more });
    const cards = [];
    if (c.playguard) cards.push(card("today"));
    if (c.pulka) {
      // Beside PlayGuard's day, Pulka shows while it is open; alone, always.
      const entity = c.playguard && c.pulka.entity;
      cards.push(card("pulka", entity && { visibility: [{ condition: "state", entity, state_not: "unavailable" }] }));
    }
    return { type: "grid", ...(shown.length === 1 && { column_span: 2 }), cards };
  });
  if (!sections.length) sections.push({ type: "grid", cards: [{ type: "markdown", content: words[consoles ? "empty" : "silent"] }] });
  const columns = Math.min(4, Math.max(2, shown.length));
  return {
    title: "Boréale",
    views: [{ title: words.today, path: "today", icon: "mdi:weather-sunset", type: "sections", max_columns: columns, sections }],
  };
}
