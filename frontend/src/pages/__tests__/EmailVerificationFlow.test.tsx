import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ApiClientError, apiClient } from "../../api/client";
import type { UserProfileOut } from "../../api/types";
import { App } from "../../App";
import { AppProvider } from "../../contexts/AppContext";
import * as firebaseLib from "../../lib/firebase";

const SAMPLE_META = {
  language: "es" as const,
  default_language: "es" as const,
  supported_languages: [
    { code: "es" as const, label: "Español" },
    { code: "en" as const, label: "English" },
  ],
  grind_sizes: [{ value: "medium_fine", label: "Media-fina" }],
  milk_types: [{ value: "oat", label: "Leche de avena" }],
  drink_preparations: [{ label: "Capuchino", category: "milk" as const }],
  knowledge_levels: [],
  group_roles: [
    { value: "owner", label: "Propietario", description: "Control total" },
    { value: "admin", label: "Administrador", description: "Modera contenido" },
    { value: "member", label: "Miembro", description: "Lectura y roles de café" },
  ],
  coffee_roles: [
    { value: "coffee_dealer", label: "Proveedor de Café", description: "Cafés" },
    { value: "coffee_brewer", label: "Preparador / Barista", description: "Preparaciones" },
    { value: "coffee_taster", label: "Catador", description: "Catas" },
  ],
};

const SAMPLE_GROUP = {
  id: "group-1",
  name: "Club de Café",
  slug: "default-coffee-club",
  description: "",
  is_active: true,
};

const SAMPLE_MEMBERSHIP = {
  group_id: "group-1",
  group: SAMPLE_GROUP,
  group_role: "member" as const,
  coffee_roles: ["coffee_dealer" as const, "coffee_brewer" as const, "coffee_taster" as const],
  member_count: 1,
  joined_at: "2026-12-01T00:00:00Z",
};

const SAMPLE_PROFILE: UserProfileOut = {
  id: "user-1",
  firebase_uid: "uid-1",
  email: "andres@example.com",
  display_name: "Andrés Flores",
  avatar_url: null,
  preferred_language: "es",
  knowledge_level: 2,
  is_platform_admin: false,
  active_group: SAMPLE_GROUP,
  active_membership: SAMPLE_MEMBERSHIP,
  memberships: [SAMPLE_MEMBERSHIP],
  pending_invites_count: 0,
  created_at: "2026-12-01T00:00:00Z",
  updated_at: "2026-12-01T00:00:00Z",
};

function stubDefaultMeta() {
  vi.spyOn(apiClient, "getMeta").mockResolvedValue(SAMPLE_META);
}

describe("Email verification flow (Phase 12)", () => {
  it("routes unverified users to VerifyEmailPage and never calls GET /api/v1/me", async () => {
    stubDefaultMeta();
    const getMeSpy = vi.spyOn(apiClient, "getMe").mockResolvedValue(SAMPLE_PROFILE);
    vi.spyOn(firebaseLib, "subscribeToAuthState").mockImplementation((cb) => {
      cb({
        uid: "uid-unverified",
        email: "pending@example.com",
        displayName: "Pending User",
        photoURL: null,
        emailVerified: false,
      });
      return () => undefined;
    });

    render(
      <MemoryRouter initialEntries={["/coffees"]}>
        <AppProvider>
          <App />
        </AppProvider>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Revisa tu bandeja de entrada")).toBeInTheDocument();
    expect(screen.getByText(/pending@example\.com/i)).toBeInTheDocument();
    expect(getMeSpy).not.toHaveBeenCalled();
  });

  it("reloads verification status: shows stillUnverified when false, then enters app when true", async () => {
    stubDefaultMeta();
    vi.spyOn(apiClient, "listCoffees").mockResolvedValue([]);
    const getMeSpy = vi.spyOn(apiClient, "getMe").mockResolvedValue(SAMPLE_PROFILE);
    vi.spyOn(firebaseLib, "subscribeToAuthState").mockImplementation((cb) => {
      cb({
        uid: "uid-1",
        email: "andres@example.com",
        displayName: "Andrés Flores",
        photoURL: null,
        emailVerified: false,
      });
      return () => undefined;
    });

    const reloadSpy = vi
      .spyOn(firebaseLib, "reloadCurrentUser")
      .mockResolvedValueOnce({
        uid: "uid-1",
        email: "andres@example.com",
        displayName: "Andrés Flores",
        photoURL: null,
        emailVerified: false,
      })
      .mockResolvedValueOnce({
        uid: "uid-1",
        email: "andres@example.com",
        displayName: "Andrés Flores",
        photoURL: null,
        emailVerified: true,
      });

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/verify-email"]}>
        <AppProvider>
          <App />
        </AppProvider>
      </MemoryRouter>,
    );

    const continueBtn = await screen.findByRole("button", { name: "Ya verifiqué mi correo" });
    await user.click(continueBtn);

    expect(reloadSpy).toHaveBeenCalledTimes(1);
    expect(
      await screen.findByText(/Tu correo aún figura como no verificado/i),
    ).toBeInTheDocument();
    expect(getMeSpy).not.toHaveBeenCalled();

    await user.click(continueBtn);

    await waitFor(() => {
      expect(reloadSpy).toHaveBeenCalledTimes(2);
      expect(getMeSpy).toHaveBeenCalledTimes(1);
    });
    expect(await screen.findByText("Cafés de la Semana")).toBeInTheDocument();
  });

  it("resends verification email in active language, enforces 60s cooldown, and handles too-many-requests", async () => {
    vi.useFakeTimers();
    try {
      stubDefaultMeta();
      vi.spyOn(firebaseLib, "subscribeToAuthState").mockImplementation((cb) => {
        cb({
          uid: "uid-1",
          email: "andres@example.com",
          displayName: "Andrés Flores",
          photoURL: null,
          emailVerified: false,
        });
        return () => undefined;
      });
      const resendSpy = vi
        .spyOn(firebaseLib, "resendVerificationEmail")
        .mockResolvedValueOnce(undefined)
        .mockRejectedValueOnce({ code: "auth/too-many-requests" });

      render(
        <MemoryRouter initialEntries={["/verify-email"]}>
          <AppProvider>
            <App />
          </AppProvider>
        </MemoryRouter>,
      );

      const resendBtn = screen.getByRole("button", {
        name: "Reenviar correo de verificación",
      });
      await act(async () => {
        fireEvent.click(resendBtn);
        await Promise.resolve();
      });

      expect(resendSpy).toHaveBeenCalledWith("es");
      expect(
        screen.getByText("Enviamos un nuevo correo de verificación."),
      ).toBeInTheDocument();
      expect(
        screen.getByRole("button", { name: /Reenviar disponible en 60 s/i }),
      ).toBeDisabled();

      // Advance 60 seconds so the button re-enables
      act(() => {
        vi.advanceTimersByTime(60_000);
      });

      const reenabledBtn = screen.getByRole("button", {
        name: "Reenviar correo de verificación",
      });
      expect(reenabledBtn).not.toBeDisabled();

      await act(async () => {
        fireEvent.click(reenabledBtn);
        await Promise.resolve();
      });

      expect(
        screen.getByText(/Demasiados intentos seguidos/i),
      ).toBeInTheDocument();
    } finally {
      vi.useRealTimers();
    }
  });

  it("signs out from VerifyEmailPage", async () => {
    stubDefaultMeta();
    const signOutSpy = vi.spyOn(firebaseLib, "signOutUser").mockResolvedValue(undefined);
    vi.spyOn(firebaseLib, "subscribeToAuthState").mockImplementation((cb) => {
      cb({
        uid: "uid-1",
        email: "andres@example.com",
        displayName: "Andrés Flores",
        photoURL: null,
        emailVerified: false,
      });
      return () => undefined;
    });

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/verify-email"]}>
        <AppProvider>
          <App />
        </AppProvider>
      </MemoryRouter>,
    );

    await user.click(await screen.findByRole("button", { name: "Cerrar sesión" }));
    expect(signOutSpy).toHaveBeenCalledTimes(1);
  });

  it("renders ?verified=1 banner on LoginPage in ES/EN and passes active language to signUpWithEmail", async () => {
    vi.spyOn(apiClient, "getMeta").mockImplementation(async (lang) => ({
      ...SAMPLE_META,
      language: lang ?? "es",
    }));
    vi.spyOn(firebaseLib, "isFirebaseConfigured").mockReturnValue(true);
    vi.spyOn(firebaseLib, "subscribeToAuthState").mockImplementation((cb) => {
      cb(null);
      return () => undefined;
    });
    const signUpSpy = vi.spyOn(firebaseLib, "signUpWithEmail").mockResolvedValue(undefined);

    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/login?verified=1"]}>
        <AppProvider>
          <App />
        </AppProvider>
      </MemoryRouter>,
    );

    expect(
      await screen.findByText(/¡Tu correo fue verificado!/i),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "EN" }));
    expect(
      await screen.findByText(/Your email has been verified!/i),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Create account" }));
    await user.type(screen.getByLabelText(/Email address/i), "new@example.com");
    await user.type(screen.getByLabelText(/Password/i), "secret123");
    await user.click(screen.getByRole("button", { name: "Create my account" }));

    await waitFor(() => {
      expect(signUpSpy).toHaveBeenCalledWith("new@example.com", "secret123", "", "en");
    });
  });

  it("defensively routes to VerifyEmailPage when GET /api/v1/me returns 403 email_not_verified", async () => {
    stubDefaultMeta();
    vi.spyOn(firebaseLib, "subscribeToAuthState").mockImplementation((cb) => {
      cb({
        uid: "uid-stale",
        email: "stale@example.com",
        displayName: "Stale Token User",
        photoURL: null,
        emailVerified: true,
      });
      return () => undefined;
    });
    vi.spyOn(apiClient, "getMe").mockRejectedValue(
      new ApiClientError(
        403,
        "Debes verificar tu correo electrónico antes de continuar.",
        {
          detail: "Debes verificar tu correo electrónico antes de continuar.",
          code: "email_not_verified",
        },
      ),
    );

    render(
      <MemoryRouter initialEntries={["/coffees"]}>
        <AppProvider>
          <App />
        </AppProvider>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Revisa tu bandeja de entrada")).toBeInTheDocument();
  });
});
