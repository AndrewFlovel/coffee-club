import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import type { ApiMetaOut, BrewRoundDetailOut, UserProfileOut } from "../../api/types";
import { App } from "../../App";
import { AppProvider } from "../../contexts/AppContext";
import * as firebaseLib from "../../lib/firebase";

const META_ES: ApiMetaOut = {
  language: "es",
  default_language: "es",
  supported_languages: [
    { code: "es", label: "Español" },
    { code: "en", label: "English" },
  ],
  grind_sizes: [{ value: "medium_fine", label: "Media-fina" }],
  milk_types: [],
  drink_preparations: [],
  knowledge_levels: [],
  group_roles: [
    { value: "owner", label: "Propietario", description: "" },
    { value: "admin", label: "Administrador", description: "" },
    { value: "member", label: "Miembro", description: "" },
  ],
  coffee_roles: [
    { value: "coffee_dealer", label: "Proveedor de Café", description: "" },
    { value: "coffee_brewer", label: "Preparador / Barista", description: "" },
    { value: "coffee_taster", label: "Catador", description: "" },
  ],
};

const SAMPLE_BREW: BrewRoundDetailOut = {
  id: "brew-1",
  group_id: "grp-1",
  coffee_id: "coffee-1",
  brew_date: "2026-12-20",
  method_name: "V60",
  with_milk_or_other: false,
  drink_preparation: null,
  milk_type: null,
  grind_size: "medium_fine",
  dose_grams: 15,
  yield_grams: 240,
  dose_yield_ratio: "1:16",
  brew_image_path: null,
  logged_by: { id: "u-other", display_name: "Other Brewer", avatar_url: null },
  total_cups: 1,
  tasting_count: 1,
  average_rating: 4,
  can_edit: true,
  can_delete: true,
  tastings: [
    {
      id: "tasting-other",
      group_id: "grp-1",
      brew_round_id: "brew-1",
      taster: { id: "u-other", display_name: "Other Taster", avatar_url: null },
      cup_count: 1,
      rating: 4,
      flavor_notes: ["cacao"],
      comments: "Buena taza",
      created_at: "2026-12-20T12:00:00Z",
      updated_at: "2026-12-20T12:00:00Z",
    },
  ],
  created_at: "2026-12-20T10:00:00Z",
  updated_at: "2026-12-20T10:00:00Z",
};

describe("Role-gated domain views, moderation & archived banner (Phase 17)", () => {
  beforeEach(() => {
    vi.spyOn(apiClient, "getMeta").mockResolvedValue(META_ES);
    vi.spyOn(firebaseLib, "subscribeToAuthState").mockImplementation((cb) => {
      cb({
        uid: "uid-user",
        email: "user@example.com",
        displayName: "Test User",
        photoURL: null,
        emailVerified: true,
      });
      return () => undefined;
    });
  });

  it("shows read-only archived banner and disables creation buttons when group is archived", async () => {
    const archivedGroup = {
      id: "grp-arch",
      name: "Archived Club",
      slug: "archived-club",
      description: "",
      is_active: false,
    };
    const profile: UserProfileOut = {
      id: "u-1",
      firebase_uid: "uid-user",
      email: "user@example.com",
      display_name: "Test User",
      avatar_url: null,
      preferred_language: "es",
      knowledge_level: 2,
      is_platform_admin: false,
      active_group: archivedGroup,
      active_membership: {
        group_id: "grp-arch",
        group: archivedGroup,
        group_role: "owner",
        coffee_roles: ["coffee_dealer", "coffee_brewer", "coffee_taster"],
        member_count: 1,
        joined_at: "2026-12-01T00:00:00Z",
      },
      memberships: [
        {
          group_id: "grp-arch",
          group: archivedGroup,
          group_role: "owner",
          coffee_roles: ["coffee_dealer", "coffee_brewer", "coffee_taster"],
          member_count: 1,
          joined_at: "2026-12-01T00:00:00Z",
        },
      ],
      pending_invites_count: 0,
      created_at: "2026-12-01T00:00:00Z",
      updated_at: "2026-12-01T00:00:00Z",
    };

    vi.spyOn(apiClient, "getMe").mockResolvedValue(profile);
    vi.spyOn(apiClient, "listCoffees").mockResolvedValue([]);

    render(
      <MemoryRouter initialEntries={["/coffees"]}>
        <AppProvider>
          <App />
        </AppProvider>
      </MemoryRouter>,
    );

    expect(await screen.findByTestId("archived-group-banner")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Nuevo café" })).toBeDisabled();
  });

  it("hides tasting panel without coffee_taster and allows Admin moderation delete on BrewDetailPage", async () => {
    const activeGroup = {
      id: "grp-1",
      name: "Active Club",
      slug: "active-club",
      description: "",
      is_active: true,
    };
    const adminNoCoffeeRoles: UserProfileOut = {
      id: "u-admin",
      firebase_uid: "uid-user",
      email: "admin@example.com",
      display_name: "Admin Mod",
      avatar_url: null,
      preferred_language: "es",
      knowledge_level: 3,
      is_platform_admin: false,
      active_group: activeGroup,
      active_membership: {
        group_id: "grp-1",
        group: activeGroup,
        group_role: "admin",
        coffee_roles: [],
        member_count: 2,
        joined_at: "2026-12-01T00:00:00Z",
      },
      memberships: [
        {
          group_id: "grp-1",
          group: activeGroup,
          group_role: "admin",
          coffee_roles: [],
          member_count: 2,
          joined_at: "2026-12-01T00:00:00Z",
        },
      ],
      pending_invites_count: 0,
      created_at: "2026-12-01T00:00:00Z",
      updated_at: "2026-12-01T00:00:00Z",
    };

    vi.spyOn(apiClient, "getMe").mockResolvedValue(adminNoCoffeeRoles);
    vi.spyOn(apiClient, "getBrewDetail").mockResolvedValue(SAMPLE_BREW);
    vi.spyOn(apiClient, "listCoffees").mockResolvedValue([]);
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const moderateSpy = vi
      .spyOn(apiClient, "moderateDeleteTasting")
      .mockResolvedValue(undefined);

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/brews/brew-1"]}>
        <AppProvider>
          <App />
        </AppProvider>
      </MemoryRouter>,
    );

    expect(
      await screen.findByText(/Necesitas el rol Catador en este grupo/i),
    ).toBeInTheDocument();

    const modBtn = screen.getByRole("button", { name: "Eliminar cata" });
    await user.click(modBtn);

    await waitFor(() => {
      expect(moderateSpy).toHaveBeenCalledWith("brew-1", "tasting-other");
    });
  });

  it("renders My Groups & Roles section on ProfilePage", async () => {
    const activeGroup = {
      id: "grp-1",
      name: "Active Club",
      slug: "active-club",
      description: "",
      is_active: true,
    };
    const profile: UserProfileOut = {
      id: "u-1",
      firebase_uid: "uid-user",
      email: "user@example.com",
      display_name: "Test User",
      avatar_url: null,
      preferred_language: "es",
      knowledge_level: 2,
      is_platform_admin: false,
      active_group: activeGroup,
      active_membership: {
        group_id: "grp-1",
        group: activeGroup,
        group_role: "member",
        coffee_roles: ["coffee_dealer", "coffee_taster"],
        member_count: 2,
        joined_at: "2026-12-01T00:00:00Z",
      },
      memberships: [
        {
          group_id: "grp-1",
          group: activeGroup,
          group_role: "member",
          coffee_roles: ["coffee_dealer", "coffee_taster"],
          member_count: 2,
          joined_at: "2026-12-01T00:00:00Z",
        },
      ],
      pending_invites_count: 0,
      created_at: "2026-12-01T00:00:00Z",
      updated_at: "2026-12-01T00:00:00Z",
    };

    vi.spyOn(apiClient, "getMe").mockResolvedValue(profile);

    render(
      <MemoryRouter initialEntries={["/profile"]}>
        <AppProvider>
          <App />
        </AppProvider>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Mis grupos y roles")).toBeInTheDocument();
    expect(screen.getByText("Proveedor de Café")).toBeInTheDocument();
    expect(screen.getByText("Catador")).toBeInTheDocument();
  });
});
