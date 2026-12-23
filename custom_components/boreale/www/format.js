// Texts, durations and times, in the user's language and Home Assistant's time zone.
import { TEXT } from "./text.js";

export function texts(language) {
  return TEXT[language] || TEXT[(language || "en").split("-")[0]] || TEXT.en;
}

export class Format {
  constructor(hass) {
    this.language = hass.locale?.language || hass.language || "en";
    this.texts = texts(this.language);
    const clock = hass.locale?.time_format;
    this.time = new Intl.DateTimeFormat(this.language, {
      hour: "numeric",
      minute: "2-digit",
      timeZone: hass.config.time_zone,
      ...(clock === "12" && { hour12: true }),
      ...(clock === "24" && { hourCycle: "h23" }),
    });
    this.day = new Intl.DateTimeFormat(this.language, { weekday: "long", timeZone: hass.config.time_zone });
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
