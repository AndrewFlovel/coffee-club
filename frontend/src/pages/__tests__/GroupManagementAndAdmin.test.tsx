import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiClient } from "../../api/client";
import type { ApiMetaOut, MyGroupMembershipOut, UserProfileOut } from "../../api/types";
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
  grind_sizes: [],
  milk_types: [],
  drink_preparations: [],
  knowledge_levels: [],
  group_roles: [
    { value: "owner", label: "Propietario", description: "Control total" },
    { value: "admin", label: "Administrador", description: "Modera" },
    { value: "member", label: "Miembro", description: "Lectura" },
  ],
  coffee_roles: [
    { value: "coffee_dealer", label: "Proveedor de Café", description: "Cafés" },
    { value: "coffee_brewer", label: "Preparador / Barista", description: "Preparaciones" },
    { value: "coffee_taster", label: "Catador", description: "Catas" },
  ],
};

const GROUP_A = {
  id: "grp-a",
  name: "Club Norte",
  slug: "club-norte",
  description: "Grupo norte",
  is_active: true,
};

const GROUP_B = {
  id: "grp-b",
  name: "Club Sur",
  slug: "club-sur",
  description: "Grupo sur",
  is_active: true,
};

const MEM_A: MyGroupMembershipOut = {
  group_id: "grp-a",
  group: GROUP_A,
  group_role: "owner",
  coffee_roles: ["coffee_dealer", "coffee_brewer", "coffee_taster"],
  member_count: 2,
  joined_at: "2026-12-01T00:00:00Z",
};

const MEM_B: MyGroupMembershipOut = {
  group_id: "grp-b",
  group: GROUP_B,
  group_role: "member",
  coffee_roles: ["coffee_taster"],
  member_count: 4,
  joined_at: "2026-12-02T00:00:00Z",
};

const OWNER_PA_PROFILE: UserProfileOut = {
  id: "u-owner",
  firebase_uid: "uid-owner",
  email: "owner@example.com",
  display_name: "Ana Owner",
  avatar_url: null,
  preferred_language: "es",
  knowledge_level: 4,
  is_platform_admin: true,
  active_group: GROUP_A,
  active_membership: MEM_A,
  memberships: [MEM_A, MEM_B],
  pending_invites_count: 0,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

describe("GroupSwitcher, GroupManagementPage & PlatformAdminGroupsPage (Phase 17)", () => {
  beforeEach(() => {
    vi.spyOn(apiClient, "getMeta").mockResolvedValue(META_ES);
    vi.spyOn(firebaseLib, "subscribeToAuthState").mockImplementation((cb) => {
      cb({
        uid: "uid-owner",
        email: "owner@example.com",
        displayName: "Ana Owner",
        photoURL: null,
        emailVerified: true,
      });
      return () => undefined;
    });
  });

  it("switches active group from GroupSwitcher and persists via PATCH /me", async () => {
    vi.spyOn(apiClient, "getMe").mockResolvedValue(OWNER_PA_PROFILE);
    vi.spyOn(apiClient, "listCoffees").mockResolvedValue([]);
    const updateMeSpy = vi.spyOn(apiClient, "updateMe").mockResolvedValue({
      ...OWNER_PA_PROFILE,
      active_group: GROUP_B,
      active_membership: MEM_B,
    });

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/coffees"]}>
        <AppProvider>
          <App />
        </AppProvider>
      </MemoryRouter>,
    );

    const switcherBtn = await screen.findByTestId("group-switcher-button");
    await user.click(switcherBtn);
    await user.click(await screen.findByRole("menuitem", { name: /Club Sur/i }));

    await waitFor(() => {
      expect(updateMeSpy).toHaveBeenCalledWith({ active_group_id: "grp-b" });
    });
  });

  it("toggles coffee roles and creates zero-SMTP email invite in GroupManagementPage", async () => {
    vi.spyOn(apiClient, "getMe").mockResolvedValue(OWNER_PA_PROFILE);
    vi.spyOn(apiClient, "listGroupMembers").mockResolvedValue([
      {
        id: "mem-1",
        group_id: "grp-a",
        user: { id: "u-mem", display_name: "Luis Member", avatar_url: null },
        email: "luis@example.com",
        group_role: "member",
        coffee_roles: ["coffee_taster"],
        invited_by: null,
        joined_at: "2026-12-03T00:00:00Z",
        updated_at: "2026-12-03T00:00:00Z",
      },
    ]);
    const updateMemberSpy = vi.spyOn(apiClient, "updateGroupMember").mockResolvedValue({
      id: "mem-1",
      group_id: "grp-a",
      user: { id: "u-mem", display_name: "Luis Member", avatar_url: null },
      email: "luis@example.com",
      group_role: "member",
      coffee_roles: ["coffee_dealer", "coffee_taster"],
      invited_by: null,
      joined_at: "2026-12-03T00:00:00Z",
      updated_at: "2026-12-03T00:00:00Z",
    });
    vi.spyOn(apiClient, "listGroupInvites").mockResolvedValue([]);
    const createInviteSpy = vi.spyOn(apiClient, "createGroupInvite").mockResolvedValue({
      id: "inv-new",
      group_id: "grp-a",
      code: "K7M2-P9QA-4R8X",
      join_path: "/join/K7M2-P9QA-4R8X",
      invite_type: "email",
      invited_email: "guest@example.com",
      assigned_group_role: "admin",
      assigned_coffee_roles: ["coffee_taster"],
      max_uses: 1,
      use_count: 0,
      status: "active",
      expires_at: "2027-01-02T00:00:00Z",
      revoked_at: null,
      declined_at: null,
      created_by: null,
      created_at: "2026-12-26T00:00:00Z",
    });

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/group"]}>
        <AppProvider>
          <App />
        </AppProvider>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Luis Member")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Proveedor de Café" }));

    await waitFor(() => {
      expect(updateMemberSpy).toHaveBeenCalledWith("grp-a", "u-mem", {
        coffee_roles: ["coffee_dealer", "coffee_taster"],
      });
    });

    await user.click(screen.getByRole("button", { name: "Invitaciones" }));
    await user.click(await screen.findByRole("button", { name: "Correo específico" }));
    expect(screen.getByText(/No enviamos correos automáticamente/i)).toBeInTheDocument();

    await user.type(screen.getByLabelText("Correo del invitado"), "guest@example.com");
    await user.selectOptions(screen.getByLabelText("Rol de gobierno asignado"), "admin");
    await user.click(screen.getByRole("button", { name: "Generar invitación" }));

    await waitFor(() => {
      expect(createInviteSpy).toHaveBeenCalledWith(
        "grp-a",
        expect.objectContaining({
          invite_type: "email",
          invited_email: "guest@example.com",
          assigned_group_role: "admin",
          max_uses: 1,
        }),
      );
    });
    expect(await screen.findByText("K7M2-P9QA-4R8X")).toBeInTheDocument();
  });

  it("allows Platform Admin to list and create groups in PlatformAdminGroupsPage", async () => {
    vi.spyOn(apiClient, "getMe").mockResolvedValue(OWNER_PA_PROFILE);
    vi.spyOn(apiClient, "adminListGroups").mockResolvedValue([
      {
        ...GROUP_A,
        member_count: 2,
        owner_count: 1,
        created_by: null,
        created_at: "2026-12-01T00:00:00Z",
        updated_at: "2026-12-01T00:00:00Z",
      },
    ]);
    const createGroupSpy = vi.spyOn(apiClient, "createGroup").mockResolvedValue({
      id: "grp-new",
      name: "Espresso Club",
      slug: "espresso-club",
      description: "",
      is_active: true,
      member_count: 1,
      owner_count: 1,
      created_by: null,
      my_membership: null,
      created_at: "2026-12-26T00:00:00Z",
      updated_at: "2026-12-26T00:00:00Z",
    });

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/admin/groups"]}>
        <AppProvider>
          <App />
        </AppProvider>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Administración de Grupos")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Crear grupo" }));
    await user.type(screen.getByLabelText("Nombre del grupo"), "Espresso Club");
    await user.click(screen.getByRole("dialog").querySelector('button[type="submit"]')!);

    await waitFor(() => {
      expect(createGroupSpy).toHaveBeenCalledWith(
        expect.objectContaining({
          name: "Espresso Club",
          initial_owner_coffee_roles: ["coffee_dealer", "coffee_brewer", "coffee_taster"],
        }),
      );
    });
  });
});
