import { Globe } from "lucide-react";
import { useTranslation } from "react-i18next";

import type { Language } from "../api/types";
import { useApp } from "../contexts/AppContext";

const OPTIONS: readonly { code: Language; shortLabel: string }[] = [
  { code: "es", shortLabel: "ES" },
  { code: "en", shortLabel: "EN" },
];

export function LanguageSwitcher({ className = "" }: { className?: string }) {
  const { t } = useTranslation();
  const { language, setLanguage } = useApp();

  return (
    <div
      role="group"
      aria-label={t("nav.switchLanguage")}
      className={`inline-flex items-center gap-0.5 rounded-full border border-stone-border bg-oat/80 p-0.5 text-xs font-semibold ${className}`}
    >
      <Globe className="ml-1.5 mr-0.5 h-3.5 w-3.5 text-hazelnut" aria-hidden="true" />
      {OPTIONS.map((opt) => {
        const active = language === opt.code;
        return (
          <button
            key={opt.code}
            type="button"
            aria-pressed={active}
            onClick={() => {
              if (!active) {
                void setLanguage(opt.code);
              }
            }}
            className={`cursor-pointer rounded-full px-2.5 py-1 transition-colors ${
              active
                ? "bg-espresso text-parchment shadow-xs"
                : "text-hazelnut hover:text-espresso"
            }`}
          >
            {opt.shortLabel}
          </button>
        );
      })}
    </div>
  );
}
