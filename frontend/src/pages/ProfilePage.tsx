import { CheckCircle2, Loader2, Save } from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import type { Language } from "../api/types";
import { KnowledgeLevelSelector } from "../components/KnowledgeLevelSelector";
import { UserAvatar } from "../components/UserAvatar";
import { useApp } from "../contexts/AppContext";

export function ProfilePage() {
  const { t } = useTranslation();
  const { profile, meta, language, updateProfile } = useApp();

  const [displayName, setDisplayName] = useState(profile?.display_name ?? "");
  const [avatarUrl, setAvatarUrl] = useState(profile?.avatar_url ?? "");
  const [preferredLanguage, setPreferredLanguage] = useState<Language>(
    profile?.preferred_language ?? language,
  );
  const [knowledgeLevel, setKnowledgeLevel] = useState<number>(profile?.knowledge_level ?? 0);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState(false);

  useEffect(() => {
    if (!profile) return;
    setDisplayName(profile.display_name);
    setAvatarUrl(profile.avatar_url ?? "");
    setPreferredLanguage(profile.preferred_language);
    setKnowledgeLevel(profile.knowledge_level);
  }, [profile]);

  if (!profile) {
    return null;
  }

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setSavedNotice(false);
    setSaving(true);
    try {
      await updateProfile({
        display_name: displayName.trim(),
        avatar_url: avatarUrl.trim() ? avatarUrl.trim() : null,
        preferred_language: preferredLanguage,
        knowledge_level: knowledgeLevel,
      });
      setSavedNotice(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-espresso sm:text-3xl">
          {t("profile.title")}
        </h1>
        <p className="mt-1 text-sm text-hazelnut">{t("profile.subtitle")}</p>
      </div>

      <div className="flex flex-wrap items-center gap-4 rounded-2xl border border-stone-border bg-white p-5 shadow-xs">
        <UserAvatar
          displayName={displayName || profile.display_name}
          avatarUrl={avatarUrl.trim() || null}
          size="lg"
        />
        <div className="min-w-0 flex-1">
          <p className="text-lg font-bold text-espresso">{profile.display_name}</p>
          <p className="truncate text-sm text-hazelnut">{profile.email}</p>
          <p className="mt-1 inline-flex items-center rounded-full bg-oat px-2.5 py-0.5 text-xs font-semibold text-roast">
            {t("profile.group")}: {profile.default_group.name}
          </p>
        </div>
      </div>

      <form
        onSubmit={(e) => {
          void handleSubmit(e);
        }}
        className="space-y-6 rounded-2xl border border-stone-border bg-white p-6 shadow-xs"
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label
              htmlFor="profile-display-name"
              className="mb-1.5 block text-sm font-semibold text-espresso"
            >
              {t("profile.displayName")}
            </label>
            <input
              id="profile-display-name"
              type="text"
              required
              maxLength={150}
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="profile-language"
              className="mb-1.5 block text-sm font-semibold text-espresso"
            >
              {t("profile.preferredLanguage")}
            </label>
            <select
              id="profile-language"
              value={preferredLanguage}
              onChange={(e) => setPreferredLanguage(e.target.value as Language)}
              className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
            >
              {meta.supported_languages.map((opt) => (
                <option key={opt.code} value={opt.code}>
                  {opt.label} ({opt.code.toUpperCase()})
                </option>
              ))}
            </select>
          </div>
        </div>

        <div>
          <label
            htmlFor="profile-avatar-url"
            className="mb-1.5 block text-sm font-semibold text-espresso"
          >
            {t("profile.avatarUrl")}
          </label>
          <input
            id="profile-avatar-url"
            type="url"
            maxLength={200}
            value={avatarUrl}
            onChange={(e) => setAvatarUrl(e.target.value)}
            placeholder={t("profile.avatarUrlPlaceholder")}
            className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
          />
          <p className="mt-1 text-xs text-hazelnut">{t("profile.avatarUrlHint")}</p>
        </div>

        <div className="border-t border-stone-border pt-5">
          <h2 className="font-display text-lg font-bold text-espresso">
            {t("profile.knowledgeSectionTitle")}
          </h2>
          <p className="mt-1 mb-3 text-xs text-hazelnut">{t("profile.knowledgeSectionDesc")}</p>
          <KnowledgeLevelSelector
            value={knowledgeLevel}
            onChange={setKnowledgeLevel}
            disabled={saving}
          />
        </div>

        {error && (
          <p
            role="alert"
            className="rounded-xl border border-berry/25 bg-berry-soft px-4 py-2.5 text-xs font-semibold text-berry"
          >
            {error}
          </p>
        )}

        {savedNotice && (
          <p
            role="status"
            className="inline-flex items-center gap-2 rounded-xl border border-sage/25 bg-sage-soft px-4 py-2.5 text-xs font-semibold text-sage"
          >
            <CheckCircle2 className="h-4 w-4" />
            {t("profile.savedSuccess")}
          </p>
        )}

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-terracotta px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-terracotta-dark disabled:cursor-not-allowed disabled:opacity-60"
          >
            {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Save className="h-4 w-4" />}
            {saving ? t("app.saving") : t("profile.saveProfile")}
          </button>
        </div>
      </form>
    </div>
  );
}
