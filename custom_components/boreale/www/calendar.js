// Made by tools/feasts.mjs from boreale-site's assets/feasts.js: change it there.
/** The pieces of the feast that `day` (a local Date) has in the language `code`; null without one. */
export function calendar(day, code) {
  return feast(day, code, code.split("-")[0]);

  function feast(date, code, tongue) {
    const y = date.getFullYear(), d = (date.getMonth() + 1) * 100 + date.getDate();
    // The month and the day as one number: 1224 is Christmas Eve. `to` may be in the next year.
    const during = (from, to) => (from <= to ? d >= from && d <= to : d >= from || d <= to);
    const speaks = (...codes) => codes.includes(code) || codes.includes(tongue);
    const found = {};

    // Until when the pines stay lit: the Epiphany where it is kept, the Orthodox
    // Christmas in Russian, the new year in Chinese and Korean, and in Japan
    // they give way to the new year's own decorations.
    const until = speaks('ru') ? 108 : speaks('ja') ? 1226 : speaks('zh', 'ko') ? 101 : 106;
    if (during(1201, until)) Object.assign(found, { trees: true, great: true, town: true, moon: true, lanterns: true, snow: 2 });
    // In Russian the gifts and the troika come for the new year.
    if (speaks('ru') ? during(1220, 107) : during(1201, 1226)) found.sky = speaks('ru') ? 'troika' : 'sleigh';
    if (speaks('ru') ? during(1228, 107) : during(1218, 1226)) found.gifts = true;
    if (speaks('ru') ? during(1220, 1229) || during(103, 108) : during(1212, 1229)) found.boat = 'pine';

    // Nothing else in the sky than the fireworks, for the few evenings around midnight.
    if (during(1230, speaks('ja') ? 101 : 102)) Object.assign(found, { fireworks: true, boat: 'clock', lanterns: true, moon: false, sky: undefined });
    if (speaks('ja') && during(101, 107)) Object.assign(found, { boat: 'mochi', bamboo: true, lanterns: true, moon: d > 101, sky: d > 101 ? 'cranes' : undefined });

    // The Epiphany: the kings' cake in French, on the tables for weeks; the
    // Befana on her broom in Italian; the three kings elsewhere.
    if (speaks('fr') && during(103, 120)) {
      found.boat = 'cake';
      if (d > 106) Object.assign(found, { year: true, shore: 'evening', moon: true, lanterns: true, snow: 1 });
    }
    if (speaks('it') && during(103, 106)) found.sky = 'befana';
    if (speaks('es', 'pt', 'de', 'nl', 'it') && during(103, 106)) found.boat = 'kings';
    if (speaks('es') && during(103, 106)) found.gifts = true;

    // The star of the kings takes the moon's place.
    if (speaks('fr', 'es', 'pt', 'de', 'nl', 'it') && during(103, 106)) Object.assign(found, { guide: true, moon: false });

    // Saint Nicholas opens the Advent: he brings his basket, and in Dutch he
    // comes by steamer from the middle of November.
    if (speaks('fr', 'de') && during(1201, 1206)) Object.assign(found, { year: true, boat: 'saint', sky: undefined });
    if (speaks('nl') && during(1201, 1206)) Object.assign(found, { year: true, boat: 'steamer', sky: undefined });
    return Object.keys(found).length ? found : rest(date, speaks);
  }

  // From January to November, drawn by feasts-year.js. Each feast has a season
  // to enjoy it, `before` and `after` its day, and its own evenings, when it
  // gives what it has of best (`best`, from `eves` days before its day to
  // `after`). Where two seasons meet, the last lines choose.
  function rest(date, speaks) {
    const y = date.getFullYear();
    const seasons = [];
    const on = (when, before, after, pieces, eves = 0, best) => {
      const since = days(date, when);
      if (since >= -before && since <= after) seasons.push({ since, long: after > 3, pieces: Object.assign({ year: true }, pieces, best && since >= -eves ? best : null) });
    };
    const fixed = (md) => Date.UTC(y, Math.floor(md / 100) - 1, md % 100);
    const [moonyear, boats, sevens, harvest] = moondays(y, speaks('ko'));

    if (moonyear && speaks('zh')) {
      // The dragon, midnight's fireworks, then the Lantern Festival under the full moon.
      const year = { shore: 'gate', boat: 'kumquat', lanterns: true }, since = days(date, moonyear);
      on(moonyear, 12, 15, Object.assign(year, since >= -1 && since <= 1 ? { fireworks: true } : since >= 11 ? { moon: true, rise: true } : { dragon: true }));
      on(boats, 10, 1, { shore: 'gate', boat: 'dragonboat', lanterns: true });
      on(sevens, 8, 1, { shore: 'cherry', boat: 'roses', stars: 'magpies', fall: 'petal', lanterns: true });
      on(harvest, 14, 3, { shore: 'gate', boat: 'mooncakes', moon: 'rabbit', fall: 'osmanthus', lanterns: true, rise: true });
    }
    if (moonyear && speaks('ko')) {
      on(moonyear, 10, 4, { shore: 'hanok', boat: 'pouch', sky: 'kites', lanterns: true, snow: 1 });
      on(moonyear + 14 * 864e5, 3, 1, { shore: 'hanok', boat: 'pouch', moon: 'great', lanterns: true });
      on(harvest, 12, 3, { shore: 'hanok', boat: 'songpyeon', moon: 'rabbit', lanterns: true, fall: 'maple' });
    }
    if (speaks('ja')) {
      on(fixed(203), 7, 0, { shore: 'evening', boat: 'oni', lanterns: true, fall: 'beans', moon: true });
      on(fixed(303), 13, 0, { shore: 'cherry', boat: 'dolls', lanterns: true, fall: 'petal' });
      on(fixed(401), 11, 11, { shore: 'cherry', boat: 'dango', moon: true, lanterns: true, fall: 'petal' });
      on(fixed(505), 14, 1, { shore: 'poles', boat: 'carps', fall: 'green', lanterns: true });
      on(fixed(707), 12, 0, { shore: 'grove', boat: 'wish', stars: true, lanterns: true });
      if (moonyear) on(harvest, 14, 2, { shore: 'maple', boat: 'dango', moon: 'rabbit', lanterns: true, fall: 'maple' });
    }

    // Candlemas and its pancakes; Saint Valentine, who in Brazil has the eve of Saint Anthony.
    if (speaks('fr')) on(fixed(202), 7, 0, { shore: 'evening', boat: 'crepes', lanterns: true, moon: true });
    on(fixed(code === 'pt-BR' ? 612 : 214), 9, 0, { shore: 'love', boat: 'roses', sky: 'balloon', lanterns: true, fall: 'rose' });
    if (speaks('en')) on(fixed(317), 9, 0, { shore: 'clover', boat: 'pot', bow: true, lanterns: true, fall: 'clover' });
    // Mimosa, and tulips, for the women's day.
    if (speaks('it', 'ru')) on(fixed(308), 5, 0, { shore: 'apple', boat: 'mimosa', lanterns: true, fall: 'osmanthus' });

    // Around Easter: the carnival until its Tuesday, or the week of pancakes in
    // Russian; the eggs, and the bells that come back to France.
    const paschal = easter(y, speaks('ru')), earlier = (n) => paschal - n * 864e5;
    if (speaks('fr', 'de', 'nl', 'es', 'pt', 'it')) on(earlier(47), 10, 0, { shore: 'carnival', boat: 'mask', lanterns: true, fall: 'confetti' });
    if (speaks('ru')) on(earlier(49), 7, 0, { shore: 'fair', boat: 'crepes', fire: true, lanterns: true, snow: 1 });
    if (!speaks('ja', 'zh', 'ko')) on(paschal, speaks('ru') ? 7 : 14, speaks('ru') ? 7 : 1, { shore: 'apple', boat: speaks('ru') ? 'kulich' : 'eggs', fall: 'white', lanterns: true }, 1, speaks('fr') ? { sky: 'bells' } : null);
    if (code === 'fr') on(fixed(501), 7, 0, { shore: 'apple', boat: 'muguet', fall: 'white', lanterns: true });

    // The fires of Saint John and of June's other saints; Kupala's in Russian.
    if (speaks('pt', 'es')) on(fixed(624), speaks('pt') ? 19 : 9, code === 'pt-BR' ? 6 : 0, { shore: 'fair', boat: code === 'pt-BR' ? 'corn' : speaks('pt') ? 'basil' : 'brazier', fire: true, flies: true, lanterns: true }, 1, speaks('pt') ? { rise: true } : null);
    if (speaks('ru')) on(fixed(707), 9, 0, { shore: 'fair', boat: 'brazier', fire: true, flies: true, lanterns: true });

    // Halloween; the Day of the Dead in Latin America, from the last days of October.
    if (!speaks('ru')) on(fixed(code === 'es-419' ? 1026 : 1031), code === 'es-419' ? 11 : 16, 0, { shore: 'field', boat: 'jack', moon: 'harvest', bats: true, mist: true, fall: 'maple' });
    if (code === 'es-419') on(fixed(1102), 6, 2, { shore: 'ofrenda', boat: 'altar', wings: true, lanterns: true, fall: 'marigold' });
    if (speaks('de', 'nl')) on(fixed(1111), 10, 0, { shore: 'walk', boat: 'goose', moon: true, lanterns: true, fall: 'maple' });
    if (speaks('nl')) on(fixed(1130), 15, 0, { shore: 'evening', boat: 'steamer', moon: true, lanterns: true, fall: 'maple' });

    // Today's; else a feast of many days that has begun; else the next to come; else the one just past.
    const order = ({ since, long }) => (since === 0 ? 0 : long && since > 0 ? 1 : since < 0 ? 2 : 3);
    const next = seasons.sort((a, b) => order(a) - order(b) || Math.abs(a.since) - Math.abs(b.since))[0];
    return next ? next.pieces : null;
  }

  // The Chinese calendar's feasts in a year: the new year, the dragon boats, the
  // Sevens and the moon of the eighth month, from the new moons on Beijing's
  // clock. Browsers' own calendar is a day off in 2027 and 2030.
  function moondays(y, korean) {
    const found = { 2027: [206, 609, 808, 915], 2028: [126, 528, 826, 1003], 2029: [213, 616, 816, 922], 2030: [203, 605, 805, 912], 2031: [123, 624, 824, 1001], 2032: [211, 612, 812, 919], 2033: [131, 601, 801, 908], 2034: [219, 620, 820, 927], 2035: [208, 610, 810, 916] }[y] || [];
    // Those two years the new moon is after midnight in Seoul: a day later there.
    return found.map((md, i) => Date.UTC(y, Math.floor(md / 100) - 1, (md % 100) + (korean && !i && y < 2029 ? 1 : 0)));
  }
  function days(date, from) { return Math.round((Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) - from) / 864e5); }
  // Easter Sunday: Meeus's reckoning, the Julian one moved to our calendar for the Orthodox.
  function easter(y, orthodox) {
    if (orthodox) {
      const d = (19 * (y % 19) + 15) % 30, e = (2 * (y % 4) + 4 * (y % 7) - d + 34) % 7, f = d + e + 114;
      return Date.UTC(y, Math.floor(f / 31) - 1, (f % 31) + 1 + 13);
    }
    const a = y % 19, b = Math.floor(y / 100), c = y % 100, h = (19 * a + b - Math.floor(b / 4) - Math.floor((b - Math.floor((b + 8) / 25) + 1) / 3) + 15) % 30;
    const l = (32 + 2 * (b % 4) + 2 * Math.floor(c / 4) - h - (c % 4)) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451), f = h + l - 7 * m + 114;
    return Date.UTC(y, Math.floor(f / 31) - 1, (f % 31) + 1);
  }
}
