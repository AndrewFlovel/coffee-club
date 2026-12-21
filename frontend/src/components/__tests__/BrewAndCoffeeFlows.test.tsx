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
      knowledge_levels: [],
    });

    const signedSpy = vi.spyOn(apiClient, "createSignedUploadUrl").mockResolvedValue({
      signed_url: "https://storage.test/upload/brew-1.jpg?token=t1",
      token: "t1",
      object_path: "brew-1.jpg",
      path: "brew-logs/brew-1.jpg",
    });

    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(null, { status: 200 }));

    const createBrewSpy = vi.spyOn(apiClient, "createBrew").mockResolvedValue({
      id: "brew-99",
      group_id: "group-1",
      coffee_id: "coffee-1",
      brew_date: "2026-12-20",
      method_name: "Hario V60",
      grind_size: "medium_fine",
      dose_grams: 15,
      yield_grams: 232.5,
      dose_yield_ratio: "1:15.5",
      brew_image_path: "brew-logs/brew-1.jpg",
      logged_by: SAMPLE_COFFEE.created_by,
      total_cups: 0,
      tasting_count: 0,
      average_rating: null,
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
      knowledge_levels: [],
    });

    vi.spyOn(apiClient, "getMe").mockResolvedValue({
      id: "user-1",
      firebase_uid: "uid-1",
      email: "andres@example.com",
      display_name: "Andrés Flores",
      avatar_url: null,
      preferred_language: "es",
      knowledge_level: 2,
      default_group: {
        id: "group-1",
        name: "Club de Café",
        slug: "default-coffee-club",
      },
      created_at: "2026-12-01T00:00:00Z",
      updated_at: "2026-12-01T00:00:00Z",
    });

    const detailPayload: CoffeeDetailOut = {
      ...SAMPLE_COFFEE,
      brew_count: 1,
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
          grind_size: "medium_fine",
          dose_grams: 15,
          yield_grams: 240,
          dose_yield_ratio: "1:16",
          brew_image_path: null,
          logged_by: SAMPLE_COFFEE.created_by,
          total_cups: 2,
          tasting_count: 1,
          average_rating: 4.5,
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
});
