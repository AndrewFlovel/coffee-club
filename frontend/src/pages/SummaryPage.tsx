import { Award, Coffee, CupSoda, Flame, Loader2, Sparkles } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { apiClient } from "../api/client";
import type { GroupSummaryOut } from "../api/types";
import { StarRatingDisplay } from "../components/StarRating";
import { UserAvatar } from "../components/UserAvatar";
import { useApp } from "../contexts/AppContext";
import { getStoragePublicUrl } from "../lib/supabase";
import { formatNumber, todayIsoDate } from "../utils/format";

type DatePreset = "allTime" | "last7Days" | "last30Days" | "thisMonth";

function isoDaysAgo(days: number): string {
  const d = new Date();
  d.setDate(d.getDate() - days);
  const year = d.getFullYear();
  const month = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function firstOfMonthIso(): string {
  const d = new Date();
  const year = d.getFullYear();
  const month = String(d.getMonth() + 1).padStart(2, "0");
  return `${year}-${month}-01`;
}

export function SummaryPage() {
  const { t } = useTranslation();
  const { language, realtimeTicks, activeGroup } = useApp();

  const [preset, setPreset] = useState<DatePreset | null>("allTime");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [summary, setSummary] = useState<GroupSummaryOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const applyPreset = (next: DatePreset) => {
    setPreset(next);
    if (next === "allTime") {
      setFromDate("");
      setToDate("");
    } else if (next === "last7Days") {
      setFromDate(isoDaysAgo(6));
      setToDate(todayIsoDate());
    } else if (next === "last30Days") {
      setFromDate(isoDaysAgo(29));
      setToDate(todayIsoDate());
    } else {
      setFromDate(firstOfMonthIso());
      setToDate(todayIsoDate());
    }
  };

  const loadSummary = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const data = await apiClient.getGroupSummary({
        from_date: fromDate || undefined,
        to_date: toDate || undefined,
      });
      setSummary(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error");
    } finally {
      setLoading(false);
    }
  }, [fromDate, toDate]);

  useEffect(() => {
    void loadSummary();
  }, [
    loadSummary,
    realtimeTicks.coffees,
    realtimeTicks.brews,
    realtimeTicks.tastings,
    activeGroup?.id,
  ]);

  const maxUserCups = summary?.cups_per_user[0]?.total_cups ?? 1;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-espresso sm:text-3xl">
          {t("summary.title")}
        </h1>
        <p className="mt-1 text-sm text-hazelnut">{t("summary.subtitle")}</p>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-stone-border bg-white p-3.5 shadow-2xs">
        <div className="flex flex-wrap gap-1.5">
          {(["allTime", "last7Days", "last30Days", "thisMonth"] as const).map((key) => (
            <button
              key={key}
              type="button"
              onClick={() => applyPreset(key)}
              className={`cursor-pointer rounded-xl px-3 py-1.5 text-xs font-semibold transition-colors ${
                preset === key
                  ? "bg-espresso text-parchment"
                  : "bg-oat/70 text-hazelnut hover:text-espresso"
              }`}
            >
              {t(`summary.presets.${key}`)}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <label className="inline-flex items-center gap-1.5 font-semibold text-hazelnut">
            <span>{t("summary.fromDate")}</span>
            <input
              type="date"
              value={fromDate}
              onChange={(e) => {
                setPreset(null);
                setFromDate(e.target.value);
              }}
              className="rounded-xl border border-stone-border bg-parchment/40 px-2.5 py-1.5 text-xs text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
            />
          </label>
          <label className="inline-flex items-center gap-1.5 font-semibold text-hazelnut">
            <span>{t("summary.toDate")}</span>
            <input
              type="date"
              value={toDate}
              onChange={(e) => {
                setPreset(null);
                setToDate(e.target.value);
              }}
              className="rounded-xl border border-stone-border bg-parchment/40 px-2.5 py-1.5 text-xs text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
            />
          </label>
        </div>
      </div>

      {error && (
        <p
          role="alert"
          className="rounded-2xl border border-berry/25 bg-berry-soft px-4 py-3 text-xs font-semibold text-berry"
        >
          {error}
        </p>
      )}

      {loading && !summary ? (
        <div className="flex items-center justify-center py-16 text-sm text-hazelnut">
          <Loader2 className="mr-2 h-5 w-5 animate-spin text-terracotta" />
          {t("app.loading")}
        </div>
      ) : (
        summary && (
          <>
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="rounded-2xl border border-stone-border bg-white p-5 shadow-2xs">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-hazelnut">
                    {t("summary.kpis.totalCups")}
                  </span>
                  <CupSoda className="h-5 w-5 text-terracotta" aria-hidden="true" />
                </div>
                <p className="font-display mt-2 text-3xl font-bold tabular-nums text-espresso">
                  {formatNumber(summary.total_cups, language)}
                </p>
              </div>

              <div className="rounded-2xl border border-stone-border bg-white p-5 shadow-2xs">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-hazelnut">
                    {t("summary.kpis.totalBrews")}
                  </span>
                  <Flame className="h-5 w-5 text-crema" aria-hidden="true" />
                </div>
                <p className="font-display mt-2 text-3xl font-bold tabular-nums text-espresso">
                  {formatNumber(summary.total_brews, language)}
                </p>
              </div>

              <div className="rounded-2xl border border-stone-border bg-white p-5 shadow-2xs">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-hazelnut">
                    {t("summary.kpis.totalTastings")}
                  </span>
                  <Sparkles className="h-5 w-5 text-sage" aria-hidden="true" />
                </div>
                <p className="font-display mt-2 text-3xl font-bold tabular-nums text-espresso">
                  {formatNumber(summary.total_tastings, language)}
                </p>
              </div>
            </div>

            <div className="grid gap-6 lg:grid-cols-12">
              <section className="space-y-4 rounded-3xl border border-stone-border bg-white p-6 shadow-2xs lg:col-span-6">
                <h2 className="font-display text-xl font-bold text-espresso">
                  {t("summary.cupsPerUserTitle")}
                </h2>
                {summary.cups_per_user.length === 0 ? (
                  <p className="py-8 text-center text-sm text-hazelnut">
                    {t("summary.cupsPerUserEmpty")}
                  </p>
                ) : (
                  <div className="space-y-3.5">
                    {summary.cups_per_user.map((row) => {
                      const pct = Math.max(8, Math.round((row.total_cups / maxUserCups) * 100));
                      return (
                        <div key={row.user.id} className="space-y-1.5">
                          <div className="flex items-center justify-between gap-2 text-sm">
                            <span className="inline-flex items-center gap-2 font-semibold text-espresso">
                              <UserAvatar
                                displayName={row.user.display_name}
                                avatarUrl={row.user.avatar_url}
                                size="sm"
                              />
                              {row.user.display_name}
                            </span>
                            <span className="text-xs font-bold tabular-nums text-roast">
                              {t("summary.cupsUnit", { count: row.total_cups })} ·{" "}
                              <span className="font-normal text-hazelnut">
                                {t("summary.tastingsUnit", { count: row.tasting_count })}
                              </span>
                            </span>
                          </div>
                          <div className="h-2 overflow-hidden rounded-full bg-oat">
                            <div
                              className="h-full rounded-full bg-terracotta transition-all"
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>

              <section className="space-y-4 rounded-3xl border border-stone-border bg-white p-6 shadow-2xs lg:col-span-6">
                <h2 className="font-display text-xl font-bold text-espresso">
                  {t("summary.favoriteMethodsTitle")}
                </h2>
                {summary.favorite_methods.length === 0 ? (
                  <p className="py-8 text-center text-sm text-hazelnut">
                    {t("summary.favoriteMethodsEmpty")}
                  </p>
                ) : (
                  <div className="divide-y divide-stone-border">
                    {summary.favorite_methods.map((method, idx) => (
                      <div
                        key={method.method_name}
                        className="flex items-center justify-between py-3"
                      >
                        <div className="flex items-center gap-3">
                          <span className="flex h-7 w-7 items-center justify-center rounded-full bg-crema-soft text-xs font-extrabold tabular-nums text-roast">
                            {idx + 1}
                          </span>
                          <span className="font-bold text-espresso">{method.method_name}</span>
                        </div>
                        <div className="text-right text-xs tabular-nums">
                          <span className="font-bold text-espresso">
                            {t("summary.brewsUnit", { count: method.brew_count })}
                          </span>
                          <span className="ml-2 text-hazelnut">
                            ({t("summary.cupsUnit", { count: method.total_cups })})
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </div>

            <section className="space-y-4 rounded-3xl border border-stone-border bg-white p-6 shadow-2xs">
              <div className="flex items-center gap-2">
                <Award className="h-5 w-5 text-crema" aria-hidden="true" />
                <h2 className="font-display text-xl font-bold text-espresso">
                  {t("summary.topCoffeesTitle")}
                </h2>
              </div>

              {summary.top_rated_coffees.length === 0 ? (
                <p className="py-8 text-center text-sm text-hazelnut">
                  {t("summary.topCoffeesEmpty")}
                </p>
              ) : (
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {summary.top_rated_coffees.map((item) => {
                    const bagUrl = getStoragePublicUrl(item.bag_image_path);
                    return (
                      <Link
                        key={item.coffee_id}
                        to={`/coffees/${item.coffee_id}`}
                        className="flex items-center gap-3.5 rounded-2xl border border-stone-border bg-parchment/40 p-4 transition-colors hover:border-hazelnut/50 hover:bg-parchment"
                      >
                        {bagUrl ? (
                          <img
                            src={bagUrl}
                            alt={item.origin}
                            className="h-16 w-16 shrink-0 rounded-xl border border-stone-border object-cover"
                          />
                        ) : (
                          <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-xl border border-stone-border bg-oat text-roast/50">
                            <Coffee className="h-7 w-7" aria-hidden="true" />
                          </div>
                        )}

                        <div className="min-w-0 flex-1">
                          <p className="truncate text-[11px] font-bold tracking-wide text-terracotta uppercase">
                            {item.roaster}
                          </p>
                          <p className="font-display truncate text-base font-bold text-espresso">
                            {item.origin}
                          </p>
                          <p className="truncate text-xs text-hazelnut">
                            {item.varietal_or_process}
                          </p>
                          <div className="mt-1.5 flex items-center justify-between gap-2">
                            <StarRatingDisplay rating={item.average_rating} lang={language} />
                            <span className="text-[11px] font-semibold tabular-nums text-hazelnut">
                              {t("summary.cupsUnit", { count: item.total_cups })}
                            </span>
                          </div>
                        </div>
                      </Link>
                    );
                  })}
                </div>
              )}
            </section>
          </>
        )
      )}
    </div>
  );
}
