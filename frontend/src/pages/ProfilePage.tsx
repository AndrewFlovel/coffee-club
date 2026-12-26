import { CheckCircle2, Loader2, LogOut, Save, Settings, Users } from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";

import { apiClient } from "../api/client";
import type { Language } from "../api/types";
import { KnowledgeLevelSelector } from "../components/KnowledgeLevelSelector";
import { UserAvatar } from "../components/UserAvatar";
import { useApp } from "../contexts/AppContext";
import { getApiErrorMessage } from "../utils/errors";

export function ProfilePage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const {
    profile,
    meta,
    language,
    activeGroup,
    memberships,
    groupRoleLabel,
    coffeeRoleLabel,
    updateProfile,
    switchActiveGroup,
    refreshProfile,
  } = useApp();

  const [displayName, setDisplayName] = useState(profile?.display_name ?? "");
  const [avatarUrl, setAvatarUrl] = useState(profile?.avatar_url ?? "");
  const [preferredLanguage, setPreferredLanguage] = useState<Language>(
    profile?.preferred_language ?? language,
  );
  const [knowledgeLevel, setKnowledgeLevel] = useState<number>(profile?.knowledge_level ?? 0);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [groupError, setGroupError] = useState<string | null>(null);
  const [groupBusyId, setGroupBusyId] = useState<string | null>(null);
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
      setError(getApiErrorMessage(err, t));
    } finally {
      setSaving(false);
    }
  };

  const handleSwitchGroup = async (groupId: string) => {
    setGroupError(null);
    setGroupBusyId(groupId);
    try {
      await switchActiveGroup(groupId);
    } catch (err) {
      setGroupError(getApiErrorMessage(err, t));
    } finally {
      setGroupBusyId(null);
    }
  };

  const handleLeaveGroup = async (groupId: string, groupName: string) => {
    if (!window.confirm(t("profile.leaveGroupConfirm", { name: groupName }))) return;
    setGroupError(null);
    setGroupBusyId(groupId);
    try {
      await apiClient.leaveGroup(groupId);
      await refreshProfile();
      navigate("/profile");
    } catch (err) {
      setGroupError(getApiErrorMessage(err, t));
    } finally {
      setGroupBusyId(null);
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
            {t("profile.group")}: {activeGroup ? activeGroup.name : t("profile.noActiveGroup")}
          </p>
        </div>
      </div>

      <section className="space-y-4 rounded-2xl border border-stone-border bg-white p-6 shadow-xs">
        <div>
          <h2 className="font-display flex items-center gap-2 text-lg font-bold text-espresso">
            <Users className="h-5 w-5 text-terracotta" aria-hidden="true" />
            {t("profile.myGroupsTitle")}
          </h2>
          <p className="mt-0.5 text-xs text-hazelnut">{t("profile.myGroupsSubtitle")}</p>
        </div>

        {groupError && (
          <p
            role="alert"
            className="rounded-xl border border-berry/25 bg-berry-soft px-4 py-2.5 text-xs font-semibold text-berry"
          >
            {groupError}
          </p>
        )}

        {memberships.length === 0 ? (
          <p className="rounded-xl border border-dashed border-stone-border py-6 text-center text-xs text-hazelnut">
            {t("profile.myGroupsEmpty")}
          </p>
        ) : (
          <div className="space-y-3">
            {memberships.map((m) => {
              const isCurrent = activeGroup?.id === m.group_id;
              const isBusy = groupBusyId === m.group_id;
              return (
                <article
                  key={m.group_id}
                  className={`flex flex-wrap items-center justify-between gap-3 rounded-2xl border p-4 ${
                    isCurrent
                      ? "border-terracotta/40 bg-crema-soft/35"
                      : "border-stone-border bg-parchment/40"
                  }`}
                >
                  <div className="min-w-0 flex-1 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-display text-base font-bold text-espresso">
                        {m.group.name}
                      </span>
                      {isCurrent && (
                        <span className="rounded-full bg-terracotta px-2 py-0.5 text-[10px] font-bold text-white">
                          {t("profile.activeBadge")}
                        </span>
                      )}
                      {!m.group.is_active && (
                        <span className="rounded-full border border-stone-border bg-oat px-2 py-0.5 text-[10px] font-bold text-hazelnut">
                          {t("groups.switcher.archivedPill")}
                        </span>
                      )}
                      <span className="rounded-full bg-espresso px-2 py-0.5 text-[10px] font-bold text-parchment">
                        {groupRoleLabel(m.group_role)}
                      </span>
                    </div>

                    <div className="flex flex-wrap gap-1.5">
                      {m.coffee_roles.length === 0 ? (
                        <span className="text-[11px] text-hazelnut">
                          {t("profile.noCoffeeRoles")}
                        </span>
                      ) : (
                        m.coffee_roles.map((role) => (
                          <span
                            key={role}
                            className="rounded-full border border-crema/40 bg-crema-soft px-2 py-0.5 text-[10px] font-semibold text-roast"
                          >
                            {coffeeRoleLabel(role)}
                          </span>
                        ))
                      )}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {!isCurrent && (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => {
                          void handleSwitchGroup(m.group_id);
                        }}
                        className="cursor-pointer rounded-xl border border-stone-border bg-white px-3 py-1.5 text-xs font-semibold text-espresso hover:bg-oat disabled:opacity-60"
                      >
                        {t("profile.switchGroupButton")}
                      </button>
                    )}

                    {isCurrent && (
                      <Link
                        to="/group"
                        className="inline-flex items-center gap-1 rounded-xl border border-stone-border bg-white px-3 py-1.5 text-xs font-semibold text-espresso hover:bg-oat"
                      >
                        <Settings className="h-3.5 w-3.5" aria-hidden="true" />
                        {t("profile.manageGroupButton")}
                      </Link>
                    )}

                    {m.group.is_active && (
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => {
                          void handleLeaveGroup(m.group_id, m.group.name);
                        }}
                        className="inline-flex cursor-pointer items-center gap-1 rounded-xl border border-berry/25 bg-white px-3 py-1.5 text-xs font-semibold text-berry hover:bg-berry-soft disabled:opacity-60"
                      >
                        <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                        {t("profile.leaveGroupButton")}
                      </button>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>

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
