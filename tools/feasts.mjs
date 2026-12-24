// The dashboard's feasts, from the sites' own (library/boreale-site, assets/feasts*.js): the same
// calendar and the same drawings, made into what the cards read (custom_components/boreale/www/).
//
//     node tools/feasts.mjs            # writes www/calendar.js and www/feasts/*.svg
//
// Run it again when the submodule moves: tests/js/feasts.test.mjs compares them.
import { mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const ROOT = new URL("../", import.meta.url);
const ASSETS = new URL("library/boreale-site/assets/", ROOT);
const WWW = new URL("custom_components/boreale/www/", ROOT);
const read = (name) => readFileSync(new URL(name, ASSETS), "utf8");

/** What is between two marks of a source: they are looked for, so that a change over there is seen here. */
function between(source, from, to) {
  const start = source.indexOf(from);
  const end = source.lastIndexOf(to);
  if (start < 0 || end <= start) throw new Error(`boreale-site has changed: "${from}" to "${to}"`);
  return source.slice(start, end);
}

/** feasts.js without its page: `feast(date, code)`. */
function calendar() {
  const body = between(read("feasts.js"), "  function feast(date, code, tongue) {", "})();").trimEnd();
  return `// Made by tools/feasts.mjs from boreale-site's assets/feasts.js: change it there.
/** The pieces of the feast that \`day\` (a local Date) has in the language \`code\`; null without one. */
export function calendar(day, code) {
  return feast(day, code, code.split("-")[0]);

${body}
}
`;
}

/** The drawings' own functions, taken out of the page they are laid in. */
function drawings() {
  const window = {};
  new Function("window", read("feasts-year.js"))(window);
  const body = between(read("feasts-art.js"), "  const lights = [];", "  // ---- Laid in the scene.");
  const call = "return { cargo, flyer, whole, shores: { town, ...year.shores }, light, great, gift, bamboo };";
  return new Function("window", "feast", `${body}\n${call}`)(window, {});
}

/** A pine as the sites draw it (landscape.py), its foot at (0, 486). */
function pine(high) {
  const at = (k) => 486 - high + high * 0.9 * (k / 6) ** 0.92;
  const reach = (k) => high * 0.165 * (k / 6) ** 0.85;
  let right = "";
  let left = "";
  for (let k = 1; k <= 6; k++) {
    const w = reach(k);
    const n = (v) => +v.toFixed(1);
    right += `L${n(w)} ${n(at(k))}L${n(w * 0.42)} ${n(at(k) - high * 0.012)}`;
    left = `L${n(-w * 0.42)} ${n(at(k) - high * 0.012)}L${n(-w)} ${n(at(k))}${left}`;
  }
  return `<path class="f-fir" d="M0 ${486 - high}${right}L2 ${486 - high * 0.1}V486H-2V${486 - high * 0.1}${left}Z"/>`;
}

function files() {
  const { cargo, flyer, whole, shores, light, great, gift, bamboo } = drawings();
  const out = {};
  const add = (name, box, drawn, x, y) => {
    // The glow, the walls and the windows are the card's own (scene.js); its flames do not flicker.
    const clean = drawn.replaceAll("url(#s-glow)", "url(#glow)").replaceAll(/ class="([^"]*)"/g, (_, names) => {
      const kept = names.split(" ").filter((one) => !["s-flame", "f-wind", "f-ring", "f-flip"].includes(one));
      return kept.length ? ` class="${kept.map((one) => one.replace(/^s-/, "")).join(" ")}"` : "";
    });
    out[`${name}.svg`] = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${box}"><g transform="translate(${x} ${y})">${clean}</g></svg>\n`;
  };
  // Each one stands on y = 0, x = 0 its middle.
  for (const [name, draw] of Object.entries(shores)) add(`shore-${name}`, "-150 -150 300 160", draw(0, true), -98, -486);
  for (const [name, draw] of Object.entries(cargo)) add(`boat-${name}`, "-80 -120 160 130", draw(), 6, 10);
  for (const [name, draw] of Object.entries(whole)) add(`boat-${name}`, "-120 -120 240 130", draw(), 0, 0);
  for (const [name, draw] of Object.entries(flyer)) add(`sky-${name}`, "-80 -70 210 80", draw(), 0, 0);
  add("pine", "-50 -110 100 120", pine(100) + light(null, 1, 0, 100), 0, -486);
  add("great", "-60 -170 120 180", great(0, 150, null), 0, -486);
  const gifts = gift(-26, 13, 11, "f-red") + gift(26, 11, 15, "f-teal") + gift(12, 9, 8, "f-snow", "f-red") + gift(-40, 10, 8, "f-gold", "f-red") + gift(40, 15, 10, "f-red");
  add("gifts", "-60 -30 120 40", gifts, 0, -486);
  add("bamboo", "-60 -90 120 100", bamboo(0), 0, -486);
  return out;
}

/** Every file, by its place in www/. */
export function made() {
  return { "calendar.js": calendar(), ...Object.fromEntries(Object.entries(files()).map(([name, text]) => [`feasts/${name}`, text])) };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const folder = new URL("feasts/", WWW);
  mkdirSync(folder, { recursive: true });
  for (const name of readdirSync(folder)) if (name.endsWith(".svg")) rmSync(new URL(name, folder));
  for (const [name, text] of Object.entries(made())) writeFileSync(new URL(name, WWW), text);
}
