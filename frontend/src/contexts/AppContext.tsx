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
  type GrindSize,
  type Language,
  type MilkType,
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
  },
};

export interface AppContextValue {
  language: Language;
  setLanguage: (lang: Language) => Promise<void>;
  meta: ApiMetaOut;
  grindSizeLabel: (value: GrindSize | string) => string;
  milkTypeLabel: (value: MilkType | string | null | undefined) => string | null;
  knowledgeLevelLabel: (level: number) => string;
  firebaseConfigured: boolean;
  authLoading: boolean;
  firebaseUser: AuthUserSummary | null;
  emailVerificationRequired: boolean;
  reloadVerificationStatus: () => Promise<boolean>;
  profile: UserProfileOut | null;
  profileError: string | null;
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
          remoteMeta.knowledge_levels.length > 0
            ? remoteMeta.knowledge_levels
            : FALLBACK_META[targetLang].knowledge_levels,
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
      setProfile(me);

      const currentLang = normalizeLanguage(i18n.language);
      if (!userManuallyPickedLangRef.current && me.preferred_language !== currentLang) {
        persistLanguagePreference(me.preferred_language);
        await i18n.changeLanguage(me.preferred_language);
        setLanguageState(me.preferred_language);
      } else if (userManuallyPickedLangRef.current && me.preferred_language !== currentLang) {
        try {
          const synced = await apiClient.updateMe({ preferred_language: currentLang });
          setProfile(synced);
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
        setProfile(null);
        setProfileError(null);
        setEmailVerificationRequiredState(true);
        return;
      }
      setProfileError(err instanceof Error ? err.message : "Failed to load profile");
    }
  }, []);

  useEffect(() => {
    const unsubscribe = subscribeToAuthState((user) => {
      setFirebaseUser(user);
      if (!user) {
        setProfile(null);
        setProfileError(null);
        setEmailVerificationRequiredState(false);
        setAuthLoading(false);
        return;
      }
      if (!user.emailVerified) {
        setProfile(null);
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
  }, [loadProfile]);

  const reloadVerificationStatus = useCallback(async (): Promise<boolean> => {
    const refreshed = await reloadCurrentUser();
    setFirebaseUser(refreshed);
    if (!refreshed) {
      setProfile(null);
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
  }, [loadProfile]);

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
          setProfile(updated);
        } catch {
          // Keep UI language switched even if network sync fails.
        }
      }
    },
    [profile],
  );

  const updateProfile = useCallback(
    async (patch: UserProfileUpdateIn) => {
      const updated = await apiClient.updateMe(patch);
      setProfile(updated);
      if (patch.preferred_language && patch.preferred_language !== language) {
        userManuallyPickedLangRef.current = true;
        persistLanguagePreference(patch.preferred_language);
        await i18n.changeLanguage(patch.preferred_language);
        setLanguageState(patch.preferred_language);
      }
      return updated;
    },
    [language],
  );

  const setKnowledgeLevel = useCallback(
    async (level: number) => {
      const clamped = Math.max(0, Math.min(5, Math.round(level)));
      if (!profile) return null;
      if (profile.knowledge_level === clamped) return profile;
      const updated = await apiClient.updateMe({ knowledge_level: clamped });
      setProfile(updated);
      return updated;
    },
    [profile],
  );

  const handleSignOut = useCallback(async () => {
    await signOutUser();
    setProfile(null);
  }, []);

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

  const { status: realtimeStatus, ticks: realtimeTicks } = useGroupRealtime(
    profile?.default_group.id,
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
      firebaseConfigured: isFirebaseConfigured(),
      authLoading,
      firebaseUser,
      emailVerificationRequired,
      reloadVerificationStatus,
      profile,
      profileError,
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
      authLoading,
      firebaseUser,
      emailVerificationRequired,
      reloadVerificationStatus,
      profile,
      profileError,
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
