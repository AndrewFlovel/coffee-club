import { GraduationCap } from "lucide-react";
import { useTranslation } from "react-i18next";

import { type KnowledgeTier, resolveKnowledgeTier } from "../api/types";
import { useApp } from "../contexts/AppContext";

const TIER_STYLES: Record<KnowledgeTier, string> = {
  beginner: "bg-sage-soft text-sage border-sage/20",
  intermediate: "bg-crema-soft text-roast border-crema/30",
  advanced: "bg-terracotta/12 text-terracotta-dark border-terracotta/25",
};

interface KnowledgeLevelSelectorProps {
  value: number;
  onChange: (level: number) => void;
  disabled?: boolean;
  compact?: boolean;
}

export function KnowledgeLevelSelector({
  value,
  onChange,
  disabled = false,
  compact = false,
}: KnowledgeLevelSelectorProps) {
  const { t } = useTranslation();
  const { meta, knowledgeLevelLabel } = useApp();

  const levels =
    meta.knowledge_levels.length === 6
      ? meta.knowledge_levels
      : [0, 1, 2, 3, 4, 5].map((level) => ({
          level,
          tier: resolveKnowledgeTier(level),
          label: knowledgeLevelLabel(level),
        }));

  return (
    <div
      role="radiogroup"
      aria-label={t("knowledge.title")}
      className={compact ? "grid grid-cols-1 gap-1.5" : "grid grid-cols-1 gap-2.5 sm:grid-cols-2"}
    >
      {levels.map((item) => {
        const selected = value === item.level;
        return (
          <button
            key={item.level}
            type="button"
            role="radio"
            aria-checked={selected}
            disabled={disabled}
            onClick={() => onChange(item.level)}
            className={`cursor-pointer rounded-xl border text-left transition-all disabled:cursor-not-allowed disabled:opacity-60 ${
              compact ? "px-3 py-2" : "p-3.5"
            } ${
              selected
                ? "border-terracotta bg-terracotta/8 ring-2 ring-terracotta/25"
                : "border-stone-border bg-white hover:border-hazelnut/50"
            }`}
          >
            <div className="flex items-center justify-between gap-2">
              <span className="inline-flex items-center gap-1.5 text-sm font-bold text-espresso">
                <GraduationCap className="h-4 w-4 text-terracotta" aria-hidden="true" />
                {t("knowledge.levelPrefix", { level: item.level })}
              </span>
              <span
                className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${TIER_STYLES[item.tier]}`}
              >
                {t(`knowledge.tiers.${item.tier}`)}
              </span>
            </div>
            <p className="mt-1 text-xs leading-relaxed text-hazelnut">{item.label}</p>
          </button>
        );
      })}
    </div>
  );
}
