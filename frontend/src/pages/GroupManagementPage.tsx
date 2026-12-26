import {
  Archive,
  ArchiveRestore,
  Ban,
  Check,
  CheckCircle2,
  Copy,
  Loader2,
  LogOut,
  Plus,
  Save,
  Settings,
  Ticket,
  Trash2,
  Users,
} from "lucide-react";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate, useSearchParams } from "react-router-dom";

import { apiClient } from "../api/client";
import {
  type AssignableInviteGroupRole,
  COFFEE_ROLE_ORDER,
  type CoffeeRole,
  type GroupInviteOut,
  type GroupMemberOut,
  type GroupRole,
  type InviteStatus,
  type InviteType,
} from "../api/types";
import { UserAvatar } from "../components/UserAvatar";
import { useApp } from "../contexts/AppContext";
import { getApiErrorMessage } from "../utils/errors";
import { formatDate } from "../utils/format";

type ManagementTab = "members" | "invites" | "settings";

const INVITE_STATUS_CLASSES: Record<InviteStatus, string> = {
  active: "border-sage/30 bg-sage-soft text-sage",
  expired: "border-stone-border bg-oat text-hazelnut",
  exhausted: "border-crema/40 bg-crema-soft text-roast",
  revoked: "border-berry/25 bg-berry-soft text-berry",
  declined: "border-berry/25 bg-berry-soft text-berry",
};

export function GroupManagementPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const {
    language,
    profile,
    activeGroup,
    isPlatformAdmin,
    isActiveGroupArchived,
    isGroupOwner,
    isGroupOwnerOrAdmin,
    groupRoleLabel,
    coffeeRoleLabel,
    refreshProfile,
  } = useApp();

  const canManageSettings = isGroupOwner || isPlatformAdmin;
  const requestedTab = searchParams.get("tab") as ManagementTab | null;
  const initialTab: ManagementTab =
    requestedTab === "invites" && isGroupOwnerOrAdmin
      ? "invites"
      : requestedTab === "settings" && canManageSettings
        ? "settings"
        : "members";

  const [tab, setTab] = useState<ManagementTab>(initialTab);
  const [members, setMembers] = useState<GroupMemberOut[]>([]);
  const [invites, setInvites] = useState<GroupInviteOut[]>([]);
  const [statusFilter, setStatusFilter] = useState<InviteStatus | "all">("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  // Create invite state
  const [inviteType, setInviteType] = useState<InviteType>("link");
  const [invitedEmail, setInvitedEmail] = useState("");
  const [assignedGroupRole, setAssignedGroupRole] = useState<AssignableInviteGroupRole>("member");
  const [assignedCoffeeRoles, setAssignedCoffeeRoles] = useState<CoffeeRole[]>(["coffee_taster"]);
  const [maxUsesInput, setMaxUsesInput] = useState("");
  const [expiresInDaysInput, setExpiresInDaysInput] = useState("7");
  const [creatingInvite, setCreatingInvite] = useState(false);

  // Group settings state
  const [groupName, setGroupName] = useState(activeGroup?.name ?? "");
  const [groupDescription, setGroupDescription] = useState(activeGroup?.description ?? "");
  const [savingSettings, setSavingSettings] = useState(false);

  useEffect(() => {
    setGroupName(activeGroup?.name ?? "");
    setGroupDescription(activeGroup?.description ?? "");
  }, [activeGroup?.id, activeGroup?.name, activeGroup?.description]);

  const changeTab = (next: ManagementTab) => {
    setTab(next);
    setError(null);
    setNotice(null);
    setSearchParams(next === "members" ? {} : { tab: next });
  };

  const loadMembers = useCallback(async () => {
    if (!activeGroup) return;
    setLoading(true);
    setError(null);
    try {
      const list = await apiClient.listGroupMembers(activeGroup.id);
      setMembers(list);
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setLoading(false);
    }
  }, [activeGroup, t]);

  const loadInvites = useCallback(async () => {
    if (!activeGroup || !isGroupOwnerOrAdmin) return;
    setLoading(true);
    setError(null);
    try {
      const list = await apiClient.listGroupInvites(
        activeGroup.id,
        statusFilter === "all" ? undefined : { status: statusFilter },
      );
      setInvites(list);
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setLoading(false);
    }
  }, [activeGroup, isGroupOwnerOrAdmin, statusFilter, t]);

  useEffect(() => {
    if (!activeGroup) return;
    if (tab === "members") {
      void loadMembers();
    } else if (tab === "invites" && isGroupOwnerOrAdmin) {
      void loadInvites();
    } else {
      setLoading(false);
    }
  }, [activeGroup, tab, isGroupOwnerOrAdmin, loadMembers, loadInvites]);

  if (!activeGroup || !profile) {
    return null;
  }

  const canEditMemberCoffeeRoles = (member: GroupMemberOut) => {
    if (isActiveGroupArchived) return false;
    if (isGroupOwner) return true;
    return (
      isGroupOwnerOrAdmin &&
      (member.group_role === "member" || member.user.id === profile.id)
    );
  };

  const canRemoveMember = (member: GroupMemberOut) => {
    if (isActiveGroupArchived || member.user.id === profile.id) return false;
    if (isGroupOwner) return true;
    return isGroupOwnerOrAdmin && member.group_role === "member";
  };

  const handleToggleCoffeeRole = async (member: GroupMemberOut, role: CoffeeRole) => {
    setError(null);
    setNotice(null);
    setBusyKey(`member-${member.user.id}`);
    const exists = member.coffee_roles.includes(role);
    const nextRoles = exists
      ? member.coffee_roles.filter((r) => r !== role)
      : COFFEE_ROLE_ORDER.filter((r) => r === role || member.coffee_roles.includes(r));

    try {
      const updated = await apiClient.updateGroupMember(activeGroup.id, member.user.id, {
        coffee_roles: nextRoles,
      });
      setMembers((prev) =>
        prev.map((item) => (item.user.id === updated.user.id ? updated : item)),
      );
      setNotice(t("groups.management.memberUpdated"));
      if (member.user.id === profile.id) {
        await refreshProfile();
      }
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setBusyKey(null);
    }
  };

  const handleChangeGroupRole = async (member: GroupMemberOut, nextRole: GroupRole) => {
    if (nextRole === member.group_role) return;
    setError(null);
    setNotice(null);
    setBusyKey(`role-${member.user.id}`);
    try {
      const updated = await apiClient.updateGroupMember(activeGroup.id, member.user.id, {
        group_role: nextRole,
      });
      setMembers((prev) =>
        prev.map((item) => (item.user.id === updated.user.id ? updated : item)),
      );
      setNotice(t("groups.management.memberUpdated"));
      if (member.user.id === profile.id) {
        await refreshProfile();
      }
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setBusyKey(null);
    }
  };

  const handleRemoveMember = async (member: GroupMemberOut) => {
    if (!window.confirm(t("groups.management.removeMemberConfirm", { name: member.user.display_name }))) {
      return;
    }
    setError(null);
    setNotice(null);
    setBusyKey(`rm-${member.user.id}`);
    try {
      await apiClient.removeGroupMember(activeGroup.id, member.user.id);
      setMembers((prev) => prev.filter((item) => item.user.id !== member.user.id));
      setNotice(t("groups.management.memberRemoved"));
      await refreshProfile();
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setBusyKey(null);
    }
  };

  const handleLeaveGroup = async () => {
    if (!window.confirm(t("groups.management.leaveGroupConfirm", { name: activeGroup.name }))) {
      return;
    }
    setError(null);
    setBusyKey("leave-self");
    try {
      await apiClient.leaveGroup(activeGroup.id);
      await refreshProfile();
      navigate("/coffees");
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setBusyKey(null);
    }
  };

  const toggleNewInviteCoffeeRole = (role: CoffeeRole) => {
    setAssignedCoffeeRoles((prev) =>
      prev.includes(role)
        ? prev.filter((r) => r !== role)
        : COFFEE_ROLE_ORDER.filter((r) => r === role || prev.includes(r)),
    );
  };

  const handleCreateInvite = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setNotice(null);
    setCreatingInvite(true);
    try {
      const parsedMaxUses =
        inviteType === "link" && maxUsesInput.trim() ? Number(maxUsesInput.trim()) : null;
      const parsedExpires = expiresInDaysInput.trim() ? Number(expiresInDaysInput.trim()) : null;

      const created = await apiClient.createGroupInvite(activeGroup.id, {
        invite_type: inviteType,
        invited_email: inviteType === "email" ? invitedEmail.trim().toLowerCase() : null,
        assigned_group_role: assignedGroupRole,
        assigned_coffee_roles: assignedCoffeeRoles,
        max_uses: inviteType === "email" ? 1 : parsedMaxUses,
        expires_in_days: parsedExpires,
      });
      setInvites((prev) => [created, ...prev]);
      setInvitedEmail("");
      setNotice(t("invites.management.createdNotice"));
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setCreatingInvite(false);
    }
  };

  const handleRevokeInvite = async (inviteId: string) => {
    if (!window.confirm(t("invites.management.revokeConfirm"))) return;
    setError(null);
    setBusyKey(`rev-${inviteId}`);
    try {
      await apiClient.revokeGroupInvite(activeGroup.id, inviteId);
      await loadInvites();
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setBusyKey(null);
    }
  };

  const handleCopy = async (key: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedKey(key);
      window.setTimeout(() => setCopiedKey((prev) => (prev === key ? null : prev)), 2000);
    } catch {
      // Clipboard API may be unavailable in restricted contexts.
    }
  };

  const handleSaveSettings = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setNotice(null);
    setSavingSettings(true);
    try {
      await apiClient.updateGroup(activeGroup.id, {
        name: groupName.trim(),
        description: groupDescription.trim(),
      });
      await refreshProfile();
      setNotice(t("groups.management.settingsSaved"));
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setSavingSettings(false);
    }
  };

  const handleToggleArchive = async () => {
    const confirmKey = activeGroup.is_active
      ? "groups.management.archiveConfirm"
      : "groups.management.unarchiveConfirm";
    if (!window.confirm(t(confirmKey))) return;

    setError(null);
    setNotice(null);
    setSavingSettings(true);
    try {
      await apiClient.updateGroup(activeGroup.id, {
        is_active: !activeGroup.is_active,
      });
      await refreshProfile();
      setNotice(t("groups.management.settingsSaved"));
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setSavingSettings(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-espresso sm:text-3xl">
          {t("groups.management.title")}
        </h1>
        <p className="mt-1 text-sm text-hazelnut">
          {t("groups.management.subtitle", { name: activeGroup.name })}
        </p>
      </div>

      <div className="inline-flex flex-wrap rounded-xl border border-stone-border bg-oat/80 p-1 text-xs font-semibold">
        <button
          type="button"
          onClick={() => changeTab("members")}
          className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3.5 py-1.5 transition-colors ${
            tab === "members" ? "bg-white text-espresso shadow-2xs" : "text-hazelnut hover:text-espresso"
          }`}
        >
          <Users className="h-3.5 w-3.5" aria-hidden="true" />
          {t("groups.management.tabs.members")}
        </button>

        {isGroupOwnerOrAdmin && (
          <button
            type="button"
            onClick={() => changeTab("invites")}
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3.5 py-1.5 transition-colors ${
              tab === "invites"
                ? "bg-white text-espresso shadow-2xs"
                : "text-hazelnut hover:text-espresso"
            }`}
          >
            <Ticket className="h-3.5 w-3.5" aria-hidden="true" />
            {t("groups.management.tabs.invites")}
          </button>
        )}

        {canManageSettings && (
          <button
            type="button"
            onClick={() => changeTab("settings")}
            className={`inline-flex cursor-pointer items-center gap-1.5 rounded-lg px-3.5 py-1.5 transition-colors ${
              tab === "settings"
                ? "bg-white text-espresso shadow-2xs"
                : "text-hazelnut hover:text-espresso"
            }`}
          >
            <Settings className="h-3.5 w-3.5" aria-hidden="true" />
            {t("groups.management.tabs.settings")}
          </button>
        )}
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

      {tab === "members" && (
        <section className="space-y-4 rounded-3xl border border-stone-border bg-white p-6 shadow-xs">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="font-display text-xl font-bold text-espresso">
                {t("groups.management.membersTitle")}
              </h2>
              <p className="text-xs text-hazelnut">{t("groups.management.membersSubtitle")}</p>
            </div>

            {!isActiveGroupArchived && (
              <button
                type="button"
                disabled={busyKey === "leave-self"}
                onClick={() => {
                  void handleLeaveGroup();
                }}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-berry/25 bg-white px-3.5 py-2 text-xs font-semibold text-berry hover:bg-berry-soft disabled:opacity-60"
              >
                <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                {t("groups.management.leaveGroupButton")}
              </button>
            )}
          </div>

          {loading ? (
            <div className="flex items-center justify-center py-10 text-sm text-hazelnut">
              <Loader2 className="mr-2 h-5 w-5 animate-spin text-terracotta" />
              {t("app.loading")}
            </div>
          ) : (
            <div className="divide-y divide-stone-border">
              {members.map((member) => {
                const isSelf = member.user.id === profile.id;
                const editableRoles = canEditMemberCoffeeRoles(member);
                const removable = canRemoveMember(member);
                return (
                  <div
                    key={member.id}
                    className="flex flex-wrap items-center justify-between gap-4 py-4"
                  >
                    <div className="flex min-w-52 items-center gap-3">
                      <UserAvatar
                        displayName={member.user.display_name}
                        avatarUrl={member.user.avatar_url}
                        size="md"
                      />
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          <span className="truncate text-sm font-bold text-espresso">
                            {member.user.display_name}
                          </span>
                          {isSelf && (
                            <span className="rounded-full bg-terracotta/15 px-2 py-0.5 text-[10px] font-bold text-terracotta-dark">
                              {t("groups.management.youBadge")}
                            </span>
                          )}
                        </div>
                        <p className="truncate text-xs text-hazelnut">{member.email}</p>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-3">
                      {isGroupOwner && !isActiveGroupArchived ? (
                        <select
                          aria-label={`${t("groups.management.groupRoleLabel")} — ${member.user.display_name}`}
                          value={member.group_role}
                          disabled={busyKey === `role-${member.user.id}`}
                          onChange={(e) => {
                            void handleChangeGroupRole(member, e.target.value as GroupRole);
                          }}
                          className="rounded-xl border border-stone-border bg-parchment/50 px-2.5 py-1.5 text-xs font-semibold text-espresso focus:border-terracotta focus:outline-none"
                        >
                          {(["owner", "admin", "member"] as const).map((r) => (
                            <option key={r} value={r}>
                              {groupRoleLabel(r)}
                            </option>
                          ))}
                        </select>
                      ) : (
                        <span className="rounded-full bg-espresso px-2.5 py-1 text-[11px] font-bold text-parchment">
                          {groupRoleLabel(member.group_role)}
                        </span>
                      )}

                      <div className="flex flex-wrap gap-1.5">
                        {COFFEE_ROLE_ORDER.map((role) => {
                          const active = member.coffee_roles.includes(role);
                          return (
                            <button
                              key={role}
                              type="button"
                              disabled={!editableRoles || busyKey === `member-${member.user.id}`}
                              aria-pressed={active}
                              onClick={() => {
                                void handleToggleCoffeeRole(member, role);
                              }}
                              className={`rounded-full border px-2.5 py-1 text-[11px] font-semibold transition-colors ${
                                active
                                  ? "border-terracotta/40 bg-crema-soft text-roast"
                                  : "border-stone-border bg-white text-hazelnut/70"
                              } ${
                                editableRoles
                                  ? "cursor-pointer hover:border-terracotta"
                                  : "cursor-default opacity-80"
                              }`}
                            >
                              {coffeeRoleLabel(role)}
                            </button>
                          );
                        })}
                      </div>

                      {removable && (
                        <button
                          type="button"
                          disabled={busyKey === `rm-${member.user.id}`}
                          onClick={() => {
                            void handleRemoveMember(member);
                          }}
                          className="inline-flex cursor-pointer items-center gap-1 rounded-xl border border-berry/25 bg-white px-2.5 py-1.5 text-xs font-semibold text-berry hover:bg-berry-soft disabled:opacity-60"
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                          {t("groups.management.removeMemberButton")}
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      )}

      {tab === "invites" && isGroupOwnerOrAdmin && (
        <div className="space-y-6">
          {!isActiveGroupArchived && (
            <form
              onSubmit={(e) => {
                void handleCreateInvite(e);
              }}
              className="space-y-4 rounded-3xl border border-stone-border bg-white p-6 shadow-xs"
            >
              <h2 className="font-display text-xl font-bold text-espresso">
                {t("invites.management.createTitle")}
              </h2>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <span className="mb-1.5 block text-xs font-semibold text-espresso">
                    {t("invites.management.typeLabel")}
                  </span>
                  <div className="grid grid-cols-2 rounded-xl bg-oat p-1 text-xs font-semibold">
                    {(["link", "email"] as const).map((typeOpt) => (
                      <button
                        key={typeOpt}
                        type="button"
                        onClick={() => setInviteType(typeOpt)}
                        className={`cursor-pointer rounded-lg py-1.5 transition-colors ${
                          inviteType === typeOpt
                            ? "bg-white text-espresso shadow-2xs"
                            : "text-hazelnut"
                        }`}
                      >
                        {typeOpt === "link"
                          ? t("invites.management.typeLink")
                          : t("invites.management.typeEmail")}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="invite-role-select"
                    className="mb-1.5 block text-xs font-semibold text-espresso"
                  >
                    {t("invites.management.roleLabel")}
                  </label>
                  <select
                    id="invite-role-select"
                    value={assignedGroupRole}
                    onChange={(e) =>
                      setAssignedGroupRole(e.target.value as AssignableInviteGroupRole)
                    }
                    className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3 py-2 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
                  >
                    <option value="member">{groupRoleLabel("member")}</option>
                    {isGroupOwner && <option value="admin">{groupRoleLabel("admin")}</option>}
                  </select>
                </div>
              </div>

              {inviteType === "email" && (
                <div className="space-y-2">
                  <label
                    htmlFor="invite-email-input"
                    className="block text-xs font-semibold text-espresso"
                  >
                    {t("invites.management.emailLabel")}
                  </label>
                  <input
                    id="invite-email-input"
                    type="email"
                    required
                    value={invitedEmail}
                    onChange={(e) => setInvitedEmail(e.target.value)}
                    placeholder={t("invites.management.emailPlaceholder")}
                    className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
                  />
                  <p className="rounded-xl border border-crema/35 bg-crema-soft px-3.5 py-2 text-xs text-roast">
                    {t("invites.management.emailZeroSmtpNote")}
                  </p>
                </div>
              )}

              <div className="grid gap-4 sm:grid-cols-2">
                {inviteType === "link" && (
                  <div>
                    <label
                      htmlFor="invite-max-uses"
                      className="mb-1.5 block text-xs font-semibold text-espresso"
                    >
                      {t("invites.management.maxUsesLabel")} ({t("app.optional")})
                    </label>
                    <input
                      id="invite-max-uses"
                      type="number"
                      min={1}
                      value={maxUsesInput}
                      onChange={(e) => setMaxUsesInput(e.target.value)}
                      placeholder={t("invites.management.maxUsesPlaceholder")}
                      className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
                    />
                  </div>
                )}

                <div>
                  <label
                    htmlFor="invite-expires-days"
                    className="mb-1.5 block text-xs font-semibold text-espresso"
                  >
                    {t("invites.management.expiresInDaysLabel")} ({t("app.optional")})
                  </label>
                  <input
                    id="invite-expires-days"
                    type="number"
                    min={1}
                    max={365}
                    value={expiresInDaysInput}
                    onChange={(e) => setExpiresInDaysInput(e.target.value)}
                    placeholder={t("invites.management.expiresInDaysPlaceholder")}
                    className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <span className="mb-1.5 block text-xs font-semibold text-espresso">
                  {t("invites.management.coffeeRolesLabel")}
                </span>
                <div className="flex flex-wrap gap-2">
                  {COFFEE_ROLE_ORDER.map((role) => {
                    const checked = assignedCoffeeRoles.includes(role);
                    return (
                      <button
                        key={role}
                        type="button"
                        aria-pressed={checked}
                        onClick={() => toggleNewInviteCoffeeRole(role)}
                        className={`cursor-pointer rounded-full border px-3 py-1.5 text-xs font-semibold transition-colors ${
                          checked
                            ? "border-terracotta/50 bg-crema-soft text-roast"
                            : "border-stone-border bg-white text-hazelnut hover:border-terracotta/40"
                        }`}
                      >
                        {coffeeRoleLabel(role)}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="flex justify-end">
                <button
                  type="submit"
                  disabled={creatingInvite}
                  className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-terracotta px-5 py-2.5 text-sm font-semibold text-white hover:bg-terracotta-dark disabled:opacity-60"
                >
                  {creatingInvite ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Plus className="h-4 w-4" aria-hidden="true" />
                  )}
                  {creatingInvite
                    ? t("invites.management.creatingButton")
                    : t("invites.management.createButton")}
                </button>
              </div>
            </form>
          )}

          <section className="space-y-4 rounded-3xl border border-stone-border bg-white p-6 shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="font-display text-xl font-bold text-espresso">
                {t("invites.management.listTitle")}
              </h2>

              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as InviteStatus | "all")}
                aria-label={t("invites.management.listTitle")}
                className="rounded-xl border border-stone-border bg-parchment/40 px-3 py-1.5 text-xs font-semibold text-espresso focus:border-terracotta focus:outline-none"
              >
                <option value="all">{t("invites.management.filterAll")}</option>
                {(["active", "expired", "exhausted", "revoked", "declined"] as const).map((s) => (
                  <option key={s} value={s}>
                    {t(`invites.management.status.${s}`)}
                  </option>
                ))}
              </select>
            </div>

            {loading ? (
              <div className="flex items-center justify-center py-8 text-sm text-hazelnut">
                <Loader2 className="mr-2 h-4 w-4 animate-spin text-terracotta" />
                {t("app.loading")}
              </div>
            ) : invites.length === 0 ? (
              <p className="rounded-2xl border border-dashed border-stone-border py-8 text-center text-sm text-hazelnut">
                {t("invites.management.empty")}
              </p>
            ) : (
              <div className="space-y-3">
                {invites.map((invite) => {
                  const fullUrl = `${window.location.origin}${invite.join_path}`;
                  const linkCopied = copiedKey === `link-${invite.id}`;
                  const codeCopied = copiedKey === `code-${invite.id}`;
                  return (
                    <article
                      key={invite.id}
                      className="flex flex-wrap items-start justify-between gap-4 rounded-2xl border border-stone-border bg-parchment/40 p-4"
                    >
                      <div className="min-w-0 flex-1 space-y-1.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-sm font-bold text-espresso">
                            {invite.code}
                          </span>
                          <span
                            className={`rounded-full border px-2 py-0.5 text-[10px] font-bold ${INVITE_STATUS_CLASSES[invite.status]}`}
                          >
                            {t(`invites.management.status.${invite.status}`)}
                          </span>
                          <span className="rounded-full bg-espresso px-2 py-0.5 text-[10px] font-bold text-parchment">
                            {groupRoleLabel(invite.assigned_group_role)}
                          </span>
                        </div>

                        {invite.invited_email && (
                          <p className="text-xs font-semibold text-espresso">
                            {invite.invited_email}
                          </p>
                        )}

                        <div className="flex flex-wrap gap-1.5">
                          {invite.assigned_coffee_roles.map((role) => (
                            <span
                              key={role}
                              className="rounded-full border border-crema/40 bg-crema-soft px-2 py-0.5 text-[10px] font-semibold text-roast"
                            >
                              {coffeeRoleLabel(role)}
                            </span>
                          ))}
                        </div>

                        <p className="text-[11px] text-hazelnut tabular-nums">
                          {invite.max_uses !== null
                            ? t("invites.management.usesCount", {
                                used: invite.use_count,
                                max: invite.max_uses,
                              })
                            : t("invites.management.usesUnlimited", { used: invite.use_count })}{" "}
                          ·{" "}
                          {invite.expires_at
                            ? t("invites.management.expiresOn", {
                                date: formatDate(invite.expires_at.slice(0, 10), language),
                              })
                            : t("invites.management.noExpiration")}
                        </p>
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          onClick={() => {
                            void handleCopy(`link-${invite.id}`, fullUrl);
                          }}
                          className="inline-flex cursor-pointer items-center gap-1 rounded-xl border border-stone-border bg-white px-2.5 py-1.5 text-xs font-semibold text-espresso hover:bg-oat"
                        >
                          {linkCopied ? (
                            <Check className="h-3.5 w-3.5 text-sage" aria-hidden="true" />
                          ) : (
                            <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                          )}
                          {linkCopied
                            ? t("invites.management.copied")
                            : t("invites.management.copyLink")}
                        </button>

                        <button
                          type="button"
                          onClick={() => {
                            void handleCopy(`code-${invite.id}`, invite.code);
                          }}
                          className="inline-flex cursor-pointer items-center gap-1 rounded-xl border border-stone-border bg-white px-2.5 py-1.5 text-xs font-semibold text-espresso hover:bg-oat"
                        >
                          {codeCopied ? (
                            <Check className="h-3.5 w-3.5 text-sage" aria-hidden="true" />
                          ) : (
                            <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                          )}
                          {codeCopied
                            ? t("invites.management.copied")
                            : t("invites.management.copyCode")}
                        </button>

                        {!isActiveGroupArchived && invite.status === "active" && (
                          <button
                            type="button"
                            disabled={busyKey === `rev-${invite.id}`}
                            onClick={() => {
                              void handleRevokeInvite(invite.id);
                            }}
                            className="inline-flex cursor-pointer items-center gap-1 rounded-xl border border-berry/25 bg-white px-2.5 py-1.5 text-xs font-semibold text-berry hover:bg-berry-soft disabled:opacity-60"
                          >
                            <Ban className="h-3.5 w-3.5" aria-hidden="true" />
                            {t("invites.management.revokeButton")}
                          </button>
                        )}
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </section>
        </div>
      )}

      {tab === "settings" && canManageSettings && (
        <div className="space-y-6">
          <form
            onSubmit={(e) => {
              void handleSaveSettings(e);
            }}
            className="space-y-4 rounded-3xl border border-stone-border bg-white p-6 shadow-xs"
          >
            <h2 className="font-display text-xl font-bold text-espresso">
              {t("groups.management.settingsTitle")}
            </h2>

            <div>
              <label
                htmlFor="group-settings-name"
                className="mb-1.5 block text-xs font-semibold text-espresso"
              >
                {t("groups.management.nameLabel")}
              </label>
              <input
                id="group-settings-name"
                type="text"
                required
                maxLength={120}
                disabled={isActiveGroupArchived || savingSettings}
                value={groupName}
                onChange={(e) => setGroupName(e.target.value)}
                className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none disabled:opacity-60"
              />
            </div>

            <div>
              <label
                htmlFor="group-settings-description"
                className="mb-1.5 block text-xs font-semibold text-espresso"
              >
                {t("groups.management.descriptionLabel")}
              </label>
              <textarea
                id="group-settings-description"
                rows={3}
                maxLength={1000}
                disabled={isActiveGroupArchived || savingSettings}
                value={groupDescription}
                onChange={(e) => setGroupDescription(e.target.value)}
                placeholder={t("groups.management.descriptionPlaceholder")}
                className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none disabled:opacity-60"
              />
            </div>

            {!isActiveGroupArchived && (
              <div className="flex justify-end">
                <button
                  type="submit"
                  disabled={savingSettings}
                  className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-terracotta px-5 py-2.5 text-sm font-semibold text-white hover:bg-terracotta-dark disabled:opacity-60"
                >
                  {savingSettings ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Save className="h-4 w-4" aria-hidden="true" />
                  )}
                  {t("groups.management.saveSettings")}
                </button>
              </div>
            )}
          </form>

          <section className="flex flex-wrap items-center justify-between gap-4 rounded-3xl border border-stone-border bg-white p-6 shadow-xs">
            <div>
              <h3 className="font-display text-lg font-bold text-espresso">
                {t("groups.management.archiveSectionTitle")}
              </h3>
              <p className="mt-0.5 text-xs text-hazelnut">
                {activeGroup.is_active
                  ? t("groups.management.archiveSectionActiveDesc")
                  : t("groups.management.archiveSectionArchivedDesc")}
              </p>
            </div>

            <button
              type="button"
              disabled={savingSettings}
              onClick={() => {
                void handleToggleArchive();
              }}
              className={`inline-flex cursor-pointer items-center gap-2 rounded-xl px-4 py-2.5 text-xs font-semibold transition-colors disabled:opacity-60 ${
                activeGroup.is_active
                  ? "border border-amber-400 bg-amber-50 text-amber-950 hover:bg-amber-100"
                  : "bg-sage px-4 text-white hover:opacity-90"
              }`}
            >
              {activeGroup.is_active ? (
                <>
                  <Archive className="h-4 w-4" aria-hidden="true" />
                  {t("groups.management.archiveButton")}
                </>
              ) : (
                <>
                  <ArchiveRestore className="h-4 w-4" aria-hidden="true" />
                  {t("groups.management.unarchiveButton")}
                </>
              )}
            </button>
          </section>
        </div>
      )}
    </div>
  );
}
