export const PENDING_INVITE_STORAGE_KEY = "coffee_club_pending_invite_code";

export function savePendingInviteCode(code: string): void {
  const cleaned = code.trim();
  if (!cleaned || typeof window === "undefined") return;
  try {
    window.sessionStorage.setItem(PENDING_INVITE_STORAGE_KEY, cleaned);
  } catch {
    // Ignore storage quota or private-mode restrictions.
  }
}

export function getPendingInviteCode(): string | null {
  if (typeof window === "undefined") return null;
  try {
    const value = window.sessionStorage.getItem(PENDING_INVITE_STORAGE_KEY);
    return value && value.trim() ? value.trim() : null;
  } catch {
    return null;
  }
}

export function clearPendingInviteCode(): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.removeItem(PENDING_INVITE_STORAGE_KEY);
  } catch {
    // Ignore storage restrictions.
  }
}
