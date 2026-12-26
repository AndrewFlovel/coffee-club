import {
  Archive,
  ArchiveRestore,
  CheckCircle2,
  Loader2,
  Plus,
  Shield,
  UserPlus,
  X,
} from "lucide-react";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { apiClient } from "../api/client";
import {
  COFFEE_ROLE_ORDER,
  type CoffeeRole,
  type PlatformGroupSummaryOut,
} from "../api/types";
import { useApp } from "../contexts/AppContext";
import { getApiErrorMessage } from "../utils/errors";

type AdminFilter = "all" | "active" | "archived";

export function PlatformAdminGroupsPage() {
  const { t } = useTranslation();
  const { coffeeRoleLabel, refreshProfile } = useApp();

  const [filter, setFilter] = useState<AdminFilter>("all");
  const [groups, setGroups] = useState<PlatformGroupSummaryOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  // Create modal
  const [createOpen, setCreateOpen] = useState(false);
  const [newName, setNewName] = useState("");
  const [newSlug, setNewSlug] = useState("");
  const [newDescription, setNewDescription] = useState("");
  const [newOwnerEmail, setNewOwnerEmail] = useState("");
  const [newOwnerCoffeeRoles, setNewOwnerCoffeeRoles] = useState<CoffeeRole[]>([
    ...COFFEE_ROLE_ORDER,
  ]);
  const [creating, setCreating] = useState(false);

  // Assign Owner modal
  const [assignTarget, setAssignTarget] = useState<PlatformGroupSummaryOut | null>(null);
  const [assignEmail, setAssignEmail] = useState("");
  const [assignRoles, setAssignRoles] = useState<CoffeeRole[] | null>(null);
  const [assigning, setAssigning] = useState(false);

  const loadGroups = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const param = filter === "all" ? undefined : { is_active: filter === "active" };
      const list = await apiClient.adminListGroups(param);
      setGroups(list);
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setLoading(false);
    }
  }, [filter, t]);

  useEffect(() => {
    void loadGroups();
  }, [loadGroups]);

  const handleToggleArchive = async (group: PlatformGroupSummaryOut) => {
    setError(null);
    setNotice(null);
    setBusyId(group.id);
    try {
      await apiClient.updateGroup(group.id, { is_active: !group.is_active });
      await Promise.all([loadGroups(), refreshProfile()]);
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setBusyId(null);
    }
  };

  const handleCreateGroup = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setNotice(null);
    setCreating(true);
    try {
      await apiClient.createGroup({
        name: newName.trim(),
        slug: newSlug.trim() || undefined,
        description: newDescription.trim(),
        owner_email: newOwnerEmail.trim() || undefined,
        initial_owner_coffee_roles: newOwnerCoffeeRoles,
      });
      setCreateOpen(false);
      setNewName("");
      setNewSlug("");
      setNewDescription("");
      setNewOwnerEmail("");
      setNewOwnerCoffeeRoles([...COFFEE_ROLE_ORDER]);
      await Promise.all([loadGroups(), refreshProfile()]);
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setCreating(false);
    }
  };

  const handleAssignOwner = async (event: FormEvent) => {
    event.preventDefault();
    if (!assignTarget) return;
    setError(null);
    setNotice(null);
    setAssigning(true);
    try {
      await apiClient.adminAssignGroupOwner(assignTarget.id, {
        email: assignEmail.trim().toLowerCase(),
        ...(assignRoles !== null ? { coffee_roles: assignRoles } : {}),
      });
      setAssignTarget(null);
      setAssignEmail("");
      setAssignRoles(null);
      setNotice(t("admin.assignOwnerModal.successMessage"));
      await Promise.all([loadGroups(), refreshProfile()]);
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setAssigning(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-crema-soft px-2.5 py-0.5 text-[11px] font-bold text-roast">
            <Shield className="h-3.5 w-3.5 text-terracotta" aria-hidden="true" />
            Platform Admin
          </span>
          <h1 className="font-display mt-1 text-2xl font-bold text-espresso sm:text-3xl">
            {t("admin.title")}
          </h1>
          <p className="mt-1 text-sm text-hazelnut">{t("admin.subtitle")}</p>
        </div>

        <button
          type="button"
          onClick={() => setCreateOpen(true)}
          className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-terracotta px-4 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-terracotta-dark"
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          {t("admin.createGroupButton")}
        </button>
      </div>

      <div className="inline-flex rounded-xl border border-stone-border bg-oat/80 p-1 text-xs font-semibold">
        {(
          [
            ["all", "admin.filterAll"],
            ["active", "admin.filterActive"],
            ["archived", "admin.filterArchived"],
          ] as const
        ).map(([key, labelKey]) => (
          <button
            key={key}
            type="button"
            onClick={() => setFilter(key)}
            className={`cursor-pointer rounded-lg px-3.5 py-1.5 transition-colors ${
              filter === key
                ? "bg-white text-espresso shadow-2xs"
                : "text-hazelnut hover:text-espresso"
            }`}
          >
            {t(labelKey)}
          </button>
        ))}
      </div>

      {error && (
        <p
          role="alert"
          className="rounded-2xl border border-berry/25 bg-berry-soft px-4 py-3 text-xs font-semibold text-berry"
        >
          {error}
        </p>
      )}

      {notice && (
        <p
          role="status"
          className="inline-flex items-center gap-2 rounded-2xl border border-sage/30 bg-sage-soft px-4 py-3 text-xs font-semibold text-sage"
        >
          <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
          {notice}
        </p>
      )}

      {loading ? (
        <div className="flex items-center justify-center py-12 text-sm text-hazelnut">
          <Loader2 className="mr-2 h-5 w-5 animate-spin text-terracotta" />
          {t("app.loading")}
        </div>
      ) : groups.length === 0 ? (
        <p className="rounded-3xl border border-dashed border-stone-border bg-white/70 p-10 text-center text-sm text-hazelnut">
          {t("admin.empty")}
        </p>
      ) : (
        <div className="space-y-3">
          {groups.map((group) => (
            <article
              key={group.id}
              className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-stone-border bg-white p-5 shadow-2xs"
            >
              <div className="min-w-52 flex-1 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="font-display text-lg font-bold text-espresso">{group.name}</h2>
                  <span className="font-mono text-xs text-hazelnut">{group.slug}</span>
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${
                      group.is_active
                        ? "border-sage/30 bg-sage-soft text-sage"
                        : "border-stone-border bg-oat text-hazelnut"
                    }`}
                  >
                    {group.is_active ? t("coffees.statusActive") : t("coffees.statusArchived")}
                  </span>
                </div>
                {group.description && <p className="text-xs text-hazelnut">{group.description}</p>}
                <p className="text-xs text-hazelnut tabular-nums">
                  {t("admin.membersCount", { count: group.member_count })} ·{" "}
                  {t("admin.ownersCount", { count: group.owner_count })}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => {
                    setAssignTarget(group);
                    setAssignEmail("");
                    setAssignRoles(null);
                  }}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-stone-border bg-white px-3 py-1.5 text-xs font-semibold text-espresso hover:bg-oat"
                >
                  <UserPlus className="h-3.5 w-3.5" aria-hidden="true" />
                  {t("admin.assignOwnerButton")}
                </button>

                <button
                  type="button"
                  disabled={busyId === group.id}
                  onClick={() => {
                    void handleToggleArchive(group);
                  }}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-stone-border bg-white px-3 py-1.5 text-xs font-semibold text-espresso hover:bg-oat disabled:opacity-60"
                >
                  {group.is_active ? (
                    <>
                      <Archive className="h-3.5 w-3.5" aria-hidden="true" />
                      {t("admin.archiveButton")}
                    </>
                  ) : (
                    <>
                      <ArchiveRestore className="h-3.5 w-3.5" aria-hidden="true" />
                      {t("admin.unarchiveButton")}
                    </>
                  )}
                </button>
              </div>
            </article>
          ))}
        </div>
      )}

      {createOpen && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-espresso/45 p-4 backdrop-blur-xs"
        >
          <form
            onSubmit={(e) => {
              void handleCreateGroup(e);
            }}
            className="w-full max-w-lg space-y-4 rounded-3xl border border-stone-border bg-white p-6 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <h2 className="font-display text-xl font-bold text-espresso">
                {t("admin.createModal.title")}
              </h2>
              <button
                type="button"
                aria-label={t("app.close")}
                onClick={() => setCreateOpen(false)}
                className="cursor-pointer rounded-full p-1 text-hazelnut hover:bg-oat"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div>
              <label
                htmlFor="admin-group-name"
                className="mb-1 block text-xs font-semibold text-espresso"
              >
                {t("admin.createModal.nameLabel")}
              </label>
              <input
                id="admin-group-name"
                type="text"
                required
                maxLength={120}
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder={t("admin.createModal.namePlaceholder")}
                className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="admin-group-slug"
                className="mb-1 block text-xs font-semibold text-espresso"
              >
                {t("admin.createModal.slugLabel")}
              </label>
              <input
                id="admin-group-slug"
                type="text"
                maxLength={140}
                value={newSlug}
                onChange={(e) => setNewSlug(e.target.value)}
                placeholder={t("admin.createModal.slugPlaceholder")}
                className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2 font-mono text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="admin-group-desc"
                className="mb-1 block text-xs font-semibold text-espresso"
              >
                {t("admin.createModal.descriptionLabel")}
              </label>
              <textarea
                id="admin-group-desc"
                rows={2}
                maxLength={1000}
                value={newDescription}
                onChange={(e) => setNewDescription(e.target.value)}
                placeholder={t("admin.createModal.descriptionPlaceholder")}
                className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="admin-owner-email"
                className="mb-1 block text-xs font-semibold text-espresso"
              >
                {t("admin.createModal.ownerEmailLabel")}
              </label>
              <input
                id="admin-owner-email"
                type="email"
                value={newOwnerEmail}
                onChange={(e) => setNewOwnerEmail(e.target.value)}
                placeholder={t("admin.createModal.ownerEmailPlaceholder")}
                className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
              />
            </div>

            <div>
              <span className="mb-1.5 block text-xs font-semibold text-espresso">
                {t("admin.createModal.coffeeRolesLabel")}
              </span>
              <div className="flex flex-wrap gap-2">
                {COFFEE_ROLE_ORDER.map((role) => {
                  const selected = newOwnerCoffeeRoles.includes(role);
                  return (
                    <button
                      key={role}
                      type="button"
                      aria-pressed={selected}
                      onClick={() =>
                        setNewOwnerCoffeeRoles((prev) =>
                          prev.includes(role)
                            ? prev.filter((r) => r !== role)
                            : COFFEE_ROLE_ORDER.filter((r) => r === role || prev.includes(r)),
                        )
                      }
                      className={`cursor-pointer rounded-full border px-3 py-1 text-xs font-semibold ${
                        selected
                          ? "border-terracotta/50 bg-crema-soft text-roast"
                          : "border-stone-border bg-white text-hazelnut"
                      }`}
                    >
                      {coffeeRoleLabel(role)}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="cursor-pointer rounded-xl border border-stone-border px-4 py-2 text-xs font-semibold text-hazelnut hover:bg-oat"
              >
                {t("app.cancel")}
              </button>
              <button
                type="submit"
                disabled={creating}
                className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-terracotta px-4 py-2 text-xs font-semibold text-white hover:bg-terracotta-dark disabled:opacity-60"
              >
                {creating && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                {t("admin.createModal.submitButton")}
              </button>
            </div>
          </form>
        </div>
      )}

      {assignTarget && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 flex items-center justify-center bg-espresso/45 p-4 backdrop-blur-xs"
        >
          <form
            onSubmit={(e) => {
              void handleAssignOwner(e);
            }}
            className="w-full max-w-md space-y-4 rounded-3xl border border-stone-border bg-white p-6 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <h2 className="font-display text-lg font-bold text-espresso">
                {t("admin.assignOwnerModal.title", { name: assignTarget.name })}
              </h2>
              <button
                type="button"
                aria-label={t("app.close")}
                onClick={() => setAssignTarget(null)}
                className="cursor-pointer rounded-full p-1 text-hazelnut hover:bg-oat"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div>
              <label
                htmlFor="assign-owner-email"
                className="mb-1 block text-xs font-semibold text-espresso"
              >
                {t("admin.assignOwnerModal.emailLabel")}
              </label>
              <input
                id="assign-owner-email"
                type="email"
                required
                value={assignEmail}
                onChange={(e) => setAssignEmail(e.target.value)}
                placeholder={t("admin.assignOwnerModal.emailPlaceholder")}
                className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
              />
            </div>

            <div>
              <span className="mb-1 block text-xs font-semibold text-espresso">
                {t("admin.assignOwnerModal.coffeeRolesLabel")}
              </span>
              <p className="mb-2 text-[11px] text-hazelnut">
                {t("admin.assignOwnerModal.coffeeRolesHint")}
              </p>
              <div className="flex flex-wrap gap-2">
                {COFFEE_ROLE_ORDER.map((role) => {
                  const selected = assignRoles?.includes(role) ?? false;
                  return (
                    <button
                      key={role}
                      type="button"
                      aria-pressed={selected}
                      onClick={() =>
                        setAssignRoles((prev) => {
                          const base = prev ?? [];
                          return base.includes(role)
                            ? base.filter((r) => r !== role)
                            : COFFEE_ROLE_ORDER.filter((r) => r === role || base.includes(r));
                        })
                      }
                      className={`cursor-pointer rounded-full border px-3 py-1 text-xs font-semibold ${
                        selected
                          ? "border-terracotta/50 bg-crema-soft text-roast"
                          : "border-stone-border bg-white text-hazelnut"
                      }`}
                    >
                      {coffeeRoleLabel(role)}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setAssignTarget(null)}
                className="cursor-pointer rounded-xl border border-stone-border px-4 py-2 text-xs font-semibold text-hazelnut hover:bg-oat"
              >
                {t("app.cancel")}
              </button>
              <button
                type="submit"
                disabled={assigning}
                className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-terracotta px-4 py-2 text-xs font-semibold text-white hover:bg-terracotta-dark disabled:opacity-60"
              >
                {assigning && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                {t("admin.assignOwnerModal.submitButton")}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
