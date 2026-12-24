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
});
