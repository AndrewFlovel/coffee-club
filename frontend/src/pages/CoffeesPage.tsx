import { Calendar, Coffee, Loader2, Plus } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { apiClient } from "../api/client";
import type { CoffeeOut } from "../api/types";
import { CoffeeFormModal } from "../components/CoffeeFormModal";
import { UserAvatar } from "../components/UserAvatar";
import { useApp } from "../contexts/AppContext";
import { getStoragePublicUrl } from "../lib/supabase";
import { formatDate } from "../utils/format";

type CoffeeTab = "active" | "archived" | "all";

export function CoffeesPage() {
  const { t } = useTranslation();
  const { language, realtimeTicks, activeGroup, canCreateCoffee, isActiveGroupArchived } = useApp();

  const [tab, setTab] = useState<CoffeeTab>("active");
  const [coffees, setCoffees] = useState<CoffeeOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const loadCoffees = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const isActiveParam = tab === "active" ? true : tab === "archived" ? false : undefined;
      const list = await apiClient.listCoffees(
        isActiveParam !== undefined ? { is_active: isActiveParam } : undefined,
      );
      setCoffees(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error");
    } finally {
      setLoading(false);
    }
  }, [tab]);

  useEffect(() => {
    void loadCoffees();
  }, [loadCoffees, realtimeTicks.coffees, activeGroup?.id]);

  const emptyMessage =
    tab === "active"
      ? t("coffees.emptyActive")
      : tab === "archived"
        ? t("coffees.emptyArchived")
        : t("coffees.emptyAll");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-espresso sm:text-3xl">
            {t("coffees.title")}
          </h1>
          <p className="mt-1 text-sm text-hazelnut">{t("coffees.subtitle")}</p>
        </div>

        <div className="flex flex-col items-end gap-1">
          <button
            type="button"
            disabled={!canCreateCoffee}
            onClick={() => setModalOpen(true)}
            className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-terracotta px-4 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-terracotta-dark disabled:cursor-not-allowed disabled:opacity-55"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            {t("coffees.newCoffee")}
          </button>
          {!canCreateCoffee && (
            <p className="text-[11px] font-medium text-hazelnut">
              {isActiveGroupArchived ? t("roles.archivedReadOnly") : t("roles.needCoffeeDealer")}
            </p>
          )}
        </div>
      </div>

      <div className="inline-flex rounded-xl border border-stone-border bg-oat/80 p-1 text-xs font-semibold">
        {(["active", "archived", "all"] as const).map((key) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`cursor-pointer rounded-lg px-3.5 py-1.5 transition-colors ${
              tab === key ? "bg-white text-espresso shadow-2xs" : "text-hazelnut hover:text-espresso"
            }`}
          >
            {t(`coffees.tabs.${key}`)}
          </button>
        ))}
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center justify-between rounded-2xl border border-berry/25 bg-berry-soft px-4 py-3 text-xs font-semibold text-berry"
        >
          <span>{error}</span>
          <button
            type="button"
            onClick={() => {
              void loadCoffees();
            }}
            className="cursor-pointer underline"
          >
            {t("app.retry")}
          </button>
        </div>
      )}

      {loading ? (
        <div className="flex items-center justify-center py-16 text-sm text-hazelnut">
          <Loader2 className="mr-2 h-5 w-5 animate-spin text-terracotta" />
          {t("app.loading")}
        </div>
      ) : coffees.length === 0 ? (
        <div className="rounded-3xl border border-dashed border-stone-border bg-white/70 p-12 text-center">
          <Coffee className="mx-auto h-10 w-10 text-hazelnut/60" aria-hidden="true" />
          <p className="mt-3 text-sm font-medium text-hazelnut">{emptyMessage}</p>
        </div>
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {coffees.map((coffee) => {
            const bagUrl = getStoragePublicUrl(coffee.bag_image_path);
            return (
              <Link
                key={coffee.id}
                to={`/coffees/${coffee.id}`}
                className="group flex flex-col overflow-hidden rounded-2xl border border-stone-border bg-white shadow-2xs transition-all hover:-translate-y-0.5 hover:border-hazelnut/50 hover:shadow-md"
              >
                <div className="relative h-44 w-full overflow-hidden bg-oat">
                  {bagUrl ? (
                    <img
                      src={bagUrl}
                      alt={`${coffee.origin} — ${coffee.roaster}`}
                      className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-105"
                    />
                  ) : (
                    <div className="flex h-full w-full flex-col items-center justify-center bg-linear-to-br from-oat to-crema-soft text-roast/60">
                      <Coffee className="h-10 w-10" aria-hidden="true" />
                    </div>
                  )}

                  <span
                    className={`absolute top-3 right-3 rounded-full border px-2.5 py-0.5 text-[11px] font-bold shadow-2xs ${
                      coffee.is_active
                        ? "border-sage/25 bg-sage-soft text-sage"
                        : "border-stone-border bg-white/90 text-hazelnut"
                    }`}
                  >
                    {coffee.is_active ? t("coffees.statusActive") : t("coffees.statusArchived")}
                  </span>
                </div>

                <div className="flex flex-1 flex-col justify-between p-5">
                  <div>
                    <p className="text-xs font-bold tracking-wide text-terracotta uppercase">
                      {coffee.roaster}
                    </p>
                    <h2 className="font-display mt-0.5 text-lg font-bold text-espresso group-hover:text-terracotta">
                      {coffee.origin}
                    </h2>
                    <p className="mt-1 text-xs font-medium text-hazelnut">
                      {coffee.varietal_or_process}
                    </p>
                  </div>

                  <div className="mt-4 flex items-center justify-between border-t border-stone-border/70 pt-3 text-xs text-hazelnut">
                    <span className="inline-flex items-center gap-1 tabular-nums">
                      <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
                      {formatDate(coffee.roast_date, language)}
                    </span>

                    <span className="inline-flex items-center gap-1.5 truncate">
                      <UserAvatar
                        displayName={coffee.created_by.display_name}
                        avatarUrl={coffee.created_by.avatar_url}
                        size="sm"
                      />
                      <span className="max-w-24 truncate font-medium">
                        {coffee.created_by.display_name}
                      </span>
                    </span>
                  </div>
                </div>
              </Link>
            );
          })}
        </div>
      )}

      <CoffeeFormModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onSaved={() => {
          void loadCoffees();
        }}
      />
    </div>
  );
}
