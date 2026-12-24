// The feasts: on the days boreale.dev keeps in the user's language, the same ones dress the shore.
// calendar.js says which, feasts/ holds the drawings (tools/feasts.mjs makes both from the sites'), and only
// those of the day are loaded. The moon, the lake's lanterns and what else could be read as the time stay on the sites.
import { calendar } from "./calendar.js";
import { glow, pine, s } from "./scene.js";

const HERE = new URL("./feasts/", import.meta.url).href;
const RETRY = 60000;
const drawings = new Map(); // name -> its drawing; null while it is asked for
const some = (i) => {
  const v = Math.sin(i * 127.1 + 11.7) * 43758.5453;
  return v - Math.floor(v); // from 0 to 1: the same at each drawing
};

/** Today's feast for a card, or null. `?day=2027-10-31` in the page's address shows that day's, as on the sites. */
export function feast(config, format) {
  if (config.look === "theme" || config.feasts === false || !format.spoken) return null;
  const asked = /^(\d{4})-(\d\d)-(\d\d)$/.exec(new URLSearchParams(location.search).get("day") ?? "");
  const [year, month, day] = asked ? asked.slice(1).map(Number) : format.date();
  return calendar(new Date(year, month - 1, day), format.language);
}

/** The drawing `name`, its foot at (x, 0); null until it is there: `again` is called then. */
function piece(name, x, scale, again) {
  const drawing = drawings.get(name);
  if (drawing) {
    const placed = s("g", { transform: `translate(${x.toFixed(1)} 0) scale(${scale.toFixed(3)})` });
    placed.append(...[...drawing.childNodes].map((one) => one.cloneNode(true)));
    return placed;
  }
  if (drawing === undefined) load(name);
  waiting.add(again);
  return null;
}

const waiting = new Set();
async function load(name) {
  drawings.set(name, null);
  try {
    const answer = await fetch(`${HERE}${name}.svg`);
    if (!answer.ok) throw new Error(answer.statusText);
    const read = new DOMParser().parseFromString(await answer.text(), "image/svg+xml").documentElement;
    if (read.localName !== "svg") throw new Error(name);
    drawings.set(name, document.importNode(read, true));
    for (const again of waiting) again();
    waiting.clear();
  } catch {
    setTimeout(() => drawings.delete(name), RETRY); // the shore stays as on any other day
  }
}

/**
 * What stands around the house at `home`: `pines` are the place's, [x, height]; the one `beside` it
 * gives way to what the feast brings.
 */
export function around(today, { home, size, pines, beside }, again) {
  if (!today) return [...pines, beside].map(([x, high]) => pine(x, high));
  const [x, high] = beside;
  const tree = ([at, tall]) => (today.trees && piece("pine", at, tall / 100, again)) || pine(at, tall);
  const shore = today.town ? "town" : today.shore;
  const out = [shore && piece(`shore-${shore}`, x - 74 * size, size, again), ...pines.map(tree)];
  if (today.great) out.push(piece("great", x, (high * 1.55) / 150, again) ?? pine(x, high), today.gifts && piece("gifts", x, size * 0.8, again));
  else if (today.boat) out.push(piece(`boat-${today.boat}`, x, size * 1.05, again) ?? pine(x, high));
  else out.push(tree(beside));
  if (today.great && today.boat && today.boat !== "pine") out.push(piece(`boat-${today.boat}`, x - 66 * size, size * 0.8, again));
  if (today.bamboo) out.push(piece("bamboo", home + 100 * size, size, again));
  return out.filter(Boolean);
}

/** Snow on the roof of the house at `x` (scene.js). */
export const roof = (today, x, scale) =>
  today?.snow &&
  s("path", { class: "snow", transform: `translate(${x.toFixed(1)} 0) scale(${scale})`, d: "M-94 -33L-40 -91L14 -33M-12 -73H81L103 -34" });

const PETAL = "M0 4Q-3.6 1.6 -2.8 -1.6Q-2 -4 0 -2.4Q2 -4 2.8 -1.6Q3.6 1.6 0 4Z";
const LEAF = "M0 4.5L.4 2L3 2.4L2.6 1.4L4.4 -.4L2.4 -1.6L1.4 -.8L1.6 -3.4L0 -4.6L-1.6 -3.4L-1.4 -.8L-2.4 -1.6L-4.4 -.4L-2.6 1.4L-3 2.4L-.4 2Z";
const FALLS = {
  petal: [PETAL, "f-petal"],
  rose: [PETAL, "f-rose"],
  white: [PETAL, "f-snow"],
  green: [PETAL, "f-leaf"],
  clover: [PETAL, "f-leaf"],
  osmanthus: ["M-1.5 -1.5h3v3h-3z", "f-gold"],
  beans: ["M-1.5 -2h3v4h-3z", "f-crepe"],
  marigold: [PETAL, "f-orange"],
  maple: [LEAF, "f-orange", "f-ember"],
  confetti: ["M-1.6 -2.4h3.2v4.8h-3.2z", "f-red", "f-gold", "f-teal", "f-violet"],
};
const LANTERN = "M-3.4 -4.4h6.8l-1 8.8h-4.8z";
const BAT = "M0 1Q-2 -3 -5 -2Q-8 -5 -13 -4Q-10 -2 -9 2Q-5 0 -3 3L0 5L3 3Q5 0 9 2Q10 -2 13 -4Q8 -5 5 -2Q2 -3 0 1Z";

/** What is in the air (nobody crosses it without a `lane`), over the right side of the card: the words have the left one. */
export function air(today, { width, shore, home, lane }, again) {
  const out = [];
  if (!today) return out;
  const from = width * 0.42;
  const drift = (i, d, css, name) => {
    const slow = 11 + 9 * some(i + 40);
    const style = `--x:${(from + (width - from) * some(i)).toFixed(1)}px;--y:${(48 + (shore - 60) * some(i + 20)).toFixed(1)}px;--shore:${shore}px;--turn:${Math.round(360 * some(i + 60))}deg;animation-duration:${slow.toFixed(1)}s;animation-delay:${(-slow * some(i + 80)).toFixed(1)}s`;
    return s("path", { class: `${name} ${css}`, style, d });
  };
  if (today.fireworks) {
    [[0.62, 0.22, "f-gold"], [0.8, 0.4, "f-rose"], [0.92, 0.26, "f-teal"]].forEach(([x, y, css], i) => {
      let rays = "";
      for (let k = 0; k < 14; k++) {
        const [dx, dy] = [Math.cos((k * Math.PI) / 7), Math.sin((k * Math.PI) / 7)];
        rays += `M${(dx * 9).toFixed(1)} ${(dy * 9).toFixed(1)}L${(dx * 24).toFixed(1)} ${(dy * 24).toFixed(1)}`;
      }
      const burst = s("g", { class: "burst", style: `animation-delay:${i * -1.7}s` }, glow(0, 0, 34, 0.35), s("path", { class: `rays ${css}`, d: rays }));
      out.push(s("g", { transform: `translate(${(width * x).toFixed(1)} ${(shore * y + 20).toFixed(1)})` }, burst));
    });
  }
  if (today.guide) {
    const star = "M0 -9L1.6 -1.6L9 0L1.6 1.6L0 9L-1.6 1.6L-9 0L-1.6 -1.6Z";
    out.push(s("g", { transform: `translate(${home} ${shore - 100})` }, glow(0, 0, 26, 0.9), s("path", { class: "f-warm", d: star })));
  }
  if (today.sky && lane != null) {
    const flyer = piece(`sky-${today.sky}`, 0, width > 520 ? 0.5 : 0.4, again);
    if (flyer) out.push(s("g", { class: "flyer", style: `--from:${(width * 0.3).toFixed(1)}px;--x:${(width * 0.66).toFixed(1)}px;--y:${lane}px;--end:${width + 90}px` }, flyer));
  }
  if (today.bats) {
    [[0.6, 0.3, 0.8], [0.72, 0.2, 1], [0.88, 0.36, 0.7]].forEach(([x, y, size]) =>
      out.push(s("path", { class: "build", d: BAT, transform: `translate(${(width * x).toFixed(1)} ${(shore * y).toFixed(1)}) scale(${size})` })),
    );
  }
  if (today.rise) for (let i = 0; i < 7; i++) out.push(drift(i, LANTERN, "f-orange", "rise"));
  const [d, ...colours] = FALLS[today.fall] ?? [];
  if (d) for (let i = 0; i < 12; i++) out.push(drift(i, d, colours[i % colours.length], "fall"));
  if (today.snow) for (let i = 0; i < 9 * today.snow; i++) out.push(drift(i, "M-1.5 0a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0 -3 0z", "f-snow", "fall"));
  return out;
}
