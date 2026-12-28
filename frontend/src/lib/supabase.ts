import { type SupabaseClient, createClient } from "@supabase/supabase-js";

import type { SignedUploadOut, UploadBucket, UploadContentType } from "../api/types";
import { getCurrentIdToken } from "./firebase";

export const ALLOWED_UPLOAD_CONTENT_TYPES: readonly UploadContentType[] = [
  "image/jpeg",
  "image/png",
  "image/webp",
];

export const MAX_UPLOAD_SIZE_BYTES = 5 * 1024 * 1024; // 5 MB

function isPlaceholder(value: string | undefined): boolean {
  if (!value) return true;
  const trimmed = value.trim();
  if (!trimmed) return true;
  return (
    trimmed.startsWith("your-") ||
    trimmed.includes("[project-ref]") ||
    trimmed === "replace-me"
  );
}

export function normalizeSupabaseUrl(raw: string | undefined): string {
  return (raw ?? "")
    .trim()
    .replace(/\/+$/, "")
    .replace(/\/(?:rest|realtime|storage|auth)\/v1$/i, "")
    .replace(/\/+$/, "");
}

export function getSupabaseEnv() {
  const url = normalizeSupabaseUrl(import.meta.env.VITE_SUPABASE_URL);
  const anonKey = (import.meta.env.VITE_SUPABASE_ANON_KEY ?? "").trim();
  return {
    url,
    anonKey,
    hasUrl: !isPlaceholder(url),
    hasRealtimeConfig: !isPlaceholder(url) && !isPlaceholder(anonKey),
  };
}

/**
 * Resolve a stored `{bucket}/{object_path}` string into a public Supabase Storage URL.
 * Buckets (`coffee-bags` and `brew-logs`) are configured as public buckets for reads.
 */
export function getStoragePublicUrl(
  path: string | null | undefined,
  supabaseUrlOverride?: string,
): string | null {
  if (!path) return null;
  const cleaned = path.trim().replace(/^\/+/, "");
  if (!cleaned) return null;

  if (/^https?:\/\//i.test(cleaned)) {
    return cleaned;
  }

  const slashIdx = cleaned.indexOf("/");
  if (slashIdx <= 0 || slashIdx === cleaned.length - 1) {
    return null;
  }

  const baseUrl = normalizeSupabaseUrl(
    supabaseUrlOverride ?? import.meta.env.VITE_SUPABASE_URL,
  );
  if (isPlaceholder(baseUrl)) {
    return null;
  }

  const bucket = cleaned.slice(0, slashIdx);
  const objectPath = cleaned
    .slice(slashIdx + 1)
    .split("/")
    .map((segment) => encodeURIComponent(segment))
    .join("/");

  return `${baseUrl}/storage/v1/object/public/${encodeURIComponent(bucket)}/${objectPath}`;
}

export function validateImageFile(file: File): "invalidType" | "fileTooLarge" | null {
  const normalizedType = file.type.trim().toLowerCase();
  if (!ALLOWED_UPLOAD_CONTENT_TYPES.includes(normalizedType as UploadContentType)) {
    return "invalidType";
  }
  if (file.size > MAX_UPLOAD_SIZE_BYTES) {
    return "fileTooLarge";
  }
  return null;
}

let cachedSupabaseClient: SupabaseClient | null = null;

export function getSupabaseClient(): SupabaseClient | null {
  const { url, anonKey, hasRealtimeConfig } = getSupabaseEnv();
  if (!hasRealtimeConfig) return null;
  if (cachedSupabaseClient) return cachedSupabaseClient;

  cachedSupabaseClient = createClient(url, anonKey, {
    auth: {
      persistSession: false,
      autoRefreshToken: false,
      detectSessionInUrl: false,
    },
    accessToken: async () => getCurrentIdToken(false),
  });
  return cachedSupabaseClient;
}

export async function uploadFileToSignedStorage(params: {
  bucket: UploadBucket;
  file: File;
  signed: SignedUploadOut;
  fetchImpl?: typeof fetch;
}): Promise<string> {
  const { bucket, file, signed } = params;
  const supabase = params.fetchImpl ? null : getSupabaseClient();

  if (supabase) {
    const { error } = await supabase.storage
      .from(bucket)
      .uploadToSignedUrl(signed.object_path, signed.token, file, {
        contentType: file.type,
      });
    if (error) {
      throw new Error(error.message || "Storage upload failed");
    }
    return signed.path;
  }

  const fetchFn = params.fetchImpl ?? ((...args: Parameters<typeof fetch>) => fetch(...args));
  const response = await fetchFn(signed.signed_url, {
    method: "PUT",
    headers: {
      "Content-Type": file.type,
    },
    body: file,
  });

  if (!response.ok) {
    throw new Error(`Storage upload failed (${response.status})`);
  }

  return signed.path;
}
