import { Loader2, X } from "lucide-react";
import { type FormEvent, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { apiClient } from "../api/client";
import type { CoffeeOut } from "../api/types";
import { todayIsoDate } from "../utils/format";
import { ImageUploadField } from "./ImageUploadField";

interface CoffeeFormModalProps {
  open: boolean;
  initialCoffee?: CoffeeOut | null;
  onClose: () => void;
  onSaved: (coffee: CoffeeOut) => void;
}

export function CoffeeFormModal({
  open,
  initialCoffee = null,
  onClose,
  onSaved,
}: CoffeeFormModalProps) {
  const { t } = useTranslation();
  const isEdit = Boolean(initialCoffee);

  const [origin, setOrigin] = useState("");
  const [roaster, setRoaster] = useState("");
  const [varietalOrProcess, setVarietalOrProcess] = useState("");
  const [roastDate, setRoastDate] = useState(todayIsoDate());
  const [bagImagePath, setBagImagePath] = useState<string | null>(null);
  const [isActive, setIsActive] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    if (initialCoffee) {
      setOrigin(initialCoffee.origin);
      setRoaster(initialCoffee.roaster);
      setVarietalOrProcess(initialCoffee.varietal_or_process);
      setRoastDate(initialCoffee.roast_date);
      setBagImagePath(initialCoffee.bag_image_path);
      setIsActive(initialCoffee.is_active);
    } else {
      setOrigin("");
      setRoaster("");
      setVarietalOrProcess("");
      setRoastDate(todayIsoDate());
      setBagImagePath(null);
      setIsActive(true);
    }
  }, [open, initialCoffee]);

  if (!open) return null;

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setSaving(true);
    try {
      const payload = {
        origin: origin.trim(),
        roaster: roaster.trim(),
        varietal_or_process: varietalOrProcess.trim(),
        roast_date: roastDate,
        bag_image_path: bagImagePath,
        is_active: isActive,
      };
      const saved = initialCoffee
        ? await apiClient.updateCoffee(initialCoffee.id, payload)
        : await apiClient.createCoffee(payload);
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
      aria-labelledby="coffee-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-espresso/45 p-4 backdrop-blur-xs"
    >
      <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-3xl border border-stone-border bg-white p-6 shadow-2xl">
        <div className="mb-5 flex items-center justify-between">
          <h2 id="coffee-modal-title" className="font-display text-xl font-bold text-espresso">
            {isEdit ? t("coffees.editCoffee") : t("coffees.newCoffee")}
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
          <div>
            <label
              htmlFor="coffee-origin"
              className="mb-1 block text-sm font-semibold text-espresso"
            >
              {t("coffees.origin")}
            </label>
            <input
              id="coffee-origin"
              type="text"
              required
              maxLength={150}
              value={origin}
              onChange={(e) => setOrigin(e.target.value)}
              placeholder={t("coffees.form.originPlaceholder")}
              className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="coffee-roaster"
              className="mb-1 block text-sm font-semibold text-espresso"
            >
              {t("coffees.roaster")}
            </label>
            <input
              id="coffee-roaster"
              type="text"
              required
              maxLength={150}
              value={roaster}
              onChange={(e) => setRoaster(e.target.value)}
              placeholder={t("coffees.form.roasterPlaceholder")}
              className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="coffee-varietal"
                className="mb-1 block text-sm font-semibold text-espresso"
              >
                {t("coffees.varietalOrProcess")}
              </label>
              <input
                id="coffee-varietal"
                type="text"
                required
                maxLength={150}
                value={varietalOrProcess}
                onChange={(e) => setVarietalOrProcess(e.target.value)}
                placeholder={t("coffees.form.varietalPlaceholder")}
                className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
              />
            </div>

            <div>
              <label
                htmlFor="coffee-roast-date"
                className="mb-1 block text-sm font-semibold text-espresso"
              >
                {t("coffees.roastDate")}
              </label>
              <input
                id="coffee-roast-date"
                type="date"
                required
                value={roastDate}
                onChange={(e) => setRoastDate(e.target.value)}
                className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
              />
            </div>
          </div>

          <ImageUploadField
            bucket="coffee-bags"
            label={t("coffees.bagPhoto")}
            value={bagImagePath}
            onChange={setBagImagePath}
            disabled={saving}
          />

          <label className="flex cursor-pointer items-center gap-2.5 rounded-xl border border-stone-border bg-parchment/50 px-3.5 py-2.5 text-sm font-medium text-espresso">
            <input
              type="checkbox"
              checked={isActive}
              onChange={(e) => setIsActive(e.target.checked)}
              className="h-4 w-4 accent-terracotta"
            />
            <span>{t("coffees.form.isActiveLabel")}</span>
          </label>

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
              disabled={saving}
              className="inline-flex cursor-pointer items-center gap-2 rounded-xl bg-terracotta px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-terracotta-dark disabled:cursor-not-allowed disabled:opacity-60"
            >
              {saving && <Loader2 className="h-4 w-4 animate-spin" />}
              {saving
                ? t("app.saving")
                : isEdit
                  ? t("coffees.form.updateSubmit")
                  : t("coffees.form.createSubmit")}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
