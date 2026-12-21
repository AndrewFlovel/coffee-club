import type { Language } from "../api/types";

const LOCALE_MAP: Record<Language, string> = {
  es: "es-ES",
  en: "en-US",
};

/**
 * Format a YYYY-MM-DD calendar date in UTC so negative timezone offsets never shift the day.
 */
export function formatDate(isoDate: string | null | undefined, lang: Language): string {
  if (!isoDate) return "—";
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(isoDate.trim());
  const dateObj = match
    ? new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])))
    : new Date(isoDate);

  if (Number.isNaN(dateObj.getTime())) return isoDate;

  return new Intl.DateTimeFormat(LOCALE_MAP[lang] ?? "es-ES", {
    dateStyle: "medium",
    timeZone: "UTC",
  }).format(dateObj);
}

export function formatDateTime(isoDateTime: string | null | undefined, lang: Language): string {
  if (!isoDateTime) return "—";
  const dateObj = new Date(isoDateTime);
  if (Number.isNaN(dateObj.getTime())) return isoDateTime;

  return new Intl.DateTimeFormat(LOCALE_MAP[lang] ?? "es-ES", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(dateObj);
}

export function formatNumber(
  value: number | null | undefined,
  lang: Language,
  options?: Intl.NumberFormatOptions,
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return new Intl.NumberFormat(LOCALE_MAP[lang] ?? "es-ES", options).format(value);
}

/**
 * Mirrors BrewRound.save() ratio formatting: round(yield / dose, 1), stripping trailing .0.
 */
export function computeDoseYieldRatioPreview(
  doseGrams: number | string,
  yieldGrams: number | string,
): string | null {
  const dose = typeof doseGrams === "string" ? Number(doseGrams) : doseGrams;
  const bevYield = typeof yieldGrams === "string" ? Number(yieldGrams) : yieldGrams;
  if (!Number.isFinite(dose) || !Number.isFinite(bevYield) || dose <= 0 || bevYield <= 0) {
    return null;
  }
  const rounded = Math.round((bevYield / dose) * 10) / 10;
  const formatted = Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(1);
  return `1:${formatted}`;
}

export function todayIsoDate(): string {
  const now = new Date();
  const year = now.getFullYear();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}
