import {
  Archive,
  ArchiveRestore,
  ArrowLeft,
  Calendar,
  Coffee,
  Edit3,
  Flame,
  Loader2,
  Milk,
  Search,
  Trash2,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";

import { ApiClientError, apiClient } from "../api/client";
import type { CoffeeDetailOut, CoffeeOut, GrindSize } from "../api/types";
import { BrewFormModal } from "../components/BrewFormModal";
import { CoffeeFormModal } from "../components/CoffeeFormModal";
import { StarRatingDisplay } from "../components/StarRating";
import { UserAvatar } from "../components/UserAvatar";
import { useApp } from "../contexts/AppContext";
import { getStoragePublicUrl } from "../lib/supabase";
import { formatDate, formatNumber } from "../utils/format";

export function CoffeeDetailPage() {
  const { coffeeId } = useParams<{ coffeeId: string }>();
  const navigate = useNavigate();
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

  const [detail, setDetail] = useState<CoffeeDetailOut | null>(null);
  const [allCoffees, setAllCoffees] = useState<CoffeeOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [conflictMessage, setConflictMessage] = useState<string | null>(null);
  const [mutating, setMutating] = useState(false);

  const [searchInput, setSearchInput] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [methodFilter, setMethodFilter] = useState("");
  const [grindFilter, setGrindFilter] = useState<GrindSize | "">("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");

  const [editModalOpen, setEditModalOpen] = useState(false);
  const [brewModalOpen, setBrewModalOpen] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(searchInput.trim());
    }, 250);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const loadDetail = useCallback(async () => {
    if (!coffeeId) return;
    setError(null);
    setLoading(true);
    try {
      const [fetchedDetail, coffeesList] = await Promise.all([
        apiClient.getCoffeeDetail(coffeeId, {
          search: debouncedSearch || undefined,
          method_name: methodFilter || undefined,
          grind_size: grindFilter || undefined,
          from_date: fromDate || undefined,
          to_date: toDate || undefined,
        }),
        apiClient.listCoffees(),
      ]);
      setDetail(fetchedDetail);
      setAllCoffees(coffeesList);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error");
    } finally {
      setLoading(false);
    }
  }, [coffeeId, debouncedSearch, methodFilter, grindFilter, fromDate, toDate]);

  useEffect(() => {
    void loadDetail();
  }, [
    loadDetail,
    realtimeTicks.coffees,
    realtimeTicks.brews,
    realtimeTicks.tastings,
    activeGroup?.id,
  ]);

  if (loading && !detail) {
    return (
      <div className="flex items-center justify-center py-16 text-sm text-hazelnut">
        <Loader2 className="mr-2 h-5 w-5 animate-spin text-terracotta" />
        {t("app.loading")}
      </div>
    );
  }

  if (!detail) {
    return (
      <div className="space-y-4">
        <Link
          to="/coffees"
          className="inline-flex items-center gap-1.5 text-sm font-semibold text-hazelnut hover:text-espresso"
        >
          <ArrowLeft className="h-4 w-4" />
          {t("coffees.backToCoffees")}
        </Link>
        {error && (
          <p
            role="alert"
            className="rounded-2xl border border-berry/25 bg-berry-soft p-4 text-sm font-semibold text-berry"
          >
            {error}
          </p>
        )}
      </div>
    );
  }

  const canEditCoffee = detail.can_edit && !isActiveGroupArchived;
  const bagUrl = getStoragePublicUrl(detail.bag_image_path);
  const hasFilters = Boolean(
    searchInput.trim() || methodFilter || grindFilter || fromDate || toDate,
  );

  const handleToggleActive = async () => {
    setMutating(true);
    setConflictMessage(null);
    try {
      await apiClient.updateCoffee(detail.id, { is_active: !detail.is_active });
      await loadDetail();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error");
    } finally {
      setMutating(false);
    }
  };

  const handleDelete = async () => {
    if (!window.confirm(t("coffees.deleteConfirm"))) return;
    setMutating(true);
    setError(null);
    setConflictMessage(null);
    try {
      await apiClient.deleteCoffee(detail.id);
      navigate("/coffees");
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 409) {
        setConflictMessage(err.message || t("coffees.conflictArchivePrompt"));
      } else {
        setError(err instanceof Error ? err.message : "Error");
      }
    } finally {
      setMutating(false);
    }
  };

  const clearFilters = () => {
    setSearchInput("");
    setDebouncedSearch("");
    setMethodFilter("");
    setGrindFilter("");
    setFromDate("");
    setToDate("");
  };

  return (
    <div className="space-y-6">
      <Link
        to="/coffees"
        className="inline-flex items-center gap-1.5 text-sm font-semibold text-hazelnut hover:text-espresso"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("coffees.backToCoffees")}
      </Link>

      <section className="overflow-hidden rounded-3xl border border-stone-border bg-white shadow-xs">
        <div className="grid md:grid-cols-12">
          <div className="min-h-56 bg-oat md:col-span-4">
            {bagUrl ? (
              <img
                src={bagUrl}
                alt={`${detail.origin} — ${detail.roaster}`}
                className="h-full w-full object-cover"
              />
            ) : (
              <div className="flex h-full min-h-56 items-center justify-center bg-linear-to-br from-oat to-crema-soft text-roast/50">
                <Coffee className="h-14 w-14" aria-hidden="true" />
              </div>
            )}
          </div>

          <div className="flex flex-col justify-between p-6 sm:p-8 md:col-span-8">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span
                  className={`rounded-full border px-2.5 py-0.5 text-xs font-bold ${
                    detail.is_active
                      ? "border-sage/25 bg-sage-soft text-sage"
                      : "border-stone-border bg-oat text-hazelnut"
                  }`}
                >
                  {detail.is_active ? t("coffees.statusActive") : t("coffees.statusArchived")}
                </span>
                <span className="rounded-full bg-crema-soft px-2.5 py-0.5 text-xs font-semibold text-roast">
                  {t("coffees.brewCount", { count: detail.brew_count })}
                </span>
              </div>

              <p className="mt-3 text-xs font-bold tracking-wider text-terracotta uppercase">
                {detail.roaster}
              </p>
              <h1 className="font-display mt-0.5 text-2xl font-bold text-espresso sm:text-3xl">
                {detail.origin}
              </h1>
              <p className="mt-1 text-sm font-medium text-hazelnut">
                {detail.varietal_or_process}
              </p>

              <div className="mt-4 flex flex-wrap items-center gap-4 text-xs text-hazelnut">
                <span className="inline-flex items-center gap-1.5">
                  <Calendar className="h-4 w-4 text-terracotta" aria-hidden="true" />
                  {t("coffees.roastDate")}:{" "}
                  <strong className="text-espresso">
                    {formatDate(detail.roast_date, language)}
                  </strong>
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <UserAvatar
                    displayName={detail.created_by.display_name}
                    avatarUrl={detail.created_by.avatar_url}
                    size="sm"
                  />
                  {t("coffees.createdBy", { name: detail.created_by.display_name })}
                </span>
              </div>
            </div>

            <div className="mt-6 flex flex-wrap items-center gap-2.5 border-t border-stone-border pt-4">
              <button
                type="button"
                disabled={!canCreateBrew}
                onClick={() => setBrewModalOpen(true)}
                className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-terracotta px-4 py-2 text-xs font-semibold text-white shadow-2xs transition-colors hover:bg-terracotta-dark disabled:cursor-not-allowed disabled:opacity-55"
              >
                <Flame className="h-3.5 w-3.5" aria-hidden="true" />
                {t("coffees.logBrewForCoffee")}
              </button>

              {canEditCoffee && (
                <>
                  <button
                    type="button"
                    disabled={mutating}
                    onClick={() => setEditModalOpen(true)}
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-stone-border bg-white px-3.5 py-2 text-xs font-semibold text-espresso hover:bg-oat"
                  >
                    <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />
                    {t("app.edit")}
                  </button>

                  <button
                    type="button"
                    disabled={mutating}
                    onClick={() => {
                      void handleToggleActive();
                    }}
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-stone-border bg-white px-3.5 py-2 text-xs font-semibold text-espresso hover:bg-oat"
                  >
                    {detail.is_active ? (
                      <>
                        <Archive className="h-3.5 w-3.5" aria-hidden="true" />
                        {t("coffees.archiveAction")}
                      </>
                    ) : (
                      <>
                        <ArchiveRestore className="h-3.5 w-3.5" aria-hidden="true" />
                        {t("coffees.reactivateAction")}
                      </>
                    )}
                  </button>

                  <button
                    type="button"
                    disabled={mutating}
                    onClick={() => {
                      void handleDelete();
                    }}
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-berry/25 bg-white px-3.5 py-2 text-xs font-semibold text-berry hover:bg-berry-soft"
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    {t("coffees.deleteAction")}
                  </button>
                </>
              )}
            </div>
          </div>
        </div>
      </section>

      {conflictMessage && (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-crema/45 bg-crema-soft px-5 py-4 text-xs text-roast"
        >
          <p className="font-semibold">{conflictMessage}</p>
          {detail.is_active && canEditCoffee && (
            <button
              type="button"
              disabled={mutating}
              onClick={() => {
                void handleToggleActive();
              }}
              className="cursor-pointer rounded-xl bg-espresso px-3.5 py-2 text-xs font-semibold text-parchment hover:bg-roast"
            >
              {t("coffees.archiveNowButton")}
            </button>
          )}
        </div>
      )}

      {error && (
        <p
          role="alert"
          className="rounded-2xl border border-berry/25 bg-berry-soft px-4 py-3 text-xs font-semibold text-berry"
        >
          {error}
        </p>
      )}

      <section className="space-y-4 rounded-3xl border border-stone-border bg-white p-6 shadow-2xs">
        <div>
          <h2 className="font-display text-xl font-bold text-espresso">
            {t("coffees.participatedTitle")}
          </h2>
          <p className="mt-0.5 text-xs text-hazelnut">{t("coffees.participatedSubtitle")}</p>
        </div>

        <div className="grid gap-3 rounded-2xl border border-stone-border bg-parchment/50 p-3.5 sm:grid-cols-2 lg:grid-cols-5">
          <div className="relative sm:col-span-2 lg:col-span-2">
            <Search
              className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-hazelnut"
              aria-hidden="true"
            />
            <input
              type="search"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder={t("coffees.filters.searchPlaceholder")}
              aria-label={t("coffees.filters.searchPlaceholder")}
              className="w-full rounded-xl border border-stone-border bg-white py-2 pr-3 pl-9 text-xs text-espresso focus:border-terracotta focus:outline-none"
            />
          </div>

          <select
            value={methodFilter}
            onChange={(e) => setMethodFilter(e.target.value)}
            aria-label={t("brews.method")}
            className="rounded-xl border border-stone-border bg-white px-3 py-2 text-xs text-espresso focus:border-terracotta focus:outline-none"
          >
            <option value="">{t("coffees.filters.allMethods")}</option>
            {detail.filters.available_methods.map((method) => (
              <option key={method} value={method}>
                {method}
              </option>
            ))}
          </select>

          <select
            value={grindFilter}
            onChange={(e) => setGrindFilter(e.target.value as GrindSize | "")}
            aria-label={t("brews.grindSize")}
            className="rounded-xl border border-stone-border bg-white px-3 py-2 text-xs text-espresso focus:border-terracotta focus:outline-none"
          >
            <option value="">{t("coffees.filters.allGrinds")}</option>
            {detail.filters.available_grind_sizes.map((size) => (
              <option key={size} value={size}>
                {grindSizeLabel(size)}
              </option>
            ))}
          </select>

          <div className="flex items-center gap-1.5 sm:col-span-2 lg:col-span-1">
            <input
              type="date"
              value={fromDate}
              min={detail.filters.date_range.min_date ?? undefined}
              max={detail.filters.date_range.max_date ?? undefined}
              onChange={(e) => setFromDate(e.target.value)}
              aria-label={t("coffees.filters.fromDate")}
              className="w-full rounded-xl border border-stone-border bg-white px-2 py-2 text-[11px] text-espresso focus:border-terracotta focus:outline-none"
            />
            <input
              type="date"
              value={toDate}
              min={detail.filters.date_range.min_date ?? undefined}
              max={detail.filters.date_range.max_date ?? undefined}
              onChange={(e) => setToDate(e.target.value)}
              aria-label={t("coffees.filters.toDate")}
              className="w-full rounded-xl border border-stone-border bg-white px-2 py-2 text-[11px] text-espresso focus:border-terracotta focus:outline-none"
            />
          </div>
        </div>

        {hasFilters && (
          <div className="flex justify-end">
            <button
              type="button"
              onClick={clearFilters}
              className="cursor-pointer text-xs font-semibold text-terracotta hover:underline"
            >
              {t("app.clearFilters")}
            </button>
          </div>
        )}

        {detail.participated_brews.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-stone-border py-10 text-center text-sm text-hazelnut">
            {hasFilters ? t("coffees.participatedFilteredEmpty") : t("coffees.participatedEmpty")}
          </p>
        ) : (
          <div className="divide-y divide-stone-border">
            {detail.participated_brews.map((brew) => (
              <Link
                key={brew.id}
                to={`/brews/${brew.id}`}
                className="flex flex-wrap items-center justify-between gap-4 py-3.5 transition-colors hover:bg-parchment/50"
              >
                <div className="space-y-0.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-bold text-espresso">{brew.method_name}</span>
                    <span className="rounded-full bg-crema-soft px-2 py-0.5 text-xs font-bold tabular-nums text-roast">
                      {brew.dose_yield_ratio}
                    </span>
                    {brew.with_milk_or_other && brew.drink_preparation && (
                      <span className="inline-flex items-center gap-1 rounded-full border border-terracotta/25 bg-terracotta/10 px-2 py-0.5 text-xs font-semibold text-terracotta-dark">
                        <Milk className="h-3 w-3" aria-hidden="true" />
                        {brew.drink_preparation}
                        {brew.milk_type && milkTypeLabel(brew.milk_type)
                          ? ` · ${milkTypeLabel(brew.milk_type)}`
                          : ""}
                      </span>
                    )}
                    <span className="text-xs text-hazelnut">
                      {grindSizeLabel(brew.grind_size)}
                    </span>
                  </div>
                  <p className="text-xs text-hazelnut tabular-nums">
                    {formatDate(brew.brew_date, language)} ·{" "}
                    {formatNumber(brew.dose_grams, language)} g →{" "}
                    {formatNumber(brew.yield_grams, language)} g
                  </p>
                </div>

                <div className="flex items-center gap-4 text-xs">
                  <span className="font-semibold text-hazelnut">
                    {t("brews.totalCups", { count: brew.total_cups })}
                  </span>
                  <StarRatingDisplay
                    rating={brew.average_rating}
                    lang={language}
                    emptyLabel={t("brews.noRatings")}
                  />
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>

      <CoffeeFormModal
        open={editModalOpen}
        initialCoffee={detail}
        onClose={() => setEditModalOpen(false)}
        onSaved={() => {
          void loadDetail();
        }}
      />

      <BrewFormModal
        open={brewModalOpen}
        coffees={allCoffees.length > 0 ? allCoffees : [detail]}
        defaultCoffeeId={detail.id}
        onClose={() => setBrewModalOpen(false)}
        onSaved={(newBrew) => {
          navigate(`/brews/${newBrew.id}`);
        }}
      />
    </div>
  );
}
