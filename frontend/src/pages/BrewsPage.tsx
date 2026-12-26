import { Calendar, CupSoda, Flame, Loader2, Milk, Plus } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { apiClient } from "../api/client";
import type { BrewRoundOut, CoffeeOut } from "../api/types";
import { BrewFormModal } from "../components/BrewFormModal";
import { StarRatingDisplay } from "../components/StarRating";
import { UserAvatar } from "../components/UserAvatar";
import { useApp } from "../contexts/AppContext";
import { getStoragePublicUrl } from "../lib/supabase";
import { formatDate, formatNumber } from "../utils/format";

export function BrewsPage() {
  const { t } = useTranslation();
  const {
    language,
    grindSizeLabel,
    milkTypeLabel,
    realtimeTicks,
    activeGroup,
    canCreateBrew,
    isActiveGroupArchived,
  } = useApp();

  const [brews, setBrews] = useState<BrewRoundOut[]>([]);
  const [coffees, setCoffees] = useState<CoffeeOut[]>([]);
  const [coffeeFilter, setCoffeeFilter] = useState("");
  const [dateFilter, setDateFilter] = useState("");
  const [milkFilter, setMilkFilter] = useState<"all" | "black" | "milk">("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const loadData = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const [brewList, coffeeList] = await Promise.all([
        apiClient.listBrews({
          coffee_id: coffeeFilter || undefined,
          brew_date: dateFilter || undefined,
          with_milk_or_other: milkFilter === "all" ? undefined : milkFilter === "milk",
        }),
        apiClient.listCoffees(),
      ]);
      setBrews(brewList);
      setCoffees(coffeeList);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error");
    } finally {
      setLoading(false);
    }
  }, [coffeeFilter, dateFilter, milkFilter]);

  useEffect(() => {
    void loadData();
  }, [
    loadData,
    realtimeTicks.brews,
    realtimeTicks.tastings,
    realtimeTicks.coffees,
    activeGroup?.id,
  ]);

  const coffeeById = useMemo(() => {
    const map = new Map<string, CoffeeOut>();
    for (const item of coffees) {
      map.set(item.id, item);
    }
    return map;
  }, [coffees]);

  const hasFilters = Boolean(coffeeFilter || dateFilter || milkFilter !== "all");

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-espresso sm:text-3xl">
            {t("brews.title")}
          </h1>
          <p className="mt-1 text-sm text-hazelnut">{t("brews.subtitle")}</p>
        </div>

        <div className="flex flex-col items-end gap-1">
          <button
            type="button"
            disabled={!canCreateBrew}
            onClick={() => setModalOpen(true)}
            className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-terracotta px-4 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-terracotta-dark disabled:cursor-not-allowed disabled:opacity-55"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            {t("brews.newBrew")}
          </button>
          {!canCreateBrew && (
            <p className="text-[11px] font-medium text-hazelnut">
              {isActiveGroupArchived ? t("roles.archivedReadOnly") : t("roles.needCoffeeBrewer")}
            </p>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-stone-border bg-white p-3.5 shadow-2xs">
        <select
          value={coffeeFilter}
          onChange={(e) => setCoffeeFilter(e.target.value)}
          aria-label={t("brews.filterByCoffee")}
          className="min-w-52 rounded-xl border border-stone-border bg-parchment/40 px-3 py-2 text-xs font-medium text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
        >
          <option value="">{t("brews.allCoffees")}</option>
          {coffees.map((c) => (
            <option key={c.id} value={c.id}>
              {c.origin} — {c.roaster}
            </option>
          ))}
        </select>

        <input
          type="date"
          value={dateFilter}
          onChange={(e) => setDateFilter(e.target.value)}
          aria-label={t("brews.filterByDate")}
          className="rounded-xl border border-stone-border bg-parchment/40 px-3 py-2 text-xs font-medium text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
        />

        <div className="inline-flex rounded-xl border border-stone-border bg-parchment/50 p-0.5">
          {(
            [
              ["all", "brews.filterAll"],
              ["black", "brews.filterBlack"],
              ["milk", "brews.filterMilkOrOther"],
            ] as const
          ).map(([key, labelKey]) => (
            <button
              key={key}
              type="button"
              onClick={() => setMilkFilter(key)}
              className={`cursor-pointer rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                milkFilter === key
                  ? "bg-espresso text-parchment shadow-2xs"
                  : "text-hazelnut hover:text-espresso"
              }`}
            >
              {t(labelKey)}
            </button>
          ))}
        </div>

        {hasFilters && (
          <button
            type="button"
            onClick={() => {
              setCoffeeFilter("");
              setDateFilter("");
              setMilkFilter("all");
            }}
            className="cursor-pointer text-xs font-semibold text-terracotta hover:underline"
          >
            {t("app.clearFilters")}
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

      {loading ? (
        <div className="flex items-center justify-center py-16 text-sm text-hazelnut">
          <Loader2 className="mr-2 h-5 w-5 animate-spin text-terracotta" />
          {t("app.loading")}
        </div>
      ) : brews.length === 0 ? (
        <div className="rounded-3xl border border-dashed border-stone-border bg-white/70 p-12 text-center">
          <Flame className="mx-auto h-10 w-10 text-hazelnut/60" aria-hidden="true" />
          <p className="mt-3 text-sm font-medium text-hazelnut">{t("brews.empty")}</p>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          {brews.map((brew) => {
            const coffee = coffeeById.get(brew.coffee_id);
            const photoUrl = getStoragePublicUrl(brew.brew_image_path);

            return (
              <Link
                key={brew.id}
                to={`/brews/${brew.id}`}
                className="group flex flex-col justify-between overflow-hidden rounded-2xl border border-stone-border bg-white p-5 shadow-2xs transition-all hover:-translate-y-0.5 hover:border-hazelnut/50 hover:shadow-md"
              >
                <div>
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-display text-lg font-bold text-espresso group-hover:text-terracotta">
                          {brew.method_name}
                        </span>
                        <span className="rounded-full border border-crema/35 bg-crema-soft px-2.5 py-0.5 text-xs font-extrabold tabular-nums text-roast">
                          {brew.dose_yield_ratio}
                        </span>
                        {brew.with_milk_or_other && brew.drink_preparation && (
                          <span className="inline-flex items-center gap-1 rounded-full border border-terracotta/25 bg-terracotta/10 px-2.5 py-0.5 text-xs font-semibold text-terracotta-dark">
                            <Milk className="h-3 w-3" aria-hidden="true" />
                            {brew.drink_preparation}
                            {brew.milk_type && milkTypeLabel(brew.milk_type)
                              ? ` · ${milkTypeLabel(brew.milk_type)}`
                              : ""}
                          </span>
                        )}
                      </div>
                      {coffee && (
                        <p className="mt-1 text-xs font-semibold text-hazelnut">
                          {coffee.origin} · <span className="text-terracotta">{coffee.roaster}</span>
                        </p>
                      )}
                    </div>

                    {photoUrl && (
                      <img
                        src={photoUrl}
                        alt={brew.method_name}
                        className="h-14 w-14 shrink-0 rounded-xl border border-stone-border object-cover"
                      />
                    )}
                  </div>

                  <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-hazelnut">
                    <span>
                      {t("brews.grindSize")}:{" "}
                      <strong className="text-espresso">{grindSizeLabel(brew.grind_size)}</strong>
                    </span>
                    <span className="tabular-nums">
                      {formatNumber(brew.dose_grams, language)} g →{" "}
                      {formatNumber(brew.yield_grams, language)} g
                    </span>
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-stone-border/70 pt-3.5 text-xs">
                  <div className="flex items-center gap-2 text-hazelnut">
                    <UserAvatar
                      displayName={brew.logged_by.display_name}
                      avatarUrl={brew.logged_by.avatar_url}
                      size="sm"
                    />
                    <span className="inline-flex items-center gap-1 tabular-nums">
                      <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
                      {formatDate(brew.brew_date, language)}
                    </span>
                  </div>

                  <div className="flex items-center gap-3">
                    <span className="inline-flex items-center gap-1 rounded-full bg-oat px-2.5 py-0.5 font-semibold tabular-nums text-roast">
                      <CupSoda className="h-3.5 w-3.5 text-terracotta" aria-hidden="true" />
                      {t("brews.totalCups", { count: brew.total_cups })}
                    </span>
                    <StarRatingDisplay
                      rating={brew.average_rating}
                      lang={language}
                      emptyLabel={t("brews.noRatings")}
                    />
                  </div>
                </div>
              </Link>
            );
          })}
        </div>
      )}

      <BrewFormModal
        open={modalOpen}
        coffees={coffees}
        defaultCoffeeId={coffeeFilter || undefined}
        onClose={() => setModalOpen(false)}
        onSaved={() => {
          void loadData();
        }}
      />
    </div>
  );
}
