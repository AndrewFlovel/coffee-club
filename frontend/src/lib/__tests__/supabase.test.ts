import { describe, expect, it } from "vitest";

import { getStoragePublicUrl, normalizeSupabaseUrl } from "../supabase";

describe("normalizeSupabaseUrl", () => {
  it("preserves clean base Supabase URLs", () => {
    expect(normalizeSupabaseUrl("https://example.supabase.co")).toBe(
      "https://example.supabase.co",
    );
    expect(normalizeSupabaseUrl("  https://example.supabase.co///  ")).toBe(
      "https://example.supabase.co",
    );
  });

  it("strips trailing service path suffixes and slashes", () => {
    expect(normalizeSupabaseUrl("https://example.supabase.co/rest/v1")).toBe(
      "https://example.supabase.co",
    );
    expect(normalizeSupabaseUrl("https://example.supabase.co/rest/v1/")).toBe(
      "https://example.supabase.co",
    );
    expect(normalizeSupabaseUrl("https://example.supabase.co/realtime/v1")).toBe(
      "https://example.supabase.co",
    );
    expect(normalizeSupabaseUrl("https://example.supabase.co/storage/v1/")).toBe(
      "https://example.supabase.co",
    );
    expect(normalizeSupabaseUrl("https://example.supabase.co/auth/v1")).toBe(
      "https://example.supabase.co",
    );
    expect(normalizeSupabaseUrl("https://example.supabase.co/REST/V1/")).toBe(
      "https://example.supabase.co",
    );
  });

  it("handles undefined and empty inputs", () => {
    expect(normalizeSupabaseUrl(undefined)).toBe("");
    expect(normalizeSupabaseUrl("   ")).toBe("");
  });
});

describe("getStoragePublicUrl", () => {
  it("builds public storage URLs from normalized base URLs", () => {
    expect(
      getStoragePublicUrl("coffee-bags/abc.jpg", "https://example.supabase.co/rest/v1/"),
    ).toBe("https://example.supabase.co/storage/v1/object/public/coffee-bags/abc.jpg");
    expect(
      getStoragePublicUrl("brew-logs/xyz.png", "https://example.supabase.co"),
    ).toBe("https://example.supabase.co/storage/v1/object/public/brew-logs/xyz.png");
  });
});
