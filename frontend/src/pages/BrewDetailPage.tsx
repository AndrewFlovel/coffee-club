import {
  ArrowLeft,
  Calendar,
  Coffee,
  CupSoda,
  Edit3,
  Loader2,
  Milk,
  Scale,
  Trash2,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";

import { apiClient } from "../api/client";
import type { BrewRoundDetailOut, CoffeeOut } from "../api/types";
import { BrewFormModal } from "../components/BrewFormModal";
import { GuidedTastingPanel } from "../components/GuidedTastingPanel";
import { StarRatingDisplay } from "../components/StarRating";
import { UserAvatar } from "../components/UserAvatar";
import { useApp } from "../contexts/AppContext";
import { getStoragePublicUrl } from "../lib/supabase";
import { formatDate, formatNumber } from "../utils/format";

export function BrewDetailPage() {
  const { brewId } = useParams<{ brewId: string }>();
  const navigate = useNavigate();
  const { t } = useTranslation();
  const {
    profile,
    language,
    grindSizeLabel,
    milkTypeLabel,
    realtimeTicks,
    activeGroup,
    canTaste,
    isGroupOwnerOrAdmin,
    isActiveGroupArchived,
  } = useApp();

  const [brew, setBrew] = useState<BrewRoundDetailOut | null>(null);
  const [coffees, setCoffees] = useState<CoffeeOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editModalOpen, setEditModalOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);

  const loadBrew = useCallback(async () => {
    if (!brewId) return;
    setError(null);
    setLoading(true);
    try {
      const [brewDetail, coffeeList] = await Promise.all([
        apiClient.getBrewDetail(brewId),
        apiClient.listCoffees(),
      ]);
      setBrew(brewDetail);
      setCoffees(coffeeList);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error");
    } finally {
      setLoading(false);
    }
  }, [brewId]);

  useEffect(() => {
    void loadBrew();
  }, [loadBrew, realtimeTicks.brews, realtimeTicks.tastings, activeGroup?.id]);

  const myTasting = useMemo(() => {
    if (!brew || !profile) return null;
    return brew.tastings.find((item) => item.taster.id === profile.id) ?? null;
  }, [brew, profile]);

  const coffee = useMemo(() => {
    if (!brew) return null;
    return coffees.find((item) => item.id === brew.coffee_id) ?? null;
  }, [brew, coffees]);

  if (loading && !brew) {
    return (
      <div className="flex items-center justify-center py-16 text-sm text-hazelnut">
        <Loader2 className="mr-2 h-5 w-5 animate-spin text-terracotta" />
        {t("app.loading")}
      </div>
    );
  }

  if (!brew) {
    return (
      <div className="space-y-4">
        <Link
          to="/brews"
          className="inline-flex items-center gap-1.5 text-sm font-semibold text-hazelnut hover:text-espresso"
        >
          <ArrowLeft className="h-4 w-4" />
          {t("brews.backToBrews")}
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

  const canEditBrew = brew.can_edit && !isActiveGroupArchived;
  const canDeleteBrew = brew.can_delete && !isActiveGroupArchived;
  const brewPhotoUrl = getStoragePublicUrl(brew.brew_image_path);

  const handleModerateDeleteTasting = async (tastingId: string, tasterName: string) => {
    if (!window.confirm(t("tastings.moderateDeleteConfirm", { name: tasterName }))) return;
    setError(null);
    try {
      await apiClient.moderateDeleteTasting(brew.id, tastingId);
      await loadBrew();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error");
    }
  };

  const handleDeleteBrew = async () => {
    if (!window.confirm(t("brews.deleteConfirm"))) return;
    setDeleting(true);
    try {
      await apiClient.deleteBrew(brew.id);
      navigate("/brews");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error");
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="space-y-6">
      <Link
        to="/brews"
        className="inline-flex items-center gap-1.5 text-sm font-semibold text-hazelnut hover:text-espresso"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("brews.backToBrews")}
      </Link>

      <section className="overflow-hidden rounded-3xl border border-stone-border bg-white p-6 shadow-xs sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-6">
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="font-display text-2xl font-bold text-espresso sm:text-3xl">
                {brew.method_name}
              </h1>
              <span className="inline-flex items-center gap-1 rounded-full border border-crema/40 bg-crema-soft px-3 py-1 text-sm font-extrabold tabular-nums text-roast">
                <Scale className="h-4 w-4 text-terracotta" aria-hidden="true" />
                {brew.dose_yield_ratio}
              </span>
              {brew.with_milk_or_other && brew.drink_preparation && (
                <span className="inline-flex items-center gap-1.5 rounded-full border border-terracotta/25 bg-terracotta/10 px-3 py-1 text-xs font-bold text-terracotta-dark">
                  <Milk className="h-3.5 w-3.5" aria-hidden="true" />
                  {brew.drink_preparation}
                </span>
              )}
              {brew.with_milk_or_other && brew.milk_type && milkTypeLabel(brew.milk_type) && (
                <span className="rounded-full border border-stone-border bg-parchment px-2.5 py-1 text-xs font-semibold text-roast">
                  {milkTypeLabel(brew.milk_type)}
                </span>
              )}
            </div>

            {coffee && (
              <Link
                to={`/coffees/${coffee.id}`}
                className="inline-flex items-center gap-1.5 text-sm font-semibold text-terracotta hover:underline"
              >
                <Coffee className="h-4 w-4" aria-hidden="true" />
                {coffee.origin} — {coffee.roaster} ({coffee.varietal_or_process})
              </Link>
            )}

            <div className="flex flex-wrap items-center gap-4 text-xs text-hazelnut">
              <span className="inline-flex items-center gap-1.5">
                <Calendar className="h-4 w-4 text-terracotta" aria-hidden="true" />
                {formatDate(brew.brew_date, language)}
              </span>
              <span>
                {t("brews.grindSize")}:{" "}
                <strong className="text-espresso">{grindSizeLabel(brew.grind_size)}</strong>
              </span>
              <span className="tabular-nums">
                {t("brews.dose")}:{" "}
                <strong className="text-espresso">
                  {formatNumber(brew.dose_grams, language)} g
                </strong>
              </span>
              <span className="tabular-nums">
                {t("brews.yield")}:{" "}
                <strong className="text-espresso">
                  {formatNumber(brew.yield_grams, language)} g
                </strong>
              </span>
            </div>

            <div className="flex items-center gap-2 pt-1 text-xs text-hazelnut">
              <UserAvatar
                displayName={brew.logged_by.display_name}
                avatarUrl={brew.logged_by.avatar_url}
                size="sm"
              />
              <span>{t("brews.loggedBy", { name: brew.logged_by.display_name })}</span>
            </div>
          </div>

          <div className="flex flex-col items-end gap-3">
            {brewPhotoUrl && (
              <img
                src={brewPhotoUrl}
                alt={brew.method_name}
                className="h-28 w-28 rounded-2xl border border-stone-border object-cover shadow-2xs"
              />
            )}

            <div className="flex flex-wrap items-center gap-2.5 rounded-2xl border border-stone-border bg-parchment/70 px-4 py-2.5">
              <span
                data-testid="live-cup-counter"
                className="inline-flex items-center gap-1.5 text-sm font-bold tabular-nums text-espresso"
              >
                <CupSoda className="h-4 w-4 text-terracotta" aria-hidden="true" />
                {t("brews.totalCups", { count: brew.total_cups })}
              </span>
              <span className="text-stone-border">·</span>
              <span className="text-xs font-semibold text-hazelnut">
                {t("brews.tastingsCount", { count: brew.tasting_count })}
              </span>
              <span className="text-stone-border">·</span>
              <StarRatingDisplay
                rating={brew.average_rating}
                lang={language}
                emptyLabel={t("brews.noRatings")}
                size="md"
              />
            </div>

            {(canEditBrew || canDeleteBrew) && (
              <div className="flex items-center gap-2">
                {canEditBrew && (
                  <button
                    type="button"
                    onClick={() => setEditModalOpen(true)}
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-stone-border bg-white px-3 py-1.5 text-xs font-semibold text-espresso hover:bg-oat"
                  >
                    <Edit3 className="h-3.5 w-3.5" />
                    {t("app.edit")}
                  </button>
                )}
                {canDeleteBrew && (
                  <button
                    type="button"
                    disabled={deleting}
                    onClick={() => {
                      void handleDeleteBrew();
                    }}
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-berry/25 bg-white px-3 py-1.5 text-xs font-semibold text-berry hover:bg-berry-soft"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    {t("app.delete")}
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      </section>

      {error && (
        <p
          role="alert"
          className="rounded-2xl border border-berry/25 bg-berry-soft px-4 py-3 text-xs font-semibold text-berry"
        >
          {error}
        </p>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        <div className="lg:col-span-7">
          {canTaste ? (
            <GuidedTastingPanel
              brewId={brew.id}
              existingTasting={myTasting}
              onTastingSaved={() => {
                void loadBrew();
              }}
              onTastingDeleted={() => {
                void loadBrew();
              }}
            />
          ) : (
            <section className="rounded-3xl border border-dashed border-stone-border bg-white/80 p-8 text-center">
              <h2 className="font-display text-xl font-bold text-espresso">
                {t("tastings.sectionTitle")}
              </h2>
              <p className="mt-2 text-sm text-hazelnut">
                {isActiveGroupArchived
                  ? t("tastings.cannotTasteArchivedHint")
                  : t("tastings.cannotTasteRoleHint")}
              </p>
            </section>
          )}
        </div>

        <section className="space-y-4 rounded-3xl border border-stone-border bg-white p-6 shadow-xs lg:col-span-5">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-xl font-bold text-espresso">
              {t("tastings.groupTastingsTitle")}
            </h2>
            <span className="rounded-full bg-oat px-2.5 py-0.5 text-xs font-bold tabular-nums text-roast">
              {brew.tastings.length}
            </span>
          </div>

          {brew.tastings.length === 0 ? (
            <p className="rounded-2xl border border-dashed border-stone-border py-10 text-center text-sm text-hazelnut">
              {t("tastings.groupTastingsEmpty")}
            </p>
          ) : (
            <div className="space-y-3">
              {brew.tastings.map((tasting) => {
                const isMine = tasting.taster.id === profile?.id;
                return (
                  <article
                    key={tasting.id}
                    className={`rounded-2xl border p-4 ${
                      isMine
                        ? "border-terracotta/35 bg-crema-soft/45"
                        : "border-stone-border bg-parchment/40"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <UserAvatar
                          displayName={tasting.taster.display_name}
                          avatarUrl={tasting.taster.avatar_url}
                          size="sm"
                        />
                        <span className="text-sm font-bold text-espresso">
                          {tasting.taster.display_name}
                        </span>
                        {isMine && (
                          <span className="rounded-full bg-terracotta px-2 py-0.5 text-[10px] font-bold text-white">
                            {t("tastings.yourTastingBadge")}
                          </span>
                        )}
                      </div>

                      <div className="flex items-center gap-2">
                        <span className="rounded-full bg-white px-2 py-0.5 text-xs font-semibold tabular-nums text-hazelnut">
                          {t("brews.totalCups", { count: tasting.cup_count })}
                        </span>
                        <StarRatingDisplay rating={tasting.rating} lang={language} />
                      </div>
                    </div>

                    {tasting.flavor_notes.length > 0 && (
                      <div className="mt-2.5 flex flex-wrap gap-1.5">
                        {tasting.flavor_notes.map((note) => (
                          <span
                            key={note}
                            className="rounded-full border border-stone-border bg-white px-2.5 py-0.5 text-[11px] font-semibold text-roast"
                          >
                            {note}
                          </span>
                        ))}
                      </div>
                    )}

                    {tasting.comments && (
                      <p className="mt-2.5 text-xs leading-relaxed text-espresso/90">
                        {tasting.comments}
                      </p>
                    )}

                    {!isMine && isGroupOwnerOrAdmin && !isActiveGroupArchived && (
                      <div className="mt-3 flex justify-end border-t border-stone-border/60 pt-2">
                        <button
                          type="button"
                          onClick={() => {
                            void handleModerateDeleteTasting(
                              tasting.id,
                              tasting.taster.display_name,
                            );
                          }}
                          className="inline-flex cursor-pointer items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-semibold text-berry hover:bg-berry-soft"
                        >
                          <Trash2 className="h-3 w-3" aria-hidden="true" />
                          {t("tastings.moderateDeleteButton")}
                        </button>
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          )}
        </section>
      </div>

      <BrewFormModal
        open={editModalOpen}
        coffees={coffees}
        initialBrew={brew}
        onClose={() => setEditModalOpen(false)}
        onSaved={() => {
          void loadBrew();
        }}
      />
    </div>
  );
}
