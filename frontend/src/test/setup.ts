import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";

import i18n, { persistLanguagePreference } from "../i18n";

if (typeof URL.createObjectURL !== "function") {
  URL.createObjectURL = vi.fn(() => "blob:mock-preview-url");
}
if (typeof URL.revokeObjectURL !== "function") {
  URL.revokeObjectURL = vi.fn();
}

beforeEach(async () => {
  window.localStorage.clear();
  persistLanguagePreference("es");
  await i18n.changeLanguage("es");
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
