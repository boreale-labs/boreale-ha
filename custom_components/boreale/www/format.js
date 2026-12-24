// Texts, durations and times, in the user's language and Home Assistant's time zone.
import { TEXT } from "./text.js";

const NAMES = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"];

/** The day a week starts with (0 is Sunday): the user's choice, else their language's. */
function firstDay(choice, language) {
  const chosen = NAMES.indexOf(String(choice).slice(0, 3));
  if (chosen >= 0) return chosen;
  const locale = new Intl.Locale(language);
  return ((locale.getWeekInfo?.() ?? locale.weekInfo)?.firstDay ?? 1) % 7;
}

export function texts(language) {
  return TEXT[language] || TEXT[(language || "en").split("-")[0]] || TEXT.en;
}

export class Format {
  constructor(hass) {
    this.language = hass.locale?.language || hass.language || "en";
    this.texts = texts(this.language);
    this.spoken = this.language.startsWith("en") || this.texts !== TEXT.en; // else its feasts are not known
    const clock = hass.locale?.time_format;
    const time = (timeZone) =>
      new Intl.DateTimeFormat(this.language, {
        hour: "numeric",
        minute: "2-digit",
        timeZone,
        ...(clock === "12" && { hour12: true }),
        ...(clock === "24" && { hourCycle: "h23" }),
      });
    this.time = time(hass.config.time_zone);
    this.wall = time("UTC");
    const day = (weekday) => new Intl.DateTimeFormat(this.language, { weekday, timeZone: "UTC" });
    this.weekdays = { long: day("long"), short: day("short") };
    this.first = firstDay(hass.locale?.first_weekday, this.language);
    this.calendar = new Intl.DateTimeFormat("en-US", { year: "numeric", month: "numeric", day: "numeric", timeZone: hass.config.time_zone });
    this.day = new Intl.DateTimeFormat(this.language, { weekday: "long", timeZone: hass.config.time_zone });
  }

  /** The year, the month and the day it is in Home Assistant's time zone. */
  date() {
    const parts = Object.fromEntries(this.calendar.formatToParts(new Date()).map(({ type, value }) => [type, Number(value)]));
    return [parts.year, parts.month, parts.day];
  }

  /** The text `key`, its {placeholders} filled. */
  t(key, values = {}) {
    return this.texts[key].replace(/\{(\w+)\}/g, (_, name) => values[name] ?? "");
  }

  /** "1 h 05", "45 min", as the language writes them. */
  duration(minutes) {
    const m = Math.max(0, Math.round(minutes));
    const values = { h: Math.floor(m / 60), m: m % 60, mm: String(m % 60).padStart(2, "0") };
    return this.t(m < 60 ? "minutes" : m % 60 ? "hours_minutes" : "hours", values);
  }

  /** "2:30": where seven of them stand side by side. */
  short(minutes) {
    const m = Math.max(0, Math.round(minutes));
    return `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}`;
  }

  /** The name of a day, by the console's ("mon"…) or by its date. */
  weekday(day, style = "long") {
    const at = NAMES.indexOf(day.slice(0, 3));
    const name = this.weekdays[style].format(at < 0 ? Date.parse(`${day}T12:00:00Z`) : Date.UTC(2023, 0, 1 + at, 12));
    return (name.charAt(0).toLocaleUpperCase(this.language) + name.slice(1)).replace(/\.$/, "");
  }

  /** "HH:MM:SS", as the console says a time of day. */
  hour(text) {
    const [hours, minutes] = text.split(":").map(Number);
    return this.wall.format(Date.UTC(2023, 0, 1, hours, minutes));
  }

  clock(seconds) {
    return this.time.format(seconds * 1000);
  }

  /** A time, with its day when it is not within the last hours. */
  since(seconds, now) {
    return now - seconds < 20 * 3600 ? this.clock(seconds) : `${this.day.format(seconds * 1000)} ${this.clock(seconds)}`;
  }

  gigabytes(bytes) {
    const options = { style: "unit", unit: "gigabyte", maximumFractionDigits: 1 };
    return new Intl.NumberFormat(this.language, options).format(bytes / 1024 ** 3);
  }

  percent(value) {
    return new Intl.NumberFormat(this.language, { style: "percent" }).format(value / 100);
  }
}
