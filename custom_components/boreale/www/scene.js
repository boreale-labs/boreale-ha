// The drawing the cards share: the picture behind, what stands on the shore, and the colours.
const HERE = new URL(".", import.meta.url).href;
const SVG = "http://www.w3.org/2000/svg";
const SHORE = 0.8462; // where the shore is in the pictures, from their top
export const WIDE = 520; // from this width, the wide picture and the wide layout

/** An HTML element: its properties, then its children (text stays text: nothing here is read as HTML). */
export function h(tag, properties = {}, ...children) {
  const element = document.createElement(tag);
  for (const [name, value] of Object.entries(properties)) {
    if (name in element) element[name] = value;
    else if (value != null) element.setAttribute(name, value);
  }
  element.append(...children.filter((child) => child != null && child !== ""));
  return element;
}

/** The same for a drawing. */
export function s(tag, attributes = {}, ...children) {
  const element = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name === "style") element.style.cssText = value; // as an attribute, ha.boreale.dev's policy refuses it
    else if (value != null) element.setAttribute(name, typeof value === "number" ? +value.toFixed(1) : value);
  }
  element.append(...children.filter((child) => child != null));
  return element;
}

// A font face inside a shadow root is ignored: it goes to the page, under a name of ours.
const SORA = "Boreale Sora";
if (![...document.fonts].some((face) => face.family.replaceAll('"', "") === SORA)) {
  document.fonts.add(new FontFace(SORA, `url(${HERE}sora.woff2)`, { weight: "100 800", display: "swap" }));
}

/** The house, its foot at (x, 0); its windows lit or not. */
export function house(x, scale, lit) {
  return s(
    "g",
    { transform: `translate(${x.toFixed(1)} 0) scale(${scale})` },
    s("path", { class: "build", d: "M52 -88h13v22h-13zM-92 -34L-70 -72H80L102 -34Z" }),
    s("path", { class: "build-2", d: "M-82 -34H92V0H-82Z" }),
    s("path", { class: "build", d: "M-92 -34L-40 -90L12 -34H-1L-40 -76L-79 -34ZM18 -28h15v28h-15z" }),
    s("path", { class: "build-2", d: "M-74 -35L-40 -76L-6 -35V0H-74Z" }),
    s("path", { class: lit ? "window" : "dark", d: "M-62 -6V-36L-40 -62L-18 -36V-6ZM49 -26h27v14h-27z" }),
    s("path", { class: "build-2", d: "M-41.5 -62h3v56h-3zM-62 -33h44v3h-44zM61 -26h3v14h-3z" }),
  );
}

/** A pine, its foot at (x, 0). */
export function pine(x, height) {
  let right = "";
  let left = "";
  for (let k = 1; k <= 5; k++) {
    const y = -height + height * 0.92 * (k / 5) ** 0.92;
    const w = height * 0.17 * (k / 5) ** 0.85;
    const at = (dx, dy) => `L${(x + dx).toFixed(1)} ${(y + dy).toFixed(1)}`;
    right += at(w, 0) + at(w * 0.42, -0.6);
    left = at(-w * 0.42, -0.6) + at(-w, 0) + left;
  }
  return s("path", { class: "build", d: `M${x} ${-height}${right}L${x} 0${left}Z` });
}

export const glow = (cx, cy, r, opacity) => s("circle", { cx, cy, r, fill: "url(#glow)", opacity });

/** What stands on the shore, and its reflection in the lake. */
export function land(width, shore, ...things) {
  const reflected = things.map((thing) => thing.cloneNode(true));
  return s(
    "g",
    {},
    s("g", { mask: "url(#water)" }, s("g", { transform: `translate(0 ${shore + 3}) scale(1 -1)` }, ...reflected)),
    s("g", { transform: `translate(0 ${shore + 1})` }, ...things),
    s("rect", { x: 0, y: shore, width, height: 3, class: "land" }),
  );
}

export function definitions(width, shore) {
  const stop = (offset, color, opacity) => s("stop", { offset: String(offset), "stop-color": color, "stop-opacity": opacity });
  const water = { x: 0, y: shore, width, height: 46 };
  return s(
    "defs",
    {},
    s("radialGradient", { id: "glow" }, stop(0, "var(--glow)", "var(--glow-strength)"), stop(1, "var(--glow)", "0")),
    s("linearGradient", { id: "fade", x1: "0", y1: "0", x2: "0", y2: "1" }, stop(0, "#fff", ".5"), stop(1, "#fff", "0")),
    s("linearGradient", { id: "f-needles", x2: "0", y2: "1" }, stop(0, "var(--f-needle-1)", 1), stop(1, "var(--f-needle-3)", 1)),
    s("mask", { id: "water", maskUnits: "userSpaceOnUse", ...water }, s("rect", { ...water, fill: "url(#fade)" })),
  );
}

/** Puts the picture so that its shore is `shore` px down a card `width` px wide. */
export function place(image, width, shore, dark) {
  const wide = width > WIDE;
  const height = Math.max(shore / SHORE, width / (wide ? 1920 / 810 : 800 / 1080));
  const source = `${HERE}${dark ? "night" : "dawn"}${wide ? "" : "-phone"}.webp`;
  if (image.src !== source) image.src = source;
  image.style.height = `${height.toFixed(1)}px`;
  image.style.top = `${(shore - height * SHORE).toFixed(1)}px`;
}

export const STYLE = `
:host { display: block; }
:host([hidden]), [hidden] { display: none !important; }
.card {
  --bg: #f4f7fd; --panel: rgb(251 253 255 / .9); --text: #0e1a33; --muted: #2f3d5a; --accent: #00866c; --warn: #7a3f00;
  --action: #0e1a33; --on-action: #fff; --edge: rgb(14 26 51 / .16); --land: #2c4470; --build: #22375f; --build-2: #3a5688;
  --window: #ffe0a3; --dark: #2c4470; --glow: #ffc987; --glow-strength: .75; --track: rgb(255 255 255 / .8);
  --soon: rgb(0 134 108 / .42); --more: #8f4a00; --late: #f0a13c; --light: #fff; --path: rgb(34 55 95 / .6); --sled: #22375f; --veil: 243 246 253; --veil-strength: .6;
  --part-1: #00866c; --part-2: #3a5fb0; --part-3: #8a4fb3; --part-4: #b8456b;
  position: relative; isolation: isolate; overflow: hidden; box-sizing: border-box; background: var(--bg); color: var(--text);
  border-radius: var(--ha-card-border-radius, var(--ha-border-radius-lg, 12px));
  font: 400 15px/1.35 var(--ha-font-family-body, Roboto, sans-serif); -webkit-font-smoothing: antialiased;
}
.card.night {
  --bg: #0b1423; --panel: rgb(20 34 60 / .92); --text: #eef3fb; --muted: #c3cfe2; --accent: #3fe0bd; --warn: #ffc56b;
  --action: #f3f7fc; --on-action: #0b1424; --edge: rgb(232 238 247 / .18); --land: #040916; --build: #050b18; --build-2: #19325a;
  --window: #ffc983; --dark: #0c1a33; --glow: #ffb45e; --glow-strength: .55; --track: rgb(232 238 247 / .24);
  --soon: rgb(63 224 189 / .4); --more: #ffc56b; --late: #ffc56b; --light: #eef3fb; --path: #eef3fb; --sled: #c3cfe2; --veil: 8 16 32; --veil-strength: .5;
  --part-1: #3fe0bd; --part-2: #8db6ff; --part-3: #cfa6ff; --part-4: #ff9dbb;
}
.card.plain {
  --bg: var(--ha-card-background, var(--card-background-color)); --text: var(--primary-text-color);
  --muted: var(--secondary-text-color); --accent: var(--primary-color); --action: var(--primary-color);
  --on-action: var(--text-primary-color, #fff); --panel: transparent; --edge: var(--divider-color); --track: var(--divider-color);
  --soon: color-mix(in srgb, var(--primary-color) 40%, transparent); --land: var(--divider-color);
  --build: color-mix(in srgb, var(--primary-text-color) 55%, var(--bg));
  --build-2: color-mix(in srgb, var(--primary-text-color) 30%, var(--bg)); --part-1: var(--primary-color);
  border: var(--ha-card-border-width, 1px) solid var(--ha-card-border-color, var(--divider-color));
}
.sky { position: absolute; z-index: -2; left: 50%; max-width: none; transform: translateX(-50%); }
.veil {
  position: absolute; z-index: -1; inset: 0;
  background: linear-gradient(100deg, rgb(var(--veil) / var(--veil-strength)), rgb(var(--veil) / 0) 62%);
}
.plain .sky, .plain .veil { display: none; }
.scene { position: absolute; left: 0; top: 0; overflow: visible; pointer-events: none; }
.build { fill: var(--build); } .build-2 { fill: var(--build-2); } .window { fill: var(--window); } .dark { fill: var(--dark); }
.land { fill: var(--land); }
.scene text { fill: var(--text); font: 500 13px var(--ha-font-family-body, Roboto, sans-serif); }
.scene .muted { fill: var(--muted); } .scene .strong { font-weight: 700; } .scene .more { fill: var(--more); }
.top { position: relative; box-sizing: border-box; padding: 18px 20px 0; }
.head { display: flex; align-items: center; gap: 8px; min-height: 26px; font-weight: 600; font-size: 16px; }
.name { flex: 0 1 auto; min-width: 30%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.name:has(+ .badge:not([hidden])) { min-width: 0; }
.badge { flex: none; padding: 0 6px; border: 1px solid currentColor; border-radius: 6px; font-size: 11px; line-height: 16px; white-space: nowrap; color: var(--muted); }
.kaihen { font-size: 12px; line-height: 16px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: var(--muted); }
.now { display: flex; align-items: center; justify-content: flex-end; gap: 8px; flex: 1 1 0; min-width: 0; font-weight: 500; font-size: 14px; color: var(--muted); }
.now span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.now img { width: 26px; height: 26px; border-radius: 7px; flex: none; }
.figure { font: 600 62px/1.05 "${SORA}", var(--ha-font-family-heading, sans-serif); letter-spacing: -.05em; margin: 8px 0 2px; white-space: nowrap; }
.figure small { font-size: .5em; letter-spacing: -.02em; }
.figure.more { color: var(--more); }
.calm .figure { font-size: 42px; margin-top: 4px; }
.title { font: 600 27px/1.15 "${SORA}", var(--ha-font-family-heading, sans-serif); letter-spacing: -.035em; margin: 10px 0 3px; text-wrap: balance; }
.title.large { font-size: 38px; margin: 6px 0 2px; }
.line { font-weight: 600; font-size: 16px; }
.detail { color: var(--muted); font-size: 14px; }
.days { position: absolute; left: 0; top: 0; }
.days button { position: absolute; box-sizing: border-box; padding: 0; background: none; box-shadow: none; border-radius: 14px; }
.days button[aria-pressed="true"] { box-shadow: inset 0 0 0 2px var(--action); }
.days button:disabled { opacity: 1; }
.scene .number { font-weight: 700; } .scene .today { fill: var(--accent); font-weight: 700; }
.chips { flex-wrap: nowrap; overflow-x: auto; scrollbar-width: none; margin: 0 -20px; padding: 3px 20px; }
.chips button { flex: none; max-width: 60%; overflow: hidden; text-overflow: ellipsis; }
.games { list-style: none; margin: 14px 0 0; padding: 0; display: grid; gap: 10px 28px; }
.wide .games { grid-template-columns: 1fr 1fr; }
.games li { display: grid; grid-template-columns: 34px 1fr auto; gap: 4px 10px; align-items: center; font-size: 14px; }
.games img, .games i { width: 34px; height: 34px; border-radius: 9px; grid-row: span 2; background: var(--track); }
.games b { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; }
h3 { margin: 16px 0 0; font: 600 14px/1.3 var(--ha-font-family-body, Roboto, sans-serif); color: var(--muted); }
.games small { grid-column: 2 / 4; font-size: 13px; color: var(--muted); }
.games i { display: grid; place-items: center; font: 600 15px/1 var(--ha-font-family-body, Roboto, sans-serif); color: var(--muted); }
.games span { font-weight: 600; white-space: nowrap; }
.games div { grid-column: 2 / 4; height: 4px; border-radius: 4px; background: var(--track); overflow: hidden; }
.games div div { background: var(--accent); }
.parts i { color: var(--bg); } .parts div { height: 6px; }
.parts b { display: flex; align-items: center; gap: 8px; } .parts .badge { font-style: normal; font-weight: 500; }
.players { margin-bottom: 6px; } .players h3 { margin-top: 16px; }
.players .head { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 8px 12px; }
.periods { display: flex; gap: 6px; margin-top: 10px; } .periods button { font-size: 14px; height: 40px; padding: 0 14px; }
.parts.who i { background: var(--track); color: var(--text); }
.who div.split { display: flex; gap: 2px; background: var(--track); }
.who div.split div { flex: none; height: 100%; }
.settings { display: grid; gap: 6px; margin-top: 18px; font-size: 14px; } .wide .settings { max-width: 440px; }
.settings div { display: flex; justify-content: space-between; align-items: baseline; gap: 16px; }
.settings span { color: var(--muted); } .settings b { font-weight: 600; white-space: nowrap; }
.give, .buffer { margin-top: 18px; } .give h3, .buffer h3 { margin: 0 0 8px; } .wide .give { max-width: 440px; }
.editor { display: grid; gap: 10px; }
.stepper, .confirm { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.stepper button { width: 48px; padding: 0; font-size: 22px; flex: none; }
.stepper button.free { width: auto; flex: 0 1 auto; padding: 0 17px; font-size: 15px; margin-left: auto; }
.stepper .value {
  flex: 0 0 auto; min-width: 112px; text-align: center; white-space: nowrap; color: var(--more);
  font: 600 22px/1.1 "${SORA}", var(--ha-font-family-heading, sans-serif); letter-spacing: -.03em;
}
.confirm .chosen { flex: 1 1 auto; }
.title.split { font-size: 24px; line-height: 1.2; }
.title.split span { display: inline-block; margin-right: .25em; }
.facts { margin-top: 12px; }
.facts button, .facts span { font-size: 14px; height: 40px; padding: 0 14px; }
.facts span { display: inline-flex; align-items: center; font-weight: 600; height: 24px; padding: 0 12px 0 0; }
.over { color: var(--more); font-weight: 600; }
.bare { padding-bottom: 14px; }
.short { max-width: calc(100% - 96px); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.under { position: relative; padding: 10px 20px 18px; }
.row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
button {
  font: 600 15px/1 var(--ha-font-family-body, Roboto, sans-serif); color: var(--text); background: var(--panel); border: 0;
  box-shadow: inset 0 0 0 1px var(--edge); border-radius: 99px; height: 44px; padding: 0 17px; cursor: pointer; white-space: nowrap;
  -webkit-tap-highlight-color: transparent; touch-action: manipulation;
}
button.chosen { background: var(--action); color: var(--on-action); box-shadow: none; }
button:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
button:disabled { opacity: .6; cursor: default; }
.grow { flex: 1 1 0; min-width: 0; padding: 0 6px; overflow: hidden; text-overflow: ellipsis; }
.picked .grow { flex-basis: auto; }
.whole { flex-basis: 100%; }
.push { margin-left: auto; }
.asked { margin: 14px 0 0; padding: 0; list-style: none; display: grid; gap: 8px; } .asked:empty { display: none; } .wide .asked { max-width: 440px; }
.asked li { display: flex; gap: 10px; align-items: center; padding: 9px 12px; border: 1px solid var(--edge); border-radius: 12px; font-size: 14px; font-weight: 600; }
.asked i { flex: none; display: grid; place-items: center; width: 22px; height: 22px; border-radius: 50%; border: 2px solid currentColor; font: 700 12px/1 var(--ha-font-family-body, Roboto, sans-serif); color: var(--muted); }
.asked .waiting { border-color: var(--warn); } .asked .waiting i { color: var(--warn); }
.asked .applied i { color: var(--accent); } .asked .refused i, .asked .expired i { color: var(--warn); }
.note { margin: 10px 0 0; color: var(--muted); font-size: 14px; }
.note:empty { display: none; }
.note.strong { color: var(--warn); font-weight: 600; }
.note.pending { padding: 10px 12px; border: 1px solid var(--warn); border-radius: 12px; color: var(--warn); font-weight: 600; }
.note.pending::before { content: "⏳ "; }
.unseen { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
/* The feasts, in the sites' colours (landscape.css). */
.card { --f-fir: #2c6b57; --f-needle-1: #1f5548; --f-needle-3: #4b9a7e; --f-far: #6275ab; --f-roof: #f4f3fb; --f-warm: #fff0c4; --f-gold: #e6a63f; }
.card.night { --f-fir: #17513f; --f-needle-1: #0a2622; --f-needle-3: #226b50; --f-far: #0b1a35; --f-roof: #8fa9cf; --f-warm: #ffe2ae; --f-gold: #f2bd63; }
.f-red { fill: #e0525c; } .f-teal { fill: #3fc9b0; } .f-violet { fill: #9b7bf0; } .f-blue { fill: #4f8ff0; } .f-rose { fill: #ff8fae; } .f-snow { fill: #eaf1fb; } .f-skin { fill: #f0c39c; } .f-crust { fill: #a8682f; } .f-orange { fill: #f09a3e; } .f-petal { fill: #ffd3df; } .f-leaf { fill: #4da56b; } .f-ember { fill: #c8562a; } .f-wine { fill: #8f2436; } .f-plum { fill: #3d2563; } .f-crepe { fill: #f6cf8d; } .f-rice { fill: #fbf3e2; } .f-shade { fill: #16294a; } .f-green { fill: #7df0c8; }
.f-gold { fill: var(--f-gold); } .f-fir { fill: var(--f-fir); } .f-far { fill: var(--f-far); } .f-roof { fill: var(--f-roof); } .f-warm { fill: var(--f-warm); }
.f-branch { fill: url(#f-needles); } .f-dark-fill { fill: #151027; } .f-glint { fill: #fff; opacity: .75; } .f-soft { opacity: .55; } .f-under { filter: brightness(.72); }
.f-line { fill: none; stroke-linecap: round; stroke-linejoin: round; } .f-dark { stroke: var(--build); } .f-gold-line { stroke: var(--f-gold); } .f-fir-line { stroke: var(--f-fir); }
.f-red-line { stroke: #e0525c; } .f-teal-line { stroke: #3fc9b0; } .f-violet-line { stroke: #9b7bf0; } .f-blue-line { stroke: #4f8ff0; } .f-rose-line { stroke: #ff8fae; } .f-skin-line { stroke: #f0c39c; } .f-crust-line { stroke: #a8682f; } .f-orange-line { stroke: #f09a3e; } .f-leaf-line { stroke: #4da56b; } .f-ember-line { stroke: #c8562a; } .f-wine-line { stroke: #8f2436; } .f-crepe-line { stroke: #f6cf8d; } .f-shade-line { stroke: #16294a; } .f-rice-line, .f-snow-line { stroke: #fbf3e2; } .f-glint-line { stroke: #fff; opacity: .6; }
.snow { fill: none; stroke: #f4f7fd; stroke-width: 7; stroke-linecap: round; stroke-linejoin: round; }
.rays { fill: none; stroke-width: 2; stroke-linecap: round; } .rays.f-gold { stroke: var(--f-gold); } .rays.f-rose { stroke: #ff8fae; } .rays.f-teal { stroke: #3fc9b0; }
.fall, .rise { opacity: .85; transform: translate(var(--x), var(--y)) rotate(var(--turn)); } .rise { transform: translate(var(--x), var(--y)); }
.flyer { transform: translate(var(--x), var(--y)); }
@media (prefers-reduced-motion: no-preference) {
  .light { transition: transform .6s cubic-bezier(.3, .7, .2, 1); }
  .halo { animation: halo 6s ease-in-out infinite alternate var(--boreale-motion, running); }
  @keyframes halo { from { opacity: .75; } to { opacity: 1; } }
  .fall { animation: fall linear infinite var(--boreale-motion, running); }
  @keyframes fall {
    from { transform: translate(var(--x), -8px) rotate(0); opacity: 0; } 12%, 88% { opacity: .85; }
    to { transform: translate(calc(var(--x) - 26px), var(--shore)) rotate(var(--turn)); opacity: 0; }
  }
  .rise { animation: rise linear infinite var(--boreale-motion, running); }
  @keyframes rise { from { transform: translate(var(--x), var(--shore)); opacity: 0; } 15%, 80% { opacity: .85; } to { transform: translate(calc(var(--x) + 18px), 0); opacity: 0; } }
  .flyer { animation: cross 60s linear var(--boreale-still, 0s) infinite var(--boreale-motion, running); }
  @keyframes cross { from { transform: translate(var(--from), var(--y)); opacity: 0; } 6% { opacity: 1; } 40%, to { transform: translate(var(--end), var(--y)); } }
  .burst { animation: burst 5s ease-out infinite var(--boreale-motion, running); }
  @keyframes burst { from { transform: scale(.1); opacity: 0; } 8% { opacity: 1; } 35% { transform: scale(1); opacity: .9; } 60%, to { transform: scale(1.15); opacity: 0; } }
}
`;
