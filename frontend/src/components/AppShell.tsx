import {
  BarChart3,
  Coffee,
  Flame,
  GraduationCap,
  LogOut,
  PlusCircle,
  Radio,
  Shield,
  UserCircle2,
  Users,
} from "lucide-react";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, NavLink } from "react-router-dom";

import { useApp } from "../contexts/AppContext";
import { ArchivedGroupBanner } from "./ArchivedGroupBanner";
import { GroupSwitcher } from "./GroupSwitcher";
import { KnowledgeLevelSelector } from "./KnowledgeLevelSelector";
import { LanguageSwitcher } from "./LanguageSwitcher";
import { UserAvatar } from "./UserAvatar";

export function AppShell({ children }: { children: ReactNode }) {
  const { t } = useTranslation();
  const { profile, activeGroup, isPlatformAdmin, signOut, realtimeStatus, setKnowledgeLevel } =
    useApp();
  const [levelPopoverOpen, setLevelPopoverOpen] = useState(false);
  const [updatingLevel, setUpdatingLevel] = useState(false);
  const popoverRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!levelPopoverOpen) return;
    const handleOutside = (event: MouseEvent) => {
      if (popoverRef.current && !popoverRef.current.contains(event.target as Node)) {
        setLevelPopoverOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, [levelPopoverOpen]);

  const navItems = activeGroup
    ? [
        { to: "/coffees", label: t("nav.coffees"), icon: Coffee },
        { to: "/brews", label: t("nav.brews"), icon: Flame },
        { to: "/summary", label: t("nav.summary"), icon: BarChart3 },
        { to: "/group", label: t("nav.group"), icon: Users },
        ...(isPlatformAdmin ? [{ to: "/admin/groups", label: t("nav.admin"), icon: Shield }] : []),
        { to: "/profile", label: t("nav.profile"), icon: UserCircle2 },
      ]
    : [
        { to: "/onboarding", label: t("nav.joinGroup"), icon: PlusCircle },
        ...(isPlatformAdmin ? [{ to: "/admin/groups", label: t("nav.admin"), icon: Shield }] : []),
        { to: "/profile", label: t("nav.profile"), icon: UserCircle2 },
      ];

  const handleQuickKnowledgeChange = async (nextLevel: number) => {
    setUpdatingLevel(true);
    try {
      await setKnowledgeLevel(nextLevel);
      setLevelPopoverOpen(false);
    } finally {
      setUpdatingLevel(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-parchment pb-18 md:pb-0">
      <header className="sticky top-0 z-30 border-b border-stone-border bg-parchment/92 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-5">
            <GroupSwitcher />

            <nav aria-label="Main navigation" className="hidden items-center gap-1 md:flex">
              {navItems.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    className={({ isActive }) =>
                      `inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-semibold transition-colors lg:text-sm ${
                        isActive
                          ? "bg-espresso text-parchment shadow-2xs"
                          : "text-hazelnut hover:bg-oat hover:text-espresso"
                      }`
                    }
                  >
                    <Icon className="h-4 w-4" aria-hidden="true" />
                    {item.label}
                  </NavLink>
                );
              })}
            </nav>
          </div>

          <div className="flex items-center gap-2 sm:gap-2.5">
            {activeGroup && (
              <span
                title={
                  realtimeStatus === "live"
                    ? t("app.liveStatus")
                    : realtimeStatus === "connecting"
                      ? t("app.connectingStatus")
                      : t("app.offlineRealtimeStatus")
                }
                className={`hidden items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-semibold xl:inline-flex ${
                  realtimeStatus === "live"
                    ? "border-sage/30 bg-sage-soft text-sage"
                    : "border-stone-border bg-oat/70 text-hazelnut"
                }`}
              >
                <Radio
                  className={`h-3 w-3 ${realtimeStatus === "live" ? "animate-pulse" : ""}`}
                  aria-hidden="true"
                />
                {realtimeStatus === "live"
                  ? t("app.liveStatus")
                  : realtimeStatus === "connecting"
                    ? t("app.connectingStatus")
                    : t("app.offlineRealtimeStatus")}
              </span>
            )}

            {profile && (
              <div className="relative" ref={popoverRef}>
                <button
                  type="button"
                  onClick={() => setLevelPopoverOpen((open) => !open)}
                  aria-expanded={levelPopoverOpen}
                  className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-stone-border bg-white px-2.5 py-1 text-xs font-semibold text-espresso shadow-2xs transition-colors hover:bg-oat"
                >
                  <GraduationCap className="h-3.5 w-3.5 text-terracotta" aria-hidden="true" />
                  <span>{t("nav.knowledgeBadge", { level: profile.knowledge_level })}</span>
                </button>

                {levelPopoverOpen && (
                  <div className="absolute right-0 mt-2 w-80 max-w-[calc(100vw-2rem)] rounded-2xl border border-stone-border bg-white p-4 shadow-xl">
                    <div className="mb-2.5">
                      <p className="text-sm font-bold text-espresso">{t("knowledge.title")}</p>
                      <p className="text-xs text-hazelnut">{t("knowledge.subtitle")}</p>
                    </div>
                    <KnowledgeLevelSelector
                      compact
                      value={profile.knowledge_level}
                      disabled={updatingLevel}
                      onChange={(lvl) => {
                        void handleQuickKnowledgeChange(lvl);
                      }}
                    />
                  </div>
                )}
              </div>
            )}

            <LanguageSwitcher />

            {profile && (
              <Link
                to="/profile"
                title={profile.display_name}
                className="hidden rounded-full transition-transform hover:scale-105 sm:inline-flex"
              >
                <UserAvatar
                  displayName={profile.display_name}
                  avatarUrl={profile.avatar_url}
                  size="sm"
                />
              </Link>
            )}

            <button
              type="button"
              onClick={() => {
                void signOut();
              }}
              title={t("nav.signOut")}
              aria-label={t("nav.signOut")}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-stone-border bg-white px-2.5 py-1.5 text-xs font-semibold text-hazelnut transition-colors hover:border-berry/30 hover:bg-berry-soft hover:text-berry"
            >
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden xl:inline">{t("nav.signOut")}</span>
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 sm:py-8">
        <ArchivedGroupBanner />
        {children}
      </main>

      <nav
        aria-label="Mobile navigation"
        className="fixed right-0 bottom-0 left-0 z-30 border-t border-stone-border bg-white/95 backdrop-blur-md md:hidden"
      >
        <div
          className="grid"
          style={{ gridTemplateColumns: `repeat(${Math.min(navItems.length, 5)}, minmax(0, 1fr))` }}
        >
          {navItems.slice(0, 5).map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  `flex flex-col items-center justify-center gap-1 py-2.5 text-[10px] font-semibold transition-colors ${
                    isActive ? "text-terracotta" : "text-hazelnut"
                  }`
                }
              >
                <Icon className="h-5 w-5" aria-hidden="true" />
                <span className="truncate">{item.label}</span>
              </NavLink>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
