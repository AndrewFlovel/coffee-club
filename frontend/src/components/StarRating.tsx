import { Star } from "lucide-react";

import type { Language } from "../api/types";
import { formatNumber } from "../utils/format";

interface StarRatingDisplayProps {
  rating: number | null;
  lang: Language;
  emptyLabel?: string;
  size?: "sm" | "md";
}

export function StarRatingDisplay({
  rating,
  lang,
  emptyLabel = "—",
  size = "sm",
}: StarRatingDisplayProps) {
  if (rating === null || rating === undefined) {
    return <span className="text-xs text-hazelnut">{emptyLabel}</span>;
  }

  const iconClass = size === "md" ? "h-4 w-4" : "h-3.5 w-3.5";
  const rounded = Math.round(rating);

  return (
    <span className="inline-flex items-center gap-1 font-semibold tabular-nums text-espresso">
      <span className="inline-flex items-center gap-0.5" aria-hidden="true">
        {[1, 2, 3, 4, 5].map((star) => (
          <Star
            key={star}
            className={`${iconClass} ${
              star <= rounded ? "fill-crema text-crema" : "text-stone-border"
            }`}
          />
        ))}
      </span>
      <span className={size === "md" ? "text-sm" : "text-xs"}>
        {formatNumber(rating, lang, {
          minimumFractionDigits: Number.isInteger(rating) ? 0 : 1,
          maximumFractionDigits: 1,
        })}
      </span>
    </span>
  );
}

interface StarRatingInputProps {
  value: number;
  onChange: (rating: number) => void;
  disabled?: boolean;
  label?: string;
}

export function StarRatingInput({
  value,
  onChange,
  disabled = false,
  label,
}: StarRatingInputProps) {
  return (
    <div role="radiogroup" aria-label={label ?? "Rating"} className="inline-flex items-center gap-1">
      {[1, 2, 3, 4, 5].map((star) => {
        const active = star <= value;
        return (
          <button
            key={star}
            type="button"
            role="radio"
            aria-checked={value === star}
            aria-label={`${star}/5`}
            disabled={disabled}
            onClick={() => onChange(star)}
            className="cursor-pointer rounded-lg p-1 transition-transform hover:scale-110 focus:outline-none focus:ring-2 focus:ring-terracotta/40 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Star
              className={`h-6 w-6 ${
                active ? "fill-crema text-crema" : "text-stone-border hover:text-crema/60"
              }`}
            />
          </button>
        );
      })}
      <span className="ml-1.5 text-sm font-bold tabular-nums text-espresso">{value}/5</span>
    </div>
  );
}
