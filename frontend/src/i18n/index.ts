import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import type { Language } from "../api/types";
import enCommon from "./locales/en/common.json";
import esCommon from "./locales/es/common.json";

export const LANGUAGE_STORAGE_KEY = "coffee_club_lang";
export const DEFAULT_LANGUAGE: Language = "es";

export function normalizeLanguage(raw: string | null | undefined): Language {
  if (!raw) return DEFAULT_LANGUAGE;
  const base = raw.trim().toLowerCase().split(/[-_]/)[0];
  return base === "en" ? "en" : "es";
}

export function getInitialLanguage(): Language {
  try {
    const stored = window.localStorage.getItem(LANGUAGE_STORAGE_KEY);
    if (stored === "es" || stored === "en") {
      return stored;
    }
  } catch {
    // Ignore storage access errors in restricted environments.
  }
  return DEFAULT_LANGUAGE;
}

export function persistLanguagePreference(lang: Language): void {
  try {
    window.localStorage.setItem(LANGUAGE_STORAGE_KEY, lang);
  } catch {
    // Ignore storage write errors.
  }
  if (typeof document !== "undefined") {
    document.documentElement.lang = lang;
  }
}

const initialLng = typeof window !== "undefined" ? getInitialLanguage() : DEFAULT_LANGUAGE;

void i18n.use(initReactI18next).init({
  resources: {
    es: { common: esCommon },
    en: { common: enCommon },
  },
  lng: initialLng,
  fallbackLng: "es",
  supportedLngs: ["es", "en"],
  defaultNS: "common",
  ns: ["common"],
  interpolation: {
    escapeValue: false,
  },
});

if (typeof document !== "undefined") {
  document.documentElement.lang = initialLng;
}

i18n.on("languageChanged", (lng) => {
  const normalized = normalizeLanguage(lng);
  if (typeof document !== "undefined") {
    document.documentElement.lang = normalized;
  }
});

export default i18n;
