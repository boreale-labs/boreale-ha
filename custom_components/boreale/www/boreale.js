// The Boréale dashboard for Home Assistant: its cards and its strategy (dashboard.py serves this folder).
// Plain modules: no library, no build step, nothing loaded from outside.
import { BorealeDashboard, DashboardEditor, REGISTRATION } from "./dashboard.js";
import { PulkaCard } from "./pulka.js";
import { TodayCard } from "./today.js";

for (const [name, element] of [
  ["boreale-today", TodayCard],
  ["boreale-pulka", PulkaCard],
  ["boreale-dashboard-editor", DashboardEditor],
  ["ll-strategy-dashboard-boreale", BorealeDashboard],
]) {
  if (!customElements.get(name)) customElements.define(name, element);
}

window.customStrategies = window.customStrategies || [];
if (!window.customStrategies.some((strategy) => strategy.type === REGISTRATION.type)) {
  window.customStrategies.push(REGISTRATION);
}
