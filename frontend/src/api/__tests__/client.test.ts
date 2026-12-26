import { describe, expect, it, vi } from "vitest";

import { getStoragePublicUrl, validateImageFile } from "../../lib/supabase";
import { ApiClientError, createApiClient } from "../client";
import type { Language } from "../types";

describe("Typed API client & Supabase Storage helpers", () => {
  it("propagates Authorization Bearer token and active Accept-Language header", async () => {
    let activeLang: Language = "es";
    const fetchMock = vi.fn<typeof fetch>().mockImplementation(async () => {
      return new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    const client = createApiClient({
      baseUrl: "http://localhost:8080/",
      getLanguage: () => activeLang,
      getIdToken: async () => "firebase-jwt-123",
      fetchImpl: fetchMock,
    });

    await client.listCoffees({ is_active: true });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [firstUrl, firstInit] = fetchMock.mock.calls[0];
    expect(firstUrl).toBe("http://localhost:8080/api/v1/coffees?is_active=true");
    expect(firstInit?.headers).toMatchObject({
      Authorization: "Bearer firebase-jwt-123",
      "Accept-Language": "es",
    });

    activeLang = "en";
    await client.listBrews({ coffee_id: "c-1", with_milk_or_other: true });
    const [secondUrl, secondInit] = fetchMock.mock.calls[1];
    expect(secondUrl).toBe(
      "http://localhost:8080/api/v1/brews?coffee_id=c-1&with_milk_or_other=true",
    );
    expect(secondInit?.headers).toMatchObject({
      Authorization: "Bearer firebase-jwt-123",
      "Accept-Language": "en",
    });
  });

  it("omits untouched non-nullable fields on PATCH /me while allowing avatar_url nulling", async () => {
    const fetchMock = vi.fn<typeof fetch>().mockImplementation(async () => {
      return new Response(JSON.stringify({ id: "u-1" }), { status: 200 });
    });

    const client = createApiClient({
      baseUrl: "http://localhost:8080",
      getLanguage: () => "es",
      getIdToken: async () => "tok",
      fetchImpl: fetchMock,
    });

    await client.updateMe({ knowledge_level: 4, avatar_url: null });
    const [, init] = fetchMock.mock.calls[0];
    expect(JSON.parse(String(init?.body))).toEqual({
      knowledge_level: 4,
      avatar_url: null,
    });
  });

  it("parses localized backend HttpError details into ApiClientError", async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: "Solo quien creó este café puede eliminarlo",
        }),
        { status: 403 },
      ),
    );

    const client = createApiClient({
      baseUrl: "http://localhost:8080",
      getLanguage: () => "es",
      getIdToken: async () => "tok",
      fetchImpl: fetchMock,
    });

    await expect(client.deleteCoffee("coffee-1")).rejects.toEqual(
      expect.objectContaining<Partial<ApiClientError>>({
        status: 403,
        message: "Solo quien creó este café puede eliminarlo",
        code: null,
      }),
    );
  });

  it("extracts machine-readable ErrorOut.code into ApiClientError.code", async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: "Debes verificar tu correo electrónico antes de continuar.",
          code: "email_not_verified",
        }),
        { status: 403 },
      ),
    );

    const client = createApiClient({
      baseUrl: "http://localhost:8080",
      getLanguage: () => "es",
      getIdToken: async () => "tok",
      fetchImpl: fetchMock,
    });

    await expect(client.getMe()).rejects.toEqual(
      expect.objectContaining<Partial<ApiClientError>>({
        status: 403,
        message: "Debes verificar tu correo electrónico antes de continuar.",
        code: "email_not_verified",
      }),
    );
  });

  it("resolves public Supabase Storage object URLs and validates image MIME/size", () => {
    expect(
      getStoragePublicUrl(
        "coffee-bags/550e8400-e29b-41d4.jpg",
        "https://demo-ref.supabase.co/",
      ),
    ).toBe(
      "https://demo-ref.supabase.co/storage/v1/object/public/coffee-bags/550e8400-e29b-41d4.jpg",
    );
    expect(getStoragePublicUrl(null, "https://demo-ref.supabase.co")).toBeNull();
    expect(
      getStoragePublicUrl("https://cdn.example.com/bag.webp", "https://demo-ref.supabase.co"),
    ).toBe("https://cdn.example.com/bag.webp");

    const validWebp = new File(["img"], "brew.webp", { type: "image/webp" });
    const badGif = new File(["gif"], "anim.gif", { type: "image/gif" });
    expect(validateImageFile(validWebp)).toBeNull();
    expect(validateImageFile(badGif)).toBe("invalidType");
  });

  it("attaches X-Group-Id on domain endpoints and omits it on /me, /groups, /invites, and /admin/groups", async () => {
    const fetchMock = vi.fn<typeof fetch>().mockImplementation(async () => {
      return new Response(JSON.stringify([]), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    });

    const client = createApiClient({
      baseUrl: "http://localhost:8080",
      getLanguage: () => "es",
      getIdToken: async () => "tok",
      fetchImpl: fetchMock,
    });
    client.setActiveGroupId("group-42");

    await client.listCoffees();
    await client.getMe();
    await client.listMyGroups();
    await client.listPendingInvites();
    await client.adminListGroups();
    await client.moderateDeleteTasting("brew-1", "tasting-1");

    const calls = fetchMock.mock.calls.map(([url, init]) => ({
      url: String(url),
      method: init?.method,
      headers: (init?.headers ?? {}) as Record<string, string>,
    }));

    expect(calls[0].headers["X-Group-Id"]).toBe("group-42");
    expect(calls[1].headers["X-Group-Id"]).toBeUndefined();
    expect(calls[2].headers["X-Group-Id"]).toBeUndefined();
    expect(calls[3].headers["X-Group-Id"]).toBeUndefined();
    expect(calls[4].headers["X-Group-Id"]).toBeUndefined();
    expect(calls[5].url).toBe("http://localhost:8080/api/v1/brews/brew-1/tastings/tasting-1");
    expect(calls[5].method).toBe("DELETE");
    expect(calls[5].headers["X-Group-Id"]).toBe("group-42");
  });

  it("supports group switch via updateMe({ active_group_id }) and zero-SMTP invite endpoints", async () => {
    const fetchMock = vi.fn<typeof fetch>().mockImplementation(async () => {
      return new Response(JSON.stringify({}), { status: 200 });
    });

    const client = createApiClient({
      baseUrl: "http://localhost:8080",
      getLanguage: () => "en",
      getIdToken: async () => "tok",
      fetchImpl: fetchMock,
    });

    await client.updateMe({ active_group_id: "group-2" });
    await client.previewInvite("K7M2-P9QA-4R8X");
    await client.acceptInvite("K7M2-P9QA-4R8X");
    await client.declineInvite("inv-1");

    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toEqual({
      active_group_id: "group-2",
    });
    expect(fetchMock.mock.calls[1][0]).toBe(
      "http://localhost:8080/api/v1/invites/K7M2-P9QA-4R8X/preview",
    );
    expect(fetchMock.mock.calls[2][1]?.method).toBe("POST");
    expect(fetchMock.mock.calls[3][0]).toBe("http://localhost:8080/api/v1/invites/inv-1/decline");
  });
});
