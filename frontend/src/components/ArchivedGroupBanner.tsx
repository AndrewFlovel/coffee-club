import { Archive, ArrowRight } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { useApp } from "../contexts/AppContext";

export function ArchivedGroupBanner() {
  const { t } = useTranslation();
  const { isActiveGroupArchived, isGroupOwner, isPlatformAdmin } = useApp();

  if (!isActiveGroupArchived) {
    return null;
  }

  return (
    <div
      role="status"
      data-testid="archived-group-banner"
      className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-300/80 bg-amber-50 px-5 py-3.5 text-amber-950 shadow-2xs"
    >
      <div className="flex items-start gap-3">
        <Archive className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" aria-hidden="true" />
        <div>
          <p className="text-sm font-bold">{t("groups.archivedBannerTitle")}</p>
          <p className="text-xs text-amber-900/85">{t("groups.archivedBannerBody")}</p>
        </div>
      </div>

      {(isGroupOwner || isPlatformAdmin) && (
        <Link
          to="/group?tab=settings"
          className="inline-flex items-center gap-1.5 rounded-xl bg-amber-900 px-3.5 py-2 text-xs font-semibold text-amber-50 transition-colors hover:bg-amber-950"
        >
          {t("groups.unarchiveCta")}
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      )}
    </div>
  );
}
