// The Boréale dashboard for Home Assistant: its cards and its strategies (dashboard.py serves this folder).
// Plain modules: no library, no build step, nothing loaded from outside.
import { BorealeDashboard, BorealeSection, CARDS, DashboardEditor, STRATEGIES, SectionEditor } from "./dashboard.js";
import { HouseholdCard } from "./household.js";
import { PulkaCard } from "./pulka.js";
import { RulesCard } from "./rules.js";
import { TodayCard } from "./today.js";
import { WeekCard } from "./week.js";

for (const [name, element] of [
  ["boreale-today", TodayCard],
  ["boreale-week", WeekCard],
  ["boreale-rules", RulesCard],
  ["boreale-pulka", PulkaCard],
  ["boreale-household", HouseholdCard],
  ["boreale-dashboard-editor", DashboardEditor],
  ["boreale-section-editor", SectionEditor],
  ["ll-strategy-dashboard-boreale", BorealeDashboard],
  ["ll-strategy-section-boreale-console", BorealeSection],
]) {
  if (!customElements.get(name)) customElements.define(name, element);
}

function offer(list, entries) {
  for (const entry of entries) {
    if (!list.some((one) => one.type === entry.type)) list.push(entry);
  }
}
offer((window.customStrategies ||= []), STRATEGIES);
offer((window.customCards ||= []), CARDS);
