import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ApiClientError, apiClient } from "../../api/client";
import type { CoffeeDetailOut, CoffeeOut } from "../../api/types";
import { AppProvider } from "../../contexts/AppContext";
import * as firebaseLib from "../../lib/firebase";
import { CoffeeDetailPage } from "../../pages/CoffeeDetailPage";
import { BrewFormModal } from "../BrewFormModal";

const SAMPLE_COFFEE: CoffeeOut = {
  id: "coffee-1",
  group_id: "group-1",
  origin: "Huila, Colombia",
  roaster: "Pergamino",
  varietal_or_process: "Pink Bourbon / Lavado",
  roast_date: "2026-12-10",
  bag_image_path: "coffee-bags/bag-1.jpg",
  is_active: true,
  created_by: {
    id: "user-1",
    display_name: "Andrés Flores",
    avatar_url: null,
  },
  created_at: "2026-12-10T10:00:00Z",
  updated_at: "2026-12-10T10:00:00Z",
};

describe("Brewing Rounds form & Coffee Detail flows", () => {
  it("calculates live dose:yield ratio, uploads brew photo via signed URL, and creates a brew round", async () => {
    vi.spyOn(apiClient, "getMeta").mockResolvedValue({
      language: "es",
      default_language: "es",
      supported_languages: [
        { code: "es", label: "Español" },
        { code: "en", label: "English" },
      ],
      grind_sizes: [
        { value: "medium_fine", label: "Media-fina" },
        { value: "fine", label: "Fina" },
      ],
      milk_types: [
        { value: "whole", label: "Leche entera" },
        { value: "oat", label: "Leche de avena" },
      ],
      drink_preparations: [
        { label: "Capuchino", category: "milk" },
        { label: "Latte", category: "milk" },
        { label: "Espresso Tonic", category: "specialty" },
      ],
      knowledge_levels: [],
      group_roles: [],
      coffee_roles: [],
    });

    const signedSpy = vi.spyOn(apiClient, "createSignedUploadUrl").mockResolvedValue({
      signed_url: "https://storage.test/upload/brew-1.jpg?token=t1",
      token: "t1",
      object_path: "brew-1.jpg",
      path: "brew-logs/brew-1.jpg",
    });

    // Isolate the unit test from any real Supabase env vars in frontend/.env
    vi.stubEnv("VITE_SUPABASE_URL", "");
    vi.stubEnv("VITE_SUPABASE_ANON_KEY", "");

    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(null, { status: 200 }));

    const createBrewSpy = vi.spyOn(apiClient, "createBrew").mockResolvedValue({
      id: "brew-99",
      group_id: "group-1",
      coffee_id: "coffee-1",
      brew_date: "2026-12-20",
      method_name: "Hario V60",
      with_milk_or_other: false,
      drink_preparation: null,
      milk_type: null,
      grind_size: "medium_fine",
      dose_grams: 15,
      yield_grams: 232.5,
      dose_yield_ratio: "1:15.5",
      brew_image_path: "brew-logs/brew-1.jpg",
      logged_by: SAMPLE_COFFEE.created_by,
      total_cups: 0,
      tasting_count: 0,
      average_rating: null,
      can_edit: true,
      can_delete: true,
      created_at: "2026-12-20T12:00:00Z",
      updated_at: "2026-12-20T12:00:00Z",
    });

    const onSaved = vi.fn();
    const user = userEvent.setup();

    render(
      <AppProvider>
        <BrewFormModal
          open
          coffees={[SAMPLE_COFFEE]}
          onClose={vi.fn()}
          onSaved={onSaved}
        />
      </AppProvider>,
    );

    // Default 15g / 240g -> 1:16
    expect(screen.getByTestId("live-ratio-preview")).toHaveTextContent("1:16");

    // Update yield to 232.5g -> live preview updates to 1:15.5
    const yieldInput = screen.getByLabelText("Rendimiento (g)");
    await user.clear(yieldInput);
    await user.type(yieldInput, "232.5");
    expect(screen.getByTestId("live-ratio-preview")).toHaveTextContent("1:15.5");

    // Pick quick method chip
    await user.click(screen.getByRole("button", { name: "Hario V60" }));

    // Upload brew setup photo
    const file = new File(["jpeg-bytes"], "v60.jpg", { type: "image/jpeg" });
    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    await user.upload(fileInput, file);

    await waitFor(() => {
      expect(screen.getByTestId("uploaded-path")).toHaveTextContent("brew-logs/brew-1.jpg");
    });
    expect(signedSpy).toHaveBeenCalledWith({
      bucket: "brew-logs",
      filename: "v60.jpg",
      content_type: "image/jpeg",
    });
    expect(fetchSpy).toHaveBeenCalledWith(
      "https://storage.test/upload/brew-1.jpg?token=t1",
      expect.objectContaining({ method: "PUT" }),
    );

    // Submit form
    await user.click(screen.getByRole("button", { name: "Registrar preparación" }));

    await waitFor(() => {
      expect(createBrewSpy).toHaveBeenCalledTimes(1);
    });
    expect(createBrewSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        coffee_id: "coffee-1",
        method_name: "Hario V60",
        grind_size: "medium_fine",
        dose_grams: 15,
        yield_grams: 232.5,
        brew_image_path: "brew-logs/brew-1.jpg",
      }),
    );
    expect(onSaved).toHaveBeenCalledTimes(1);
  });

  it("handles 409 Conflict when deleting a coffee with existing brews and offers 1-click archive", async () => {
    vi.spyOn(firebaseLib, "subscribeToAuthState").mockImplementation((cb) => {
      cb({
        uid: "uid-1",
        email: "andres@example.com",
        displayName: "Andrés Flores",
        photoURL: null,
        emailVerified: true,
      });
      return () => undefined;
    });

    vi.spyOn(apiClient, "getMeta").mockResolvedValue({
      language: "es",
      default_language: "es",
      supported_languages: [
        { code: "es", label: "Español" },
        { code: "en", label: "English" },
      ],
      grind_sizes: [{ value: "medium_fine", label: "Media-fina" }],
      milk_types: [{ value: "oat", label: "Leche de avena" }],
      drink_preparations: [{ label: "Capuchino", category: "milk" }],
      knowledge_levels: [],
      group_roles: [],
      coffee_roles: [],
    });

    const sampleGroup = {
      id: "group-1",
      name: "Club de Café",
      slug: "default-coffee-club",
      description: "",
      is_active: true,
    };
    const sampleMembership = {
      group_id: "group-1",
      group: sampleGroup,
      group_role: "member" as const,
      coffee_roles: ["coffee_dealer" as const, "coffee_brewer" as const, "coffee_taster" as const],
      member_count: 1,
      joined_at: "2026-12-01T00:00:00Z",
    };

    vi.spyOn(apiClient, "getMe").mockResolvedValue({
      id: "user-1",
      firebase_uid: "uid-1",
      email: "andres@example.com",
      display_name: "Andrés Flores",
      avatar_url: null,
      preferred_language: "es",
      knowledge_level: 2,
      is_platform_admin: false,
      active_group: sampleGroup,
      active_membership: sampleMembership,
      memberships: [sampleMembership],
      pending_invites_count: 0,
      created_at: "2026-12-01T00:00:00Z",
      updated_at: "2026-12-01T00:00:00Z",
    });

    const detailPayload: CoffeeDetailOut = {
      ...SAMPLE_COFFEE,
      brew_count: 1,
      can_edit: true,
      can_delete: false,
      filters: {
        applied: {
          search: null,
          method_name: null,
          grind_size: null,
          from_date: null,
          to_date: null,
        },
        available_methods: ["Hario V60"],
        available_grind_sizes: ["medium_fine"],
        date_range: { min_date: "2026-12-16", max_date: "2026-12-16" },
      },
      participated_brews: [
        {
          id: "brew-1",
          group_id: "group-1",
          coffee_id: "coffee-1",
          brew_date: "2026-12-16",
          method_name: "Hario V60",
          with_milk_or_other: false,
          drink_preparation: null,
          milk_type: null,
          grind_size: "medium_fine",
          dose_grams: 15,
          yield_grams: 240,
          dose_yield_ratio: "1:16",
          brew_image_path: null,
          logged_by: SAMPLE_COFFEE.created_by,
          total_cups: 2,
          tasting_count: 1,
          average_rating: 4.5,
          can_edit: true,
          can_delete: true,
          created_at: "2026-12-16T10:00:00Z",
          updated_at: "2026-12-16T10:00:00Z",
        },
      ],
    };

    vi.spyOn(apiClient, "getCoffeeDetail").mockResolvedValue(detailPayload);
    vi.spyOn(apiClient, "listCoffees").mockResolvedValue([SAMPLE_COFFEE]);
    vi.spyOn(window, "confirm").mockReturnValue(true);
    vi.spyOn(apiClient, "deleteCoffee").mockRejectedValue(
      new ApiClientError(
        409,
        "No se puede eliminar un café con rondas de preparación existentes; archívalo estableciendo is_active=false",
      ),
    );
    const updateCoffeeSpy = vi
      .spyOn(apiClient, "updateCoffee")
      .mockResolvedValue({ ...SAMPLE_COFFEE, is_active: false });

    const user = userEvent.setup();

    render(
      <MemoryRouter initialEntries={["/coffees/coffee-1"]}>
        <AppProvider>
          <Routes>
            <Route path="/coffees/:coffeeId" element={<CoffeeDetailPage />} />
          </Routes>
        </AppProvider>
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("Huila, Colombia")).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: "Eliminar café" }));

    await waitFor(() => {
      expect(
        screen.getByText(/No se puede eliminar un café con rondas de preparación existentes/i),
      ).toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: "Archivar en su lugar" }));
    expect(updateCoffeeSpy).toHaveBeenCalledWith("coffee-1", { is_active: false });
  });

  it("toggles 'Con leche u otros' to pre-fill espresso defaults, choose drink & milk, and reset when toggled off", async () => {
    vi.spyOn(apiClient, "getMeta").mockResolvedValue({
      language: "es",
      default_language: "es",
      supported_languages: [
        { code: "es", label: "Español" },
        { code: "en", label: "English" },
      ],
      grind_sizes: [
        { value: "medium_fine", label: "Media-fina" },
        { value: "fine", label: "Fina" },
      ],
      milk_types: [
        { value: "whole", label: "Leche entera" },
        { value: "oat", label: "Leche de avena" },
      ],
      drink_preparations: [
        { label: "Capuchino", category: "milk" },
        { label: "Latte", category: "milk" },
        { label: "Espresso Tonic", category: "specialty" },
      ],
      knowledge_levels: [],
      group_roles: [],
      coffee_roles: [],
    });

    const createBrewSpy = vi.spyOn(apiClient, "createBrew").mockResolvedValue({
      id: "brew-milk-1",
      group_id: "group-1",
      coffee_id: "coffee-1",
      brew_date: "2026-12-20",
      method_name: "Espresso",
      with_milk_or_other: true,
      drink_preparation: "Capuchino",
      milk_type: "oat",
      grind_size: "fine",
      dose_grams: 18,
      yield_grams: 36,
      dose_yield_ratio: "1:2",
      brew_image_path: null,
      logged_by: SAMPLE_COFFEE.created_by,
      total_cups: 0,
      tasting_count: 0,
      average_rating: null,
      can_edit: true,
      can_delete: true,
      created_at: "2026-12-20T12:00:00Z",
      updated_at: "2026-12-20T12:00:00Z",
    });

    const user = userEvent.setup();

    render(
      <AppProvider>
        <BrewFormModal open coffees={[SAMPLE_COFFEE]} onClose={vi.fn()} onSaved={vi.fn()} />
      </AppProvider>,
    );

    const toggle = screen.getByRole("switch", { name: "Con leche u otros" });
    expect(toggle).toHaveAttribute("aria-checked", "false");

    // Toggle ON -> pre-fills Espresso 18g -> 36g (1:2) and shows drink/milk options
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-checked", "true");
    expect(screen.getByTestId("live-ratio-preview")).toHaveTextContent("1:2");
    expect(screen.getByLabelText("Método base de extracción")).toHaveValue("Espresso");

    // Toggle OFF -> restores filter defaults and hides drink/milk controls
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-checked", "false");
    expect(screen.getByTestId("live-ratio-preview")).toHaveTextContent("1:16");
    expect(screen.queryByLabelText("Preparación / Bebida")).not.toBeInTheDocument();

    // Toggle ON again, pick Capuchino + Leche de avena, and submit
    await user.click(toggle);
    await user.click(screen.getByRole("button", { name: "Capuchino" }));
    await user.selectOptions(screen.getByLabelText(/Tipo de leche/i), "oat");
    await user.click(screen.getByRole("button", { name: "Registrar preparación" }));

    await waitFor(() => {
      expect(createBrewSpy).toHaveBeenCalledTimes(1);
    });
    expect(createBrewSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        coffee_id: "coffee-1",
        method_name: "Espresso",
        with_milk_or_other: true,
        drink_preparation: "Capuchino",
        milk_type: "oat",
        grind_size: "fine",
        dose_grams: 18,
        yield_grams: 36,
      }),
    );
  });
});
