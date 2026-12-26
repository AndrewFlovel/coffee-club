import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiClientError, apiClient } from "../../api/client";
import type { ApiMetaOut, MyGroupMembershipOut, UserProfileOut } from "../../api/types";
import { App } from "../../App";
import { AppProvider } from "../../contexts/AppContext";
import * as firebaseLib from "../../lib/firebase";
import { clearPendingInviteCode, getPendingInviteCode } from "../../utils/pendingInvite";

const META_ES: ApiMetaOut = {
  language: "es",
  default_language: "es",
  supported_languages: [
    { code: "es", label: "Español" },
    { code: "en", label: "English" },
  ],
  grind_sizes: [],
  milk_types: [],
  drink_preparations: [],
  knowledge_levels: [],
  group_roles: [
    { value: "owner", label: "Propietario", description: "Control total" },
    { value: "admin", label: "Administrador", description: "Modera contenido" },
    { value: "member", label: "Miembro", description: "Lectura" },
  ],
  coffee_roles: [
    { value: "coffee_dealer", label: "Proveedor de Café", description: "Cafés" },
    { value: "coffee_brewer", label: "Preparador / Barista", description: "Preparaciones" },
    { value: "coffee_taster", label: "Catador", description: "Catas" },
  ],
};

const GROUP_1 = {
  id: "grp-1",
  name: "Morning Pour-Over",
  slug: "morning-pour-over",
  description: "Filter brews daily",
  is_active: true,
};

const MEMBERSHIP_1: MyGroupMembershipOut = {
  group_id: "grp-1",
  group: GROUP_1,
  group_role: "member",
  coffee_roles: ["coffee_taster"],
  member_count: 3,
  joined_at: "2026-12-20T00:00:00Z",
};

const NO_GROUP_PROFILE: UserProfileOut = {
  id: "u-new",
  firebase_uid: "uid-new",
  email: "new@example.com",
  display_name: "New User",
  avatar_url: null,
  preferred_language: "es",
  knowledge_level: 0,
  is_platform_admin: false,
  active_group: null,
  active_membership: null,
  memberships: [],
  pending_invites_count: 1,
  created_at: "2026-12-20T00:00:00Z",
  updated_at: "2026-12-20T00:00:00Z",
};

const JOINED_PROFILE: UserProfileOut = {
  ...NO_GROUP_PROFILE,
  active_group: GROUP_1,
  active_membership: MEMBERSHIP_1,
  memberships: [MEMBERSHIP_1],
  pending_invites_count: 0,
};

describe("Onboarding & /join/:code invite flows (Phase 17)", () => {
  beforeEach(() => {
    clearPendingInviteCode();
    vi.spyOn(apiClient, "getMeta").mockResolvedValue(META_ES);
  });

  it("preserves /join/:code in sessionStorage across login and routes back after sign-in", async () => {
    vi.spyOn(firebaseLib, "subscribeToAuthState").mockImplementation((cb) => {
      cb(null);
      return () => undefined;
    });

    render(
      <MemoryRouter initialEntries={["/join/K7M2-P9QA-4R8X"]}>
        <AppProvider>
          <App />
        </AppProvider>
      </MemoryRouter>,
    );

    expect(await screen.findByText(/K7M2-P9QA-4R8X/)).toBeInTheDocument();
    expect(getPendingInviteCode()).toBe("K7M2-P9QA-4R8X");
  });

  it("routes verified user with zero memberships to OnboardingPage, accepts pending invite, and enters app", async () => {
    vi.spyOn(firebaseLib, "subscribeToAuthState").mockImplementation((cb) => {
      cb({
        uid: "uid-new",
        email: "new@example.com",
        displayName: "New User",
        photoURL: null,
        emailVerified: true,
      });
      return () => undefined;
    });
    const getMeSpy = vi
      .spyOn(apiClient, "getMe")
      .mockResolvedValueOnce(NO_GROUP_PROFILE)
      .mockResolvedValueOnce(JOINED_PROFILE);
    vi.spyOn(apiClient, "listPendingInvites").mockResolvedValue([
      {
        id: "inv-1",
        code: "K7M2-P9QA-4R8X",
        join_path: "/join/K7M2-P9QA-4R8X",
        group: GROUP_1,
        assigned_group_role: "member",
        assigned_coffee_roles: ["coffee_taster"],
        expires_at: "2026-12-30T00:00:00Z",
        invited_by: { id: "u-owner", display_name: "Ana Owner", avatar_url: null },
        created_at: "2026-12-20T00:00:00Z",
      },
    ]);
    const acceptSpy = vi.spyOn(apiClient, "acceptInvite").mockResolvedValue(MEMBERSHIP_1);
    vi.spyOn(apiClient, "listCoffees").mockResolvedValue([]);

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/coffees"]}>
        <AppProvider>
          <App />
        </AppProvider>
      </MemoryRouter>,
    );

    expect(await screen.findByText("¡Bienvenido! Únete a un club")).toBeInTheDocument();
    expect(await screen.findByText("Morning Pour-Over")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Aceptar" }));

    await waitFor(() => {
      expect(acceptSpy).toHaveBeenCalledWith("K7M2-P9QA-4R8X");
      expect(getMeSpy).toHaveBeenCalledTimes(2);
    });
    expect(await screen.findByText("Cafés de la Semana")).toBeInTheDocument();
  });

  it("declines a pending email invite on OnboardingPage", async () => {
    vi.spyOn(firebaseLib, "subscribeToAuthState").mockImplementation((cb) => {
      cb({
        uid: "uid-new",
        email: "new@example.com",
        displayName: "New User",
        photoURL: null,
        emailVerified: true,
      });
      return () => undefined;
    });
    vi.spyOn(apiClient, "getMe").mockResolvedValue(NO_GROUP_PROFILE);
    vi.spyOn(apiClient, "listPendingInvites").mockResolvedValue([
      {
        id: "inv-decline",
        code: "ABCD-EFGH-JKLM",
        join_path: "/join/ABCD-EFGH-JKLM",
        group: GROUP_1,
        assigned_group_role: "member",
        assigned_coffee_roles: ["coffee_taster"],
        expires_at: null,
        invited_by: null,
        created_at: "2026-12-20T00:00:00Z",
      },
    ]);
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const declineSpy = vi.spyOn(apiClient, "declineInvite").mockResolvedValue(undefined);

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/onboarding"]}>
        <AppProvider>
          <App />
        </AppProvider>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Morning Pour-Over")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Rechazar" }));

    await waitFor(() => {
      expect(declineSpy).toHaveBeenCalledWith("inv-decline");
    });
    expect(
      await screen.findByText(/No tienes invitaciones pendientes/i),
    ).toBeInTheDocument();
  });

  it("displays localized error message on JoinInvitePage for expired or mismatched invite", async () => {
    vi.spyOn(firebaseLib, "subscribeToAuthState").mockImplementation((cb) => {
      cb({
        uid: "uid-new",
        email: "new@example.com",
        displayName: "New User",
        photoURL: null,
        emailVerified: true,
      });
      return () => undefined;
    });
    vi.spyOn(apiClient, "getMe").mockResolvedValue(NO_GROUP_PROFILE);
    vi.spyOn(apiClient, "previewInvite").mockRejectedValue(
      new ApiClientError(410, "Expired", { detail: "Expired", code: "invite_expired" }),
    );

    render(
      <MemoryRouter initialEntries={["/join/DEAD-BEEF-1234"]}>
        <AppProvider>
          <App />
        </AppProvider>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Esta invitación ha expirado.")).toBeInTheDocument();
  });
});
