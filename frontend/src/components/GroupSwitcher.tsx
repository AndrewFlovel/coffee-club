import {
  Archive,
  Check,
  ChevronDown,
  Coffee,
  Loader2,
  PlusCircle,
  Settings,
  Shield,
  Users,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";

import { useApp } from "../contexts/AppContext";

export function GroupSwitcher() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const {
    activeGroup,
    activeMembership,
    memberships,
    pendingInvitesCount,
    isPlatformAdmin,
    groupRoleLabel,
    switchActiveGroup,
  } = useApp();

  const [open, setOpen] = useState(false);
  const [switchingId, setSwitchingId] = useState<string | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const handleOutside = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, [open]);

  if (!activeGroup) {
    return (
      <Link to={memberships.length > 0 ? "/coffees" : "/onboarding"} className="flex items-center gap-2.5">
        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-espresso text-parchment shadow-xs">
          <Coffee className="h-5 w-5 text-crema" aria-hidden="true" />
        </div>
        <div>
          <span className="font-display block text-lg leading-tight font-bold text-espresso">
            {t("app.brandFallback")}
          </span>
          <span className="hidden text-[11px] text-hazelnut sm:block">
            {t("groups.noActiveTitle")}
          </span>
        </div>
      </Link>
    );
  }

  const handleSelectGroup = async (groupId: string) => {
    if (groupId === activeGroup.id) {
      setOpen(false);
      return;
    }
    setSwitchingId(groupId);
    try {
      await switchActiveGroup(groupId);
      setOpen(false);
      navigate("/coffees");
    } finally {
      setSwitchingId(null);
    }
  };

  return (
    <div className="relative" ref={containerRef}>
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-expanded={open}
        aria-haspopup="menu"
        aria-label={t("groups.switcher.switchLabel")}
        data-testid="group-switcher-button"
        className="group flex cursor-pointer items-center gap-2.5 rounded-2xl px-1.5 py-1 text-left transition-colors hover:bg-oat/70"
      >
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-espresso text-parchment shadow-xs transition-transform group-hover:scale-105">
          <Coffee className="h-5 w-5 text-crema" aria-hidden="true" />
        </div>
        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            <span className="font-display max-w-44 truncate text-lg leading-tight font-bold text-espresso">
              {activeGroup.name}
            </span>
            <ChevronDown
              className={`h-4 w-4 shrink-0 text-hazelnut transition-transform ${open ? "rotate-180" : ""}`}
              aria-hidden="true"
            />
          </div>
          <div className="flex items-center gap-1.5">
            {activeMembership && (
              <span className="text-[11px] font-semibold text-hazelnut">
                {groupRoleLabel(activeMembership.group_role)}
              </span>
            )}
            {!activeGroup.is_active && (
              <span className="inline-flex items-center gap-0.5 rounded-full border border-crema/50 bg-crema-soft px-1.5 py-0.5 text-[10px] font-bold text-roast">
                <Archive className="h-2.5 w-2.5" aria-hidden="true" />
                {t("groups.switcher.archivedPill")}
              </span>
            )}
          </div>
        </div>
      </button>

      {open && (
        <div
          role="menu"
          className="absolute left-0 z-40 mt-2 w-72 max-w-[calc(100vw-2rem)] rounded-2xl border border-stone-border bg-white p-2 shadow-xl"
        >
          <p className="px-3 pt-1.5 pb-1 text-[11px] font-bold tracking-wide text-hazelnut uppercase">
            {t("groups.switcher.yourGroups")}
          </p>

          <div className="max-h-60 space-y-0.5 overflow-y-auto">
            {memberships.map((membership) => {
              const isSelected = membership.group_id === activeGroup.id;
              const isSwitching = switchingId === membership.group_id;
              return (
                <button
                  key={membership.group_id}
                  type="button"
                  role="menuitem"
                  disabled={switchingId !== null}
                  onClick={() => {
                    void handleSelectGroup(membership.group_id);
                  }}
                  className={`flex w-full cursor-pointer items-center justify-between gap-2 rounded-xl px-3 py-2 text-left text-xs transition-colors ${
                    isSelected
                      ? "bg-crema-soft/70 text-espresso"
                      : "text-espresso hover:bg-oat/70"
                  }`}
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <span className="truncate font-bold">{membership.group.name}</span>
                      {!membership.group.is_active && (
                        <span className="rounded-full bg-oat px-1.5 py-0.5 text-[9px] font-bold text-hazelnut">
                          {t("groups.switcher.archivedPill")}
                        </span>
                      )}
                    </div>
                    <p className="text-[11px] text-hazelnut">
                      {groupRoleLabel(membership.group_role)} ·{" "}
                      {t("groups.switcher.memberCount", { count: membership.member_count })}
                    </p>
                  </div>
                  {isSwitching ? (
                    <Loader2 className="h-4 w-4 shrink-0 animate-spin text-terracotta" />
                  ) : isSelected ? (
                    <Check className="h-4 w-4 shrink-0 text-terracotta" aria-hidden="true" />
                  ) : null}
                </button>
              );
            })}
          </div>

          <div className="mt-1.5 space-y-0.5 border-t border-stone-border pt-1.5">
            <Link
              to="/group"
              role="menuitem"
              onClick={() => setOpen(false)}
              className="flex items-center gap-2 rounded-xl px-3 py-2 text-xs font-semibold text-espresso hover:bg-oat/70"
            >
              <Settings className="h-3.5 w-3.5 text-terracotta" aria-hidden="true" />
              {t("groups.switcher.manageGroup")}
            </Link>

            <Link
              to="/onboarding"
              role="menuitem"
              onClick={() => setOpen(false)}
              className="flex items-center justify-between gap-2 rounded-xl px-3 py-2 text-xs font-semibold text-espresso hover:bg-oat/70"
            >
              <span className="inline-flex items-center gap-2">
                <PlusCircle className="h-3.5 w-3.5 text-sage" aria-hidden="true" />
                {t("groups.switcher.joinAnother")}
              </span>
              {pendingInvitesCount > 0 && (
                <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-terracotta px-1.5 text-[10px] font-bold text-white">
                  {pendingInvitesCount}
                </span>
              )}
            </Link>

            {isPlatformAdmin && (
              <Link
                to="/admin/groups"
                role="menuitem"
                onClick={() => setOpen(false)}
                className="flex items-center gap-2 rounded-xl px-3 py-2 text-xs font-semibold text-espresso hover:bg-oat/70"
              >
                <Shield className="h-3.5 w-3.5 text-roast" aria-hidden="true" />
                {t("groups.switcher.platformAdmin")}
              </Link>
            )}
          </div>
        </div>
      )}

      {memberships.length > 1 && (
        <span className="sr-only">
          <Users className="h-3 w-3" />
          {memberships.length}
        </span>
      )}
    </div>
  );
}
