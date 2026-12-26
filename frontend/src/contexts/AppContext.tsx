import {
  type ReactNode,
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { ApiClientError, apiClient } from "../api/client";
import {
  type ApiMetaOut,
  type CoffeeRole,
  type GrindSize,
  type GroupOut,
  type GroupRole,
  type Language,
  type MilkType,
  type MyGroupMembershipOut,
  type UserProfileOut,
  type UserProfileUpdateIn,
  resolveKnowledgeTier,
} from "../api/types";
import {
  type RealtimeStatus,
  type RealtimeTicks,
  useGroupRealtime,
} from "../hooks/useGroupRealtime";
import i18n, {
  LANGUAGE_STORAGE_KEY,
  normalizeLanguage,
  persistLanguagePreference,
} from "../i18n";
import {
  type AuthUserSummary,
  isFirebaseConfigured,
  reloadCurrentUser,
  signOutUser,
  subscribeToAuthState,
} from "../lib/firebase";

const FALLBACK_META: Record<Language, ApiMetaOut> = {
  es: {
    language: "es",
    default_language: "es",
    supported_languages: [
      { code: "es", label: "Español" },
      { code: "en", label: "English" },
    ],
    grind_sizes: [
      { value: "extra_coarse", label: "Extra gruesa" },
      { value: "coarse", label: "Gruesa" },
      { value: "medium_coarse", label: "Media-gruesa" },
      { value: "medium", label: "Media" },
      { value: "medium_fine", label: "Media-fina" },
      { value: "fine", label: "Fina" },
      { value: "extra_fine", label: "Extra fina" },
    ],
    milk_types: [
      { value: "whole", label: "Leche entera" },
      { value: "oat", label: "Leche de avena" },
      { value: "almond", label: "Leche de almendra" },
      { value: "soy", label: "Leche de soya" },
      { value: "lactose_free", label: "Leche deslactosada" },
    ],
    drink_preparations: [
      { label: "Capuchino", category: "milk" },
      { label: "Latte", category: "milk" },
      { label: "Macchiato", category: "milk" },
      { label: "Flat White", category: "milk" },
      { label: "Cortado", category: "milk" },
      { label: "Moca", category: "milk" },
      { label: "Café con Leche", category: "milk" },
      { label: "Piccolo", category: "milk" },
      { label: "Latte frío", category: "specialty" },
      { label: "Espresso Tonic", category: "specialty" },
      { label: "Affogato", category: "specialty" },
      { label: "Cold Brew Tonic", category: "specialty" },
      { label: "Americano", category: "specialty" },
    ],
    knowledge_levels: [
      { level: 0, tier: "beginner", label: "Sin experiencia previa (curioso)" },
      { level: 1, tier: "beginner", label: "Principiante (disfruto el café cotidiano)" },
      { level: 2, tier: "intermediate", label: "Aficionado básico (reconozco sabores generales)" },
      {
        level: 3,
        tier: "intermediate",
        label: "Intermedio (familiarizado con métodos y notas)",
      },
      {
        level: 4,
        tier: "advanced",
        label: "Avanzado (catador frecuente / rueda de sabores SCA)",
      },
      {
        level: 5,
        tier: "advanced",
        label: "Experto / Q-Grader (análisis sensorial técnico)",
      },
    ],
    group_roles: [
      {
        value: "owner",
        label: "Propietario",
        description: "Control total del grupo, miembros y archivo.",
      },
      {
        value: "admin",
        label: "Administrador",
        description: "Invita miembros, asigna roles de café y modera contenido.",
      },
      {
        value: "member",
        label: "Miembro",
        description: "Lee el historial y actúa según sus roles de café.",
      },
    ],
    coffee_roles: [
      {
        value: "coffee_dealer",
        label: "Proveedor de Café",
        description: "Registra y gestiona sus cafés de la semana.",
      },
      {
        value: "coffee_brewer",
        label: "Preparador / Barista",
        description: "Registra y gestiona sus rondas de preparación.",
      },
      {
        value: "coffee_taster",
        label: "Catador",
        description: "Registra catas y usa la cata guiada por IA.",
      },
    ],
  },
  en: {
    language: "en",
    default_language: "es",
    supported_languages: [
      { code: "es", label: "Español" },
      { code: "en", label: "English" },
    ],
    grind_sizes: [
      { value: "extra_coarse", label: "Extra Coarse" },
      { value: "coarse", label: "Coarse" },
      { value: "medium_coarse", label: "Medium-Coarse" },
      { value: "medium", label: "Medium" },
      { value: "medium_fine", label: "Medium-Fine" },
      { value: "fine", label: "Fine" },
      { value: "extra_fine", label: "Extra Fine" },
    ],
    milk_types: [
      { value: "whole", label: "Whole milk" },
      { value: "oat", label: "Oat milk" },
      { value: "almond", label: "Almond milk" },
      { value: "soy", label: "Soy milk" },
      { value: "lactose_free", label: "Lactose-free milk" },
    ],
    drink_preparations: [
      { label: "Cappuccino", category: "milk" },
      { label: "Latte", category: "milk" },
      { label: "Macchiato", category: "milk" },
      { label: "Flat White", category: "milk" },
      { label: "Cortado", category: "milk" },
      { label: "Mocha", category: "milk" },
      { label: "Café con Leche", category: "milk" },
      { label: "Piccolo", category: "milk" },
      { label: "Iced Latte", category: "specialty" },
      { label: "Espresso Tonic", category: "specialty" },
      { label: "Affogato", category: "specialty" },
      { label: "Cold Brew Tonic", category: "specialty" },
      { label: "Americano", category: "specialty" },
    ],
    knowledge_levels: [
      { level: 0, tier: "beginner", label: "No prior experience (curious)" },
      { level: 1, tier: "beginner", label: "Beginner (everyday coffee drinker)" },
      { level: 2, tier: "intermediate", label: "Casual enthusiast (recognizes broad flavors)" },
      {
        level: 3,
        tier: "intermediate",
        label: "Intermediate (familiar with brew methods and notes)",
      },
      {
        level: 4,
        tier: "advanced",
        label: "Advanced (frequent taster / SCA flavor wheel)",
      },
      {
        level: 5,
        tier: "advanced",
        label: "Expert / Q-Grader (technical sensory analysis)",
      },
    ],
    group_roles: [
      {
        value: "owner",
        label: "Owner",
        description: "Full control over group settings, members, and archiving.",
      },
      {
        value: "admin",
        label: "Admin",
        description: "Invites members, assigns coffee roles, and moderates content.",
      },
      {
        value: "member",
        label: "Member",
        description: "Reads group history and participates based on assigned coffee roles.",
      },
    ],
    coffee_roles: [
      {
        value: "coffee_dealer",
        label: "Coffee Dealer",
        description: "Creates and manages their own coffees of the week.",
      },
      {
        value: "coffee_brewer",
        label: "Coffee Brewer",
        description: "Creates and manages their own brewing rounds.",
      },
      {
        value: "coffee_taster",
        label: "Coffee Taster",
        description: "Logs cup tastings and uses the AI-guided tasting flow.",
      },
    ],
  },
};

export interface AppContextValue {
  language: Language;
  setLanguage: (lang: Language) => Promise<void>;
  meta: ApiMetaOut;
  grindSizeLabel: (value: GrindSize | string) => string;
  milkTypeLabel: (value: MilkType | string | null | undefined) => string | null;
  knowledgeLevelLabel: (level: number) => string;
  groupRoleLabel: (role: GroupRole | string) => string;
  groupRoleDescription: (role: GroupRole | string) => string;
  coffeeRoleLabel: (role: CoffeeRole | string) => string;
  coffeeRoleDescription: (role: CoffeeRole | string) => string;
  firebaseConfigured: boolean;
  authLoading: boolean;
  firebaseUser: AuthUserSummary | null;
  emailVerificationRequired: boolean;
  reloadVerificationStatus: () => Promise<boolean>;
  profile: UserProfileOut | null;
  profileError: string | null;
  activeGroup: GroupOut | null;
  activeMembership: MyGroupMembershipOut | null;
  memberships: MyGroupMembershipOut[];
  pendingInvitesCount: number;
  isPlatformAdmin: boolean;
  isActiveGroupArchived: boolean;
  hasCoffeeRole: (role: CoffeeRole) => boolean;
  isGroupOwner: boolean;
  isGroupOwnerOrAdmin: boolean;
  canCreateCoffee: boolean;
  canCreateBrew: boolean;
  canTaste: boolean;
  switchActiveGroup: (groupId: string) => Promise<UserProfileOut>;
  refreshProfile: () => Promise<void>;
  updateProfile: (patch: UserProfileUpdateIn) => Promise<UserProfileOut>;
  setKnowledgeLevel: (level: number) => Promise<UserProfileOut | null>;
  signOut: () => Promise<void>;
  realtimeStatus: RealtimeStatus;
  realtimeTicks: RealtimeTicks;
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const [language, setLanguageState] = useState<Language>(() =>
    normalizeLanguage(i18n.language),
  );
  const [meta, setMeta] = useState<ApiMetaOut>(() => FALLBACK_META[normalizeLanguage(i18n.language)]);
  const [authLoading, setAuthLoading] = useState<boolean>(true);
  const [firebaseUser, setFirebaseUser] = useState<AuthUserSummary | null>(null);
  const [emailVerificationRequiredState, setEmailVerificationRequiredState] =
    useState<boolean>(false);
  const [profile, setProfile] = useState<UserProfileOut | null>(null);
  const [profileError, setProfileError] = useState<string | null>(null);

  const userManuallyPickedLangRef = useRef<boolean>(
    typeof window !== "undefined" &&
      (window.localStorage.getItem(LANGUAGE_STORAGE_KEY) === "es" ||
        window.localStorage.getItem(LANGUAGE_STORAGE_KEY) === "en"),
  );

  const applyProfile = useCallback((nextProfile: UserProfileOut | null) => {
    apiClient.setActiveGroupId(nextProfile?.active_group?.id ?? null);
    setProfile(nextProfile);
  }, []);

  const fetchMetaForLanguage = useCallback(async (targetLang: Language) => {
    setMeta((prev) => (prev.language === targetLang ? prev : FALLBACK_META[targetLang]));
    try {
      const remoteMeta = await apiClient.getMeta(targetLang);
      setMeta({
        ...remoteMeta,
        milk_types:
          remoteMeta.milk_types && remoteMeta.milk_types.length > 0
            ? remoteMeta.milk_types
            : FALLBACK_META[targetLang].milk_types,
        drink_preparations:
          remoteMeta.drink_preparations && remoteMeta.drink_preparations.length > 0
            ? remoteMeta.drink_preparations
            : FALLBACK_META[targetLang].drink_preparations,
        knowledge_levels:
          remoteMeta.knowledge_levels && remoteMeta.knowledge_levels.length > 0
            ? remoteMeta.knowledge_levels
            : FALLBACK_META[targetLang].knowledge_levels,
        group_roles:
          remoteMeta.group_roles && remoteMeta.group_roles.length > 0
            ? remoteMeta.group_roles
            : FALLBACK_META[targetLang].group_roles,
        coffee_roles:
          remoteMeta.coffee_roles && remoteMeta.coffee_roles.length > 0
            ? remoteMeta.coffee_roles
            : FALLBACK_META[targetLang].coffee_roles,
      });
    } catch {
      setMeta(FALLBACK_META[targetLang]);
    }
  }, []);

  useEffect(() => {
    void fetchMetaForLanguage(language);
  }, [language, fetchMetaForLanguage]);

  const loadProfile = useCallback(async () => {
    setProfileError(null);
    try {
      const me = await apiClient.getMe();
      setEmailVerificationRequiredState(false);
      applyProfile(me);

      const currentLang = normalizeLanguage(i18n.language);
      if (!userManuallyPickedLangRef.current && me.preferred_language !== currentLang) {
        persistLanguagePreference(me.preferred_language);
        await i18n.changeLanguage(me.preferred_language);
        setLanguageState(me.preferred_language);
      } else if (userManuallyPickedLangRef.current && me.preferred_language !== currentLang) {
        try {
          const synced = await apiClient.updateMe({ preferred_language: currentLang });
          applyProfile(synced);
        } catch {
          // Non-fatal if background sync fails.
        }
      }
    } catch (err) {
      if (
        err instanceof ApiClientError &&
        err.status === 403 &&
        err.code === "email_not_verified"
      ) {
        applyProfile(null);
        setProfileError(null);
        setEmailVerificationRequiredState(true);
        return;
      }
      setProfileError(err instanceof Error ? err.message : "Failed to load profile");
    }
  }, [applyProfile]);

  useEffect(() => {
    const unsubscribe = subscribeToAuthState((user) => {
      setFirebaseUser(user);
      if (!user) {
        applyProfile(null);
        setProfileError(null);
        setEmailVerificationRequiredState(false);
        setAuthLoading(false);
        return;
      }
      if (!user.emailVerified) {
        applyProfile(null);
        setProfileError(null);
        setEmailVerificationRequiredState(true);
        setAuthLoading(false);
        return;
      }
      setEmailVerificationRequiredState(false);
      setAuthLoading(true);
      void loadProfile().finally(() => {
        setAuthLoading(false);
      });
    });

    return unsubscribe;
  }, [loadProfile, applyProfile]);

  const reloadVerificationStatus = useCallback(async (): Promise<boolean> => {
    const refreshed = await reloadCurrentUser();
    setFirebaseUser(refreshed);
    if (!refreshed) {
      applyProfile(null);
      setProfileError(null);
      setEmailVerificationRequiredState(false);
      return false;
    }
    if (refreshed.emailVerified) {
      setEmailVerificationRequiredState(false);
      setAuthLoading(true);
      try {
        await loadProfile();
      } finally {
        setAuthLoading(false);
      }
      return true;
    }
    setEmailVerificationRequiredState(true);
    return false;
  }, [loadProfile, applyProfile]);

  const setLanguage = useCallback(
    async (nextLang: Language) => {
      const normalized = normalizeLanguage(nextLang);
      userManuallyPickedLangRef.current = true;
      persistLanguagePreference(normalized);
      await i18n.changeLanguage(normalized);
      setLanguageState(normalized);

      if (profile && profile.preferred_language !== normalized) {
        try {
          const updated = await apiClient.updateMe({ preferred_language: normalized });
          applyProfile(updated);
        } catch {
          // Keep UI language switched even if network sync fails.
        }
      }
    },
    [profile, applyProfile],
  );

  const updateProfile = useCallback(
    async (patch: UserProfileUpdateIn) => {
      const updated = await apiClient.updateMe(patch);
      applyProfile(updated);
      if (patch.preferred_language && patch.preferred_language !== language) {
        userManuallyPickedLangRef.current = true;
        persistLanguagePreference(patch.preferred_language);
        await i18n.changeLanguage(patch.preferred_language);
        setLanguageState(patch.preferred_language);
      }
      return updated;
    },
    [language, applyProfile],
  );

  const switchActiveGroup = useCallback(
    async (groupId: string) => {
      const updated = await apiClient.updateMe({ active_group_id: groupId });
      applyProfile(updated);
      return updated;
    },
    [applyProfile],
  );

  const setKnowledgeLevel = useCallback(
    async (level: number) => {
      const clamped = Math.max(0, Math.min(5, Math.round(level)));
      if (!profile) return null;
      if (profile.knowledge_level === clamped) return profile;
      const updated = await apiClient.updateMe({ knowledge_level: clamped });
      applyProfile(updated);
      return updated;
    },
    [profile, applyProfile],
  );

  const handleSignOut = useCallback(async () => {
    await signOutUser();
    applyProfile(null);
  }, [applyProfile]);

  const grindSizeLabel = useCallback(
    (value: GrindSize | string) => {
      const found = meta.grind_sizes.find((option) => option.value === value);
      return found ? found.label : value;
    },
    [meta.grind_sizes],
  );

  const milkTypeLabel = useCallback(
    (value: MilkType | string | null | undefined) => {
      if (!value) return null;
      const found = meta.milk_types.find((option) => option.value === value);
      if (found) return found.label;
      const fallback = FALLBACK_META[language].milk_types.find((option) => option.value === value);
      return fallback ? fallback.label : value;
    },
    [meta.milk_types, language],
  );

  const knowledgeLevelLabel = useCallback(
    (level: number) => {
      const found = meta.knowledge_levels.find((option) => option.level === level);
      if (found) return found.label;
      const fallback = FALLBACK_META[language].knowledge_levels.find((item) => item.level === level);
      return fallback ? fallback.label : `${resolveKnowledgeTier(level)} (${level})`;
    },
    [meta.knowledge_levels, language],
  );

  const groupRoleLabel = useCallback(
    (role: GroupRole | string) => {
      const found = meta.group_roles?.find((option) => option.value === role);
      if (found) return found.label;
      const fallback = FALLBACK_META[language].group_roles.find((option) => option.value === role);
      return fallback ? fallback.label : role;
    },
    [meta.group_roles, language],
  );

  const groupRoleDescription = useCallback(
    (role: GroupRole | string) => {
      const found = meta.group_roles?.find((option) => option.value === role);
      if (found) return found.description;
      const fallback = FALLBACK_META[language].group_roles.find((option) => option.value === role);
      return fallback ? fallback.description : "";
    },
    [meta.group_roles, language],
  );

  const coffeeRoleLabel = useCallback(
    (role: CoffeeRole | string) => {
      const found = meta.coffee_roles?.find((option) => option.value === role);
      if (found) return found.label;
      const fallback = FALLBACK_META[language].coffee_roles.find((option) => option.value === role);
      return fallback ? fallback.label : role;
    },
    [meta.coffee_roles, language],
  );

  const coffeeRoleDescription = useCallback(
    (role: CoffeeRole | string) => {
      const found = meta.coffee_roles?.find((option) => option.value === role);
      if (found) return found.description;
      const fallback = FALLBACK_META[language].coffee_roles.find((option) => option.value === role);
      return fallback ? fallback.description : "";
    },
    [meta.coffee_roles, language],
  );

  const activeGroup = profile?.active_group ?? null;
  const memberships = useMemo(() => profile?.memberships ?? [], [profile?.memberships]);
  const activeMembership = useMemo(() => {
    if (profile?.active_membership) return profile.active_membership;
    if (!activeGroup) return null;
    return memberships.find((m) => m.group_id === activeGroup.id) ?? null;
  }, [profile?.active_membership, activeGroup, memberships]);

  const pendingInvitesCount = profile?.pending_invites_count ?? 0;
  const isPlatformAdmin = Boolean(profile?.is_platform_admin);
  const isActiveGroupArchived = Boolean(activeGroup && !activeGroup.is_active);
  const isGroupOwner = activeMembership?.group_role === "owner";
  const isGroupOwnerOrAdmin =
    activeMembership?.group_role === "owner" || activeMembership?.group_role === "admin";

  const hasCoffeeRole = useCallback(
    (role: CoffeeRole) => Boolean(activeMembership?.coffee_roles?.includes(role)),
    [activeMembership],
  );

  const canCreateCoffee = Boolean(activeGroup?.is_active && hasCoffeeRole("coffee_dealer"));
  const canCreateBrew = Boolean(activeGroup?.is_active && hasCoffeeRole("coffee_brewer"));
  const canTaste = Boolean(activeGroup?.is_active && hasCoffeeRole("coffee_taster"));

  // Subscribe to Realtime only for active groups (archived groups return zero RLS rows).
  const { status: realtimeStatus, ticks: realtimeTicks } = useGroupRealtime(
    activeGroup?.is_active ? activeGroup.id : null,
  );

  const emailVerificationRequired = Boolean(
    firebaseUser && (!firebaseUser.emailVerified || emailVerificationRequiredState),
  );

  const value = useMemo<AppContextValue>(
    () => ({
      language,
      setLanguage,
      meta,
      grindSizeLabel,
      milkTypeLabel,
      knowledgeLevelLabel,
      groupRoleLabel,
      groupRoleDescription,
      coffeeRoleLabel,
      coffeeRoleDescription,
      firebaseConfigured: isFirebaseConfigured(),
      authLoading,
      firebaseUser,
      emailVerificationRequired,
      reloadVerificationStatus,
      profile,
      profileError,
      activeGroup,
      activeMembership,
      memberships,
      pendingInvitesCount,
      isPlatformAdmin,
      isActiveGroupArchived,
      hasCoffeeRole,
      isGroupOwner,
      isGroupOwnerOrAdmin,
      canCreateCoffee,
      canCreateBrew,
      canTaste,
      switchActiveGroup,
      refreshProfile: loadProfile,
      updateProfile,
      setKnowledgeLevel,
      signOut: handleSignOut,
      realtimeStatus,
      realtimeTicks,
    }),
    [
      language,
      setLanguage,
      meta,
      grindSizeLabel,
      milkTypeLabel,
      knowledgeLevelLabel,
      groupRoleLabel,
      groupRoleDescription,
      coffeeRoleLabel,
      coffeeRoleDescription,
      authLoading,
      firebaseUser,
      emailVerificationRequired,
      reloadVerificationStatus,
      profile,
      profileError,
      activeGroup,
      activeMembership,
      memberships,
      pendingInvitesCount,
      isPlatformAdmin,
      isActiveGroupArchived,
      hasCoffeeRole,
      isGroupOwner,
      isGroupOwnerOrAdmin,
      canCreateCoffee,
      canCreateBrew,
      canTaste,
      switchActiveGroup,
      loadProfile,
      updateProfile,
      setKnowledgeLevel,
      handleSignOut,
      realtimeStatus,
      realtimeTicks,
    ],
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error("useApp must be used inside an AppProvider");
  }
  return ctx;
}
