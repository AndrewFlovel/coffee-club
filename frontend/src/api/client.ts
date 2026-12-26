import i18n, { normalizeLanguage } from "../i18n";
import { getCurrentIdToken } from "../lib/firebase";
import type {
  ApiMetaOut,
  AssignGroupOwnerIn,
  BrewRoundDetailOut,
  BrewRoundIn,
  BrewRoundOut,
  BrewRoundPatchIn,
  CoffeeDetailFilterParams,
  CoffeeDetailOut,
  CoffeeIn,
  CoffeeOut,
  CoffeePatchIn,
  CupTastingOut,
  CupTastingUpsertIn,
  GroupCreateIn,
  GroupDetailOut,
  GroupInviteCreateIn,
  GroupInviteOut,
  GroupMemberOut,
  GroupMemberPatchIn,
  GroupPatchIn,
  GroupSummaryOut,
  InvitePreviewOut,
  InviteStatus,
  Language,
  MyGroupMembershipOut,
  PendingInviteOut,
  PlatformGroupSummaryOut,
  SignedUploadIn,
  SignedUploadOut,
  TastingAgentQuestionsOut,
  TastingAgentSubmitIn,
  UserProfileOut,
  UserProfileUpdateIn,
} from "./types";

export class ApiClientError extends Error {
  readonly status: number;
  readonly rawDetail: unknown;
  readonly code: string | null;

  constructor(
    status: number,
    message: string,
    rawDetail?: unknown,
    code?: string | null,
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.rawDetail = rawDetail;
    this.code = code !== undefined ? code : extractErrorCode(rawDetail);
  }
}

export interface ApiClientOptions {
  baseUrl?: string;
  getLanguage?: () => Language;
  getIdToken?: () => Promise<string | null>;
  getActiveGroupId?: () => string | null;
  fetchImpl?: typeof fetch;
}

function buildQueryString(
  params?: Record<string, string | number | boolean | null | undefined>,
): string {
  if (!params) return "";
  const searchParams = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    searchParams.set(key, String(value));
  }
  const serialized = searchParams.toString();
  return serialized ? `?${serialized}` : "";
}

function extractErrorCode(payload: unknown): string | null {
  if (typeof payload === "object" && payload !== null && "code" in payload) {
    const code = (payload as { code: unknown }).code;
    if (typeof code === "string" && code.trim()) {
      return code.trim();
    }
  }
  return null;
}

function extractErrorMessage(payload: unknown, fallbackStatus: number): string {
  if (typeof payload === "object" && payload !== null && "detail" in payload) {
    const detail = (payload as { detail: unknown }).detail;
    if (typeof detail === "string" && detail.trim()) {
      return detail.trim();
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const parts = detail
        .map((item) => {
          if (typeof item === "string") return item;
          if (typeof item === "object" && item !== null && "msg" in item) {
            const loc = Array.isArray((item as { loc?: unknown }).loc)
              ? ((item as { loc: unknown[] }).loc.slice(-1)[0] ?? "")
              : "";
            const msg = String((item as { msg: unknown }).msg);
            return loc ? `${String(loc)}: ${msg}` : msg;
          }
          return null;
        })
        .filter((part): part is string => Boolean(part));
      if (parts.length > 0) {
        return parts.join("; ");
      }
    }
  }
  return `HTTP ${fallbackStatus}`;
}

export function createApiClient(options: ApiClientOptions = {}) {
  let activeGroupId: string | null = null;

  const resolveBaseUrl = () => {
    const raw = options.baseUrl ?? import.meta.env.VITE_API_BASE_URL ?? "";
    return raw.trim().replace(/\/+$/, "");
  };
  const resolveLanguage = options.getLanguage ?? (() => normalizeLanguage(i18n.language));
  const resolveToken = options.getIdToken ?? (() => getCurrentIdToken(false));
  const resolveGroupId = () =>
    options.getActiveGroupId ? options.getActiveGroupId() : activeGroupId;
  const fetchFn = options.fetchImpl ?? ((...args: Parameters<typeof fetch>) => fetch(...args));

  async function request<T>(
    path: string,
    init: {
      method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
      query?: Record<string, string | number | boolean | null | undefined>;
      body?: unknown;
      authRequired?: boolean;
      languageOverride?: Language;
      groupIdOverride?: string | null;
    } = {},
  ): Promise<T> {
    const method = init.method ?? "GET";
    const activeLanguage = init.languageOverride ?? resolveLanguage();
    const headers: Record<string, string> = {
      Accept: "application/json",
      "Accept-Language": activeLanguage,
    };

    const token = await resolveToken();
    if (token) {
      headers.Authorization = `Bearer ${token}`;
    } else if (init.authRequired !== false) {
      // Still allow backend to return localized 401 if called without token.
    }

    const effectiveGroupId =
      init.groupIdOverride !== undefined ? init.groupIdOverride : resolveGroupId();
    if (effectiveGroupId) {
      headers["X-Group-Id"] = effectiveGroupId;
    }

    let serializedBody: string | undefined;
    if (init.body !== undefined) {
      headers["Content-Type"] = "application/json";
      serializedBody = JSON.stringify(init.body);
    }

    const url = `${resolveBaseUrl()}/api/v1${path}${buildQueryString(init.query)}`;
    const response = await fetchFn(url, {
      method,
      headers,
      body: serializedBody,
    });

    if (response.status === 204) {
      return undefined as T;
    }

    const text = await response.text();
    let parsed: unknown = null;
    if (text) {
      try {
        parsed = JSON.parse(text);
      } catch {
        parsed = { detail: text };
      }
    }

    if (!response.ok) {
      throw new ApiClientError(
        response.status,
        extractErrorMessage(parsed, response.status),
        parsed,
      );
    }

    return parsed as T;
  }

  return {
    setActiveGroupId(groupId: string | null): void {
      activeGroupId = groupId && groupId.trim() ? groupId.trim() : null;
    },

    getActiveGroupId(): string | null {
      return resolveGroupId();
    },

    getMeta(languageOverride?: Language): Promise<ApiMetaOut> {
      return request<ApiMetaOut>("/meta", {
        authRequired: false,
        languageOverride,
        groupIdOverride: null,
      });
    },

    getMe(): Promise<UserProfileOut> {
      return request<UserProfileOut>("/me", { groupIdOverride: null });
    },

    updateMe(payload: UserProfileUpdateIn): Promise<UserProfileOut> {
      const cleaned: UserProfileUpdateIn = {};
      if (payload.display_name !== undefined) {
        cleaned.display_name = payload.display_name;
      }
      if ("avatar_url" in payload) {
        cleaned.avatar_url = payload.avatar_url ?? null;
      }
      if (payload.preferred_language !== undefined) {
        cleaned.preferred_language = payload.preferred_language;
      }
      if (payload.knowledge_level !== undefined) {
        cleaned.knowledge_level = payload.knowledge_level;
      }
      if (payload.active_group_id !== undefined) {
        cleaned.active_group_id = payload.active_group_id;
      }
      return request<UserProfileOut>("/me", {
        method: "PATCH",
        body: cleaned,
        languageOverride: payload.preferred_language,
        groupIdOverride: null,
      });
    },

    // --- Group Management & Membership ---
    listMyGroups(): Promise<MyGroupMembershipOut[]> {
      return request<MyGroupMembershipOut[]>("/groups", { groupIdOverride: null });
    },

    createGroup(payload: GroupCreateIn): Promise<GroupDetailOut> {
      return request<GroupDetailOut>("/groups", {
        method: "POST",
        body: payload,
        groupIdOverride: null,
      });
    },

    getGroupDetail(groupId: string): Promise<GroupDetailOut> {
      return request<GroupDetailOut>(`/groups/${encodeURIComponent(groupId)}`, {
        groupIdOverride: null,
      });
    },

    updateGroup(groupId: string, payload: GroupPatchIn): Promise<GroupDetailOut> {
      return request<GroupDetailOut>(`/groups/${encodeURIComponent(groupId)}`, {
        method: "PATCH",
        body: payload,
        groupIdOverride: null,
      });
    },

    listGroupMembers(groupId: string): Promise<GroupMemberOut[]> {
      return request<GroupMemberOut[]>(`/groups/${encodeURIComponent(groupId)}/members`, {
        groupIdOverride: null,
      });
    },

    updateGroupMember(
      groupId: string,
      userId: string,
      payload: GroupMemberPatchIn,
    ): Promise<GroupMemberOut> {
      return request<GroupMemberOut>(
        `/groups/${encodeURIComponent(groupId)}/members/${encodeURIComponent(userId)}`,
        {
          method: "PATCH",
          body: payload,
          groupIdOverride: null,
        },
      );
    },

    leaveGroup(groupId: string): Promise<void> {
      return request<void>(`/groups/${encodeURIComponent(groupId)}/members/me`, {
        method: "DELETE",
        groupIdOverride: null,
      });
    },

    removeGroupMember(groupId: string, userId: string): Promise<void> {
      return request<void>(
        `/groups/${encodeURIComponent(groupId)}/members/${encodeURIComponent(userId)}`,
        {
          method: "DELETE",
          groupIdOverride: null,
        },
      );
    },

    // --- Invitations (Zero-SMTP) ---
    listGroupInvites(
      groupId: string,
      params?: { status?: InviteStatus },
    ): Promise<GroupInviteOut[]> {
      return request<GroupInviteOut[]>(`/groups/${encodeURIComponent(groupId)}/invites`, {
        query: params,
        groupIdOverride: null,
      });
    },

    createGroupInvite(groupId: string, payload: GroupInviteCreateIn): Promise<GroupInviteOut> {
      return request<GroupInviteOut>(`/groups/${encodeURIComponent(groupId)}/invites`, {
        method: "POST",
        body: payload,
        groupIdOverride: null,
      });
    },

    revokeGroupInvite(groupId: string, inviteId: string): Promise<void> {
      return request<void>(
        `/groups/${encodeURIComponent(groupId)}/invites/${encodeURIComponent(inviteId)}`,
        {
          method: "DELETE",
          groupIdOverride: null,
        },
      );
    },

    listPendingInvites(): Promise<PendingInviteOut[]> {
      return request<PendingInviteOut[]>("/invites/pending", { groupIdOverride: null });
    },

    previewInvite(code: string): Promise<InvitePreviewOut> {
      return request<InvitePreviewOut>(`/invites/${encodeURIComponent(code)}/preview`, {
        groupIdOverride: null,
      });
    },

    acceptInvite(code: string): Promise<MyGroupMembershipOut> {
      return request<MyGroupMembershipOut>(`/invites/${encodeURIComponent(code)}/accept`, {
        method: "POST",
        groupIdOverride: null,
      });
    },

    declineInvite(inviteId: string): Promise<void> {
      return request<void>(`/invites/${encodeURIComponent(inviteId)}/decline`, {
        method: "POST",
        groupIdOverride: null,
      });
    },

    // --- Platform Admin ---
    adminListGroups(params?: { is_active?: boolean }): Promise<PlatformGroupSummaryOut[]> {
      return request<PlatformGroupSummaryOut[]>("/admin/groups", {
        query: params,
        groupIdOverride: null,
      });
    },

    adminAssignGroupOwner(
      groupId: string,
      payload: AssignGroupOwnerIn,
    ): Promise<GroupMemberOut> {
      return request<GroupMemberOut>(`/admin/groups/${encodeURIComponent(groupId)}/owners`, {
        method: "POST",
        body: payload,
        groupIdOverride: null,
      });
    },

    // --- Domain Endpoints (Active-Group Scoped via X-Group-Id) ---
    createSignedUploadUrl(payload: SignedUploadIn): Promise<SignedUploadOut> {
      return request<SignedUploadOut>("/uploads/signed-url", {
        method: "POST",
        body: payload,
      });
    },

    listCoffees(params?: { is_active?: boolean }): Promise<CoffeeOut[]> {
      return request<CoffeeOut[]>("/coffees", { query: params });
    },

    createCoffee(payload: CoffeeIn): Promise<CoffeeOut> {
      return request<CoffeeOut>("/coffees", {
        method: "POST",
        body: payload,
      });
    },

    getCoffeeDetail(
      coffeeId: string,
      filters?: CoffeeDetailFilterParams,
    ): Promise<CoffeeDetailOut> {
      return request<CoffeeDetailOut>(`/coffees/${encodeURIComponent(coffeeId)}`, {
        query: filters
          ? {
              search: filters.search,
              method_name: filters.method_name,
              grind_size: filters.grind_size,
              from_date: filters.from_date,
              to_date: filters.to_date,
            }
          : undefined,
      });
    },

    updateCoffee(coffeeId: string, payload: CoffeePatchIn): Promise<CoffeeOut> {
      return request<CoffeeOut>(`/coffees/${encodeURIComponent(coffeeId)}`, {
        method: "PATCH",
        body: payload,
      });
    },

    deleteCoffee(coffeeId: string): Promise<void> {
      return request<void>(`/coffees/${encodeURIComponent(coffeeId)}`, {
        method: "DELETE",
      });
    },

    listBrews(params?: {
      coffee_id?: string;
      brew_date?: string;
      with_milk_or_other?: boolean;
    }): Promise<BrewRoundOut[]> {
      return request<BrewRoundOut[]>("/brews", { query: params });
    },

    createBrew(payload: BrewRoundIn): Promise<BrewRoundOut> {
      return request<BrewRoundOut>("/brews", {
        method: "POST",
        body: payload,
      });
    },

    getBrewDetail(brewId: string): Promise<BrewRoundDetailOut> {
      return request<BrewRoundDetailOut>(`/brews/${encodeURIComponent(brewId)}`);
    },

    updateBrew(brewId: string, payload: BrewRoundPatchIn): Promise<BrewRoundOut> {
      return request<BrewRoundOut>(`/brews/${encodeURIComponent(brewId)}`, {
        method: "PATCH",
        body: payload,
      });
    },

    deleteBrew(brewId: string): Promise<void> {
      return request<void>(`/brews/${encodeURIComponent(brewId)}`, {
        method: "DELETE",
      });
    },

    upsertMyTasting(brewId: string, payload: CupTastingUpsertIn): Promise<CupTastingOut> {
      return request<CupTastingOut>(`/brews/${encodeURIComponent(brewId)}/tastings/me`, {
        method: "PUT",
        body: payload,
      });
    },

    deleteMyTasting(brewId: string): Promise<void> {
      return request<void>(`/brews/${encodeURIComponent(brewId)}/tastings/me`, {
        method: "DELETE",
      });
    },

    moderateDeleteTasting(brewId: string, tastingId: string): Promise<void> {
      return request<void>(
        `/brews/${encodeURIComponent(brewId)}/tastings/${encodeURIComponent(tastingId)}`,
        {
          method: "DELETE",
        },
      );
    },

    getGuidedTastingQuestions(
      brewId: string,
      languageOverride?: Language,
    ): Promise<TastingAgentQuestionsOut> {
      return request<TastingAgentQuestionsOut>(
        `/brews/${encodeURIComponent(brewId)}/tastings/agent/questions`,
        { languageOverride },
      );
    },

    submitGuidedTasting(brewId: string, payload: TastingAgentSubmitIn): Promise<CupTastingOut> {
      return request<CupTastingOut>(
        `/brews/${encodeURIComponent(brewId)}/tastings/agent/submit`,
        {
          method: "POST",
          body: payload,
        },
      );
    },

    getGroupSummary(params?: { from_date?: string; to_date?: string }): Promise<GroupSummaryOut> {
      return request<GroupSummaryOut>("/summary", { query: params });
    },
  };
}

export const apiClient = createApiClient();
