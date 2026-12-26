import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import { AppProvider } from "../../contexts/AppContext";
import { LoginPage } from "../../pages/LoginPage";
import {
  computeDoseYieldRatioPreview,
  formatDate,
  formatNumber,
} from "../../utils/format";
import i18n, { LANGUAGE_STORAGE_KEY } from "../index";
import enCommon from "../locales/en/common.json";
import esCommon from "../locales/es/common.json";

function collectLeafKeys(obj: Record<string, unknown>, prefix = ""): string[] {
  const keys: string[] = [];
  for (const [key, val] of Object.entries(obj)) {
    const path = prefix ? `${prefix}.${key}` : key;
    if (typeof val === "object" && val !== null && !Array.isArray(val)) {
      keys.push(...collectLeafKeys(val as Record<string, unknown>, path));
    } else {
      expect(typeof val).toBe("string");
      expect(String(val).trim().length).toBeGreaterThan(0);
      keys.push(path);
    }
  }
  return keys.sort();
}

describe("i18n Spanish primary / English switchable behavior", () => {
  it("maintains 100% translation key parity between es and en with zero blank strings", () => {
    const esKeys = collectLeafKeys(esCommon as Record<string, unknown>);
    const enKeys = collectLeafKeys(enCommon as Record<string, unknown>);
    expect(esKeys).toEqual(enKeys);
  });

  it("launches in Spanish (es) by default and dynamically switches to English (en)", async () => {
    const getMetaSpy = vi.spyOn(apiClient, "getMeta").mockImplementation(async (lang) => ({
      language: lang ?? "es",
      default_language: "es",
      supported_languages: [
        { code: "es", label: "Español" },
        { code: "en", label: "English" },
      ],
      grind_sizes: [
        {
          value: "medium_fine",
          label: lang === "en" ? "Medium-Fine" : "Media-fina",
        },
      ],
      milk_types: [
        {
          value: "oat",
          label: lang === "en" ? "Oat milk" : "Leche de avena",
        },
      ],
      drink_preparations: [
        {
          label: lang === "en" ? "Cappuccino" : "Capuchino",
          category: "milk",
        },
      ],
      knowledge_levels: [
        {
          level: 0,
          tier: "beginner",
          label: lang === "en" ? "No prior experience" : "Sin experiencia previa",
        },
      ],
      group_roles: [
        {
          value: "owner",
          label: lang === "en" ? "Owner" : "Propietario",
          description: "Full control",
        },
      ],
      coffee_roles: [
        {
          value: "coffee_taster",
          label: lang === "en" ? "Coffee Taster" : "Catador",
          description: "Logs tastings",
        },
      ],
    }));

    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <AppProvider>
          <LoginPage />
        </AppProvider>
      </MemoryRouter>,
    );

    expect(i18n.language).toBe("es");
    expect(document.documentElement.lang).toBe("es");
    expect(screen.getByText("Bienvenido al Club de Café")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Continuar con Google/i })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "EN" }));

    await waitFor(() => {
      expect(screen.getByText("Welcome to the Coffee Club")).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /Continue with Google/i })).toBeInTheDocument();
    expect(window.localStorage.getItem(LANGUAGE_STORAGE_KEY)).toBe("en");
    expect(document.documentElement.lang).toBe("en");
    expect(getMetaSpy).toHaveBeenCalledWith("en");
  });

  it("formats dates, numbers, and live brew ratios accurately across es and en", () => {
    const esDate = formatDate("2026-12-16", "es");
    const enDate = formatDate("2026-12-16", "en");
    expect(esDate).toContain("16");
    expect(esDate).toContain("2026");
    expect(enDate).toContain("16");
    expect(enDate).toContain("2026");

    expect(formatNumber(15.5, "es")).toBe("15,5");
    expect(formatNumber(15.5, "en")).toBe("15.5");

    expect(computeDoseYieldRatioPreview(15, 240)).toBe("1:16");
    expect(computeDoseYieldRatioPreview("15", "232.5")).toBe("1:15.5");
    expect(computeDoseYieldRatioPreview(0, 240)).toBeNull();
  });
});
