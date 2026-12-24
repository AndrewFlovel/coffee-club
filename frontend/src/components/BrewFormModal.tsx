import { Loader2, Milk, Scale, Sparkles, X } from "lucide-react";
import { type FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { apiClient } from "../api/client";
import type { BrewRoundOut, CoffeeOut, GrindSize, MilkType } from "../api/types";
import { useApp } from "../contexts/AppContext";
import { computeDoseYieldRatioPreview, todayIsoDate } from "../utils/format";
import { ImageUploadField } from "./ImageUploadField";

interface BrewFormModalProps {
  open: boolean;
  coffees: CoffeeOut[];
  defaultCoffeeId?: string;
  initialBrew?: BrewRoundOut | null;
  onClose: () => void;
  onSaved: (brew: BrewRoundOut) => void;
}

export function BrewFormModal({
  open,
  coffees,
  defaultCoffeeId,
  initialBrew = null,
  onClose,
  onSaved,
}: BrewFormModalProps) {
  const { t } = useTranslation();
  const { meta, language } = useApp();
  const isEdit = Boolean(initialBrew);

  const [coffeeId, setCoffeeId] = useState("");
  const [brewDate, setBrewDate] = useState(todayIsoDate());
  const [methodName, setMethodName] = useState("");
  const [withMilkOrOther, setWithMilkOrOther] = useState(false);
  const [drinkPreparation, setDrinkPreparation] = useState("");
  const [milkType, setMilkType] = useState<MilkType | "">("");
  const [espressoDefaultsNotice, setEspressoDefaultsNotice] = useState(false);
  const [grindSize, setGrindSize] = useState<GrindSize>("medium_fine");
  const [doseGrams, setDoseGrams] = useState("15");
  const [yieldGrams, setYieldGrams] = useState("240");
  const [brewImagePath, setBrewImagePath] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const autoFilledEspressoRef = useRef(false);

  const quickMethods = useMemo(() => {
    if (withMilkOrOther) {
      return language === "en"
        ? ["Espresso", "Moka Pot", "AeroPress", "Cold Brew", "Hario V60"]
        : ["Espresso", "Cafetera Moka", "AeroPress", "Cold Brew", "Hario V60"];
    }
    return language === "en"
      ? ["Hario V60", "Espresso", "AeroPress", "Chemex", "Kalita Wave", "French Press"]
      : ["Hario V60", "Espresso", "AeroPress", "Chemex", "Kalita Wave", "Prensa Francesa"];
  }, [language, withMilkOrOther]);

  const milkDrinkOptions = useMemo(
    () => meta.drink_preparations.filter((item) => item.category === "milk"),
    [meta.drink_preparations],
  );
  const specialtyDrinkOptions = useMemo(
    () => meta.drink_preparations.filter((item) => item.category === "specialty"),
    [meta.drink_preparations],
  );

  useEffect(() => {
    if (!open) return;
    setError(null);
    setEspressoDefaultsNotice(false);
    autoFilledEspressoRef.current = false;
    if (initialBrew) {
      setCoffeeId(initialBrew.coffee_id);
      setBrewDate(initialBrew.brew_date);
      setMethodName(initialBrew.method_name);
      setWithMilkOrOther(Boolean(initialBrew.with_milk_or_other));
      setDrinkPreparation(initialBrew.drink_preparation ?? "");
      setMilkType(initialBrew.milk_type ?? "");
      setGrindSize(initialBrew.grind_size);
      setDoseGrams(String(initialBrew.dose_grams));
      setYieldGrams(String(initialBrew.yield_grams));
      setBrewImagePath(initialBrew.brew_image_path);
    } else {
      const firstActive = coffees.find((c) => c.is_active) ?? coffees[0];
      setCoffeeId(defaultCoffeeId ?? firstActive?.id ?? "");
      setBrewDate(todayIsoDate());
      setMethodName("");
      setWithMilkOrOther(false);
      setDrinkPreparation("");
      setMilkType("");
      setGrindSize("medium_fine");
      setDoseGrams("15");
      setYieldGrams("240");
      setBrewImagePath(null);
    }
  }, [open, initialBrew, defaultCoffeeId, coffees]);

  if (!open) return null;

  const ratioPreview = computeDoseYieldRatioPreview(doseGrams, yieldGrams);

  const handleToggleMilkOrOther = () => {
    const next = !withMilkOrOther;
    setWithMilkOrOther(next);
    if (next) {
      if (
        !initialBrew &&
        methodName.trim() === "" &&
        doseGrams === "15" &&
        yieldGrams === "240" &&
        grindSize === "medium_fine"
      ) {
        setMethodName("Espresso");
        setGrindSize("fine");
        setDoseGrams("18");
        setYieldGrams("36");
        autoFilledEspressoRef.current = true;
        setEspressoDefaultsNotice(true);
      }
    } else {
      setEspressoDefaultsNotice(false);
      if (
        !initialBrew &&
        autoFilledEspressoRef.current &&
        methodName === "Espresso" &&
        doseGrams === "18" &&
        yieldGrams === "36" &&
        grindSize === "fine"
      ) {
        setMethodName("");
        setGrindSize("medium_fine");
        setDoseGrams("15");
        setYieldGrams("240");
        autoFilledEspressoRef.current = false;
      }
    }
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setSaving(true);
    try {
      const payload = {
        coffee_id: coffeeId,
        brew_date: brewDate,
        method_name: methodName.trim(),
        with_milk_or_other: withMilkOrOther,
        drink_preparation: withMilkOrOther ? drinkPreparation.trim() : null,
        milk_type: withMilkOrOther && milkType ? milkType : null,
        grind_size: grindSize,
        dose_grams: Number(doseGrams),
        yield_grams: Number(yieldGrams),
        brew_image_path: brewImagePath,
      };
      const saved = initialBrew
        ? await apiClient.updateBrew(initialBrew.id, payload)
        : await apiClient.createBrew(payload);
      onSaved(saved);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="brew-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-espresso/45 p-4 backdrop-blur-xs"
    >
      <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-3xl border border-stone-border bg-white p-6 shadow-2xl">
        <div className="mb-5 flex items-center justify-between">
          <h2 id="brew-modal-title" className="font-display text-xl font-bold text-espresso">
            {isEdit ? t("brews.editBrew") : t("brews.newBrew")}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label={t("app.close")}
            className="cursor-pointer rounded-xl p-1.5 text-hazelnut hover:bg-oat hover:text-espresso"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <form
          onSubmit={(e) => {
            void handleSubmit(e);
          }}
          className="space-y-4"
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="sm:col-span-2">
              <label
                htmlFor="brew-coffee"
                className="mb-1 block text-sm font-semibold text-espresso"
              >
                {t("brews.coffee")}
              </label>
              <select
                id="brew-coffee"
                required
                value={coffeeId}
                onChange={(e) => setCoffeeId(e.target.value)}
                className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
              >
                <option value="" disabled>
                  {t("brews.form.selectCoffee")}
                </option>
                {coffees.map((coffee) => (
                  <option key={coffee.id} value={coffee.id}>
                    {coffee.origin} — {coffee.roaster}
                    {!coffee.is_active ? ` (${t("coffees.statusArchived")})` : ""}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="brew-date"
                className="mb-1 block text-sm font-semibold text-espresso"
              >
                {t("brews.brewDate")}
              </label>
              <input
                id="brew-date"
                type="date"
                required
                value={brewDate}
                onChange={(e) => setBrewDate(e.target.value)}
                className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="brew-grind"
                className="mb-1 block text-sm font-semibold text-espresso"
              >
                {t("brews.grindSize")}
              </label>
              <select
                id="brew-grind"
                value={grindSize}
                onChange={(e) => setGrindSize(e.target.value as GrindSize)}
                className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
              >
                {meta.grind_sizes.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex items-center justify-between gap-4 rounded-2xl border border-stone-border bg-parchment/55 px-4 py-3">
            <div className="min-w-0">
              <p className="inline-flex items-center gap-1.5 text-sm font-semibold text-espresso">
                <Milk className="h-4 w-4 text-terracotta" aria-hidden="true" />
                {t("brews.withMilkOrOther")}
              </p>
              <p className="mt-0.5 text-xs text-hazelnut">{t("brews.withMilkOrOtherHint")}</p>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={withMilkOrOther}
              aria-label={t("brews.withMilkOrOther")}
              onClick={handleToggleMilkOrOther}
              className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full border-2 border-transparent transition-colors focus:outline-none focus:ring-2 focus:ring-terracotta/40 ${
                withMilkOrOther ? "bg-terracotta" : "bg-stone-border"
              }`}
            >
              <span
                className={`inline-block h-5 w-5 transform rounded-full bg-white shadow-xs transition-transform ${
                  withMilkOrOther ? "translate-x-5" : "translate-x-0"
                }`}
              />
            </button>
          </div>

          {withMilkOrOther && (
            <div className="space-y-3 rounded-2xl border border-crema/40 bg-crema-soft/35 p-4">
              {espressoDefaultsNotice && (
                <p className="inline-flex items-center gap-1.5 rounded-xl bg-white/80 px-3 py-1.5 text-[11px] font-medium text-roast">
                  <Sparkles className="h-3.5 w-3.5 shrink-0 text-terracotta" aria-hidden="true" />
                  {t("brews.milkDefaultsApplied")}
                </p>
              )}

              <div>
                <label
                  htmlFor="brew-drink-prep"
                  className="mb-1 block text-sm font-semibold text-espresso"
                >
                  {t("brews.drinkPreparation")}
                </label>
                <input
                  id="brew-drink-prep"
                  type="text"
                  required={withMilkOrOther}
                  maxLength={100}
                  value={drinkPreparation}
                  onChange={(e) => setDrinkPreparation(e.target.value)}
                  placeholder={t("brews.form.drinkPreparationPlaceholder")}
                  className="w-full rounded-xl border border-stone-border bg-white px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:outline-none"
                />

                {milkDrinkOptions.length > 0 && (
                  <div className="mt-2.5 space-y-1.5">
                    <p className="text-[11px] font-bold tracking-wide text-roast uppercase">
                      {t("brews.milkCategoryLabel")}
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {milkDrinkOptions.map((item) => (
                        <button
                          key={item.label}
                          type="button"
                          onClick={() => setDrinkPreparation(item.label)}
                          className={`cursor-pointer rounded-full border px-2.5 py-0.5 text-xs font-medium transition-colors ${
                            drinkPreparation === item.label
                              ? "border-terracotta bg-terracotta text-white"
                              : "border-stone-border bg-white text-hazelnut hover:text-espresso"
                          }`}
                        >
                          {item.label}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {specialtyDrinkOptions.length > 0 && (
                  <div className="mt-2.5 space-y-1.5">
                    <p className="text-[11px] font-bold tracking-wide text-roast uppercase">
                      {t("brews.specialtyCategoryLabel")}
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {specialtyDrinkOptions.map((item) => (
                        <button
                          key={item.label}
                          type="button"
                          onClick={() => setDrinkPreparation(item.label)}
                          className={`cursor-pointer rounded-full border px-2.5 py-0.5 text-xs font-medium transition-colors ${
                            drinkPreparation === item.label
                              ? "border-terracotta bg-terracotta text-white"
                              : "border-stone-border bg-white text-hazelnut hover:text-espresso"
                          }`}
                        >
                          {item.label}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              <div>
                <label
                  htmlFor="brew-milk-type"
                  className="mb-1 block text-sm font-semibold text-espresso"
                >
                  {t("brews.milkType")}{" "}
                  <span className="text-xs font-normal text-hazelnut">({t("app.optional")})</span>
                </label>
                <select
                  id="brew-milk-type"
                  value={milkType}
                  onChange={(e) => setMilkType(e.target.value as MilkType | "")}
                  className="w-full rounded-xl border border-stone-border bg-white px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:outline-none"
                >
                  <option value="">{t("brews.milkTypeNone")}</option>
                  {meta.milk_types.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          )}

          <div>
            <label
              htmlFor="brew-method"
              className="mb-1 block text-sm font-semibold text-espresso"
            >
              {withMilkOrOther ? t("brews.baseMethod") : t("brews.method")}
            </label>
            <input
              id="brew-method"
              type="text"
              required
              maxLength={100}
              value={methodName}
              onChange={(e) => setMethodName(e.target.value)}
              placeholder={
                withMilkOrOther
                  ? t("brews.form.baseMethodPlaceholder")
                  : t("brews.form.methodPlaceholder")
              }
              className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
            />
            <div className="mt-2 flex flex-wrap gap-1.5">
              {quickMethods.map((preset) => (
                <button
                  key={preset}
                  type="button"
                  onClick={() => setMethodName(preset)}
                  className={`cursor-pointer rounded-full border px-2.5 py-0.5 text-xs font-medium transition-colors ${
                    methodName === preset
                      ? "border-terracotta bg-terracotta/12 text-terracotta-dark"
                      : "border-stone-border bg-parchment text-hazelnut hover:text-espresso"
                  }`}
                >
                  {preset}
                </button>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
            <div>
              <label
                htmlFor="brew-dose"
                className="mb-1 block text-sm font-semibold text-espresso"
              >
                {t("brews.dose")}
              </label>
              <input
                id="brew-dose"
                type="number"
                required
                min="0.1"
                max="9999.99"
                step="0.1"
                value={doseGrams}
                onChange={(e) => setDoseGrams(e.target.value)}
                className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm tabular-nums text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="brew-yield"
                className="mb-1 block text-sm font-semibold text-espresso"
              >
                {t("brews.yield")}
              </label>
              <input
                id="brew-yield"
                type="number"
                required
                min="0.1"
                max="9999.99"
                step="0.1"
                value={yieldGrams}
                onChange={(e) => setYieldGrams(e.target.value)}
                className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm tabular-nums text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
              />
            </div>

            <div className="col-span-2 flex flex-col justify-end sm:col-span-1">
              <div className="flex items-center justify-between rounded-xl border border-crema/35 bg-crema-soft px-3.5 py-2.5">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-roast">
                  <Scale className="h-3.5 w-3.5 text-terracotta" aria-hidden="true" />
                  {t("brews.ratioPreview")}
                </span>
                <span
                  data-testid="live-ratio-preview"
                  className="text-sm font-extrabold tabular-nums text-espresso"
                >
                  {ratioPreview ?? "—"}
                </span>
              </div>
            </div>
          </div>

          <ImageUploadField
            bucket="brew-logs"
            label={t("brews.brewPhoto")}
            value={brewImagePath}
            onChange={setBrewImagePath}
            disabled={saving}
          />

          {error && (
            <p
              role="alert"
              className="rounded-xl border border-berry/25 bg-berry-soft px-3.5 py-2.5 text-xs font-semibold text-berry"
            >
              {error}
            </p>
          )}

          <div className="flex items-center justify-end gap-2.5 pt-2">
            <button
              type="button"
              onClick={onClose}
              disabled={saving}
              className="cursor-pointer rounded-xl border border-stone-border bg-white px-4 py-2.5 text-sm font-semibold text-hazelnut hover:bg-oat hover:text-espresso"
            >
              {t("app.cancel")}
            </button>
            <button
              type="submit"
              disabled={saving || !coffeeId || (withMilkOrOther && !drinkPreparation.trim())}
              className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-terracotta px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-terracotta-dark disabled:cursor-not-allowed disabled:opacity-60"
            >
              {saving && <Loader2 className="h-4 w-4 animate-spin" />}
              {saving
                ? t("app.saving")
                : isEdit
                  ? t("brews.form.updateSubmit")
                  : t("brews.form.createSubmit")}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
