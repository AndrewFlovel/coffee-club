import { ArrowLeft, CheckCircle2, Loader2, Ticket, Users } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";

import { apiClient } from "../api/client";
import type { InvitePreviewOut } from "../api/types";
import { useApp } from "../contexts/AppContext";
import { getApiErrorMessage } from "../utils/errors";
import { formatDate } from "../utils/format";
import { clearPendingInviteCode } from "../utils/pendingInvite";

export function JoinInvitePage() {
  const { code } = useParams<{ code: string }>();
  const navigate = useNavigate();
  const { t } = useTranslation();
  const {
    language,
    groupRoleLabel,
    coffeeRoleLabel,
    refreshProfile,
    switchActiveGroup,
  } = useApp();

  const [preview, setPreview] = useState<InvitePreviewOut | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [accepting, setAccepting] = useState(false);

  useEffect(() => {
    clearPendingInviteCode();
    if (!code) {
      setLoading(false);
      setError(t("errors.codes.invite_invalid"));
      return;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);
    apiClient
      .previewInvite(code)
      .then((data) => {
        if (!cancelled) setPreview(data);
      })
      .catch((err) => {
        if (!cancelled) setError(getApiErrorMessage(err, t));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [code, t]);

  const handleAccept = async () => {
    if (!code) return;
    setError(null);
    setAccepting(true);
    try {
      await apiClient.acceptInvite(code);
      await refreshProfile();
      navigate("/coffees");
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setAccepting(false);
    }
  };

  const handleGoToGroup = async () => {
    if (!preview) return;
    setAccepting(true);
    try {
      await switchActiveGroup(preview.group.id);
      navigate("/coffees");
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setAccepting(false);
    }
  };

  return (
    <div className="mx-auto max-w-lg space-y-5">
      <Link
        to="/onboarding"
        className="inline-flex items-center gap-1.5 text-sm font-semibold text-hazelnut hover:text-espresso"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        {t("invites.join.backToOnboarding")}
      </Link>

      <div className="rounded-3xl border border-stone-border bg-white p-6 shadow-lg sm:p-8">
        {loading ? (
          <div className="flex items-center justify-center py-12 text-sm text-hazelnut">
            <Loader2 className="mr-2 h-5 w-5 animate-spin text-terracotta" />
            {t("app.loading")}
          </div>
        ) : error && !preview ? (
          <div className="space-y-4 text-center">
            <Ticket className="mx-auto h-10 w-10 text-berry/70" aria-hidden="true" />
            <p
              role="alert"
              className="rounded-2xl border border-berry/25 bg-berry-soft px-4 py-3 text-sm font-semibold text-berry"
            >
              {error}
            </p>
            <Link
              to="/onboarding"
              className="inline-flex items-center justify-center rounded-xl bg-espresso px-5 py-2.5 text-sm font-semibold text-parchment hover:bg-roast"
            >
              {t("invites.join.backToOnboarding")}
            </Link>
          </div>
        ) : preview ? (
          <div className="space-y-5">
            <div className="text-center">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-crema/40 bg-crema-soft px-3 py-1 text-xs font-semibold text-roast">
                <Ticket className="h-3.5 w-3.5 text-terracotta" aria-hidden="true" />
                {t("invites.join.title")}
              </span>
              <h1 className="font-display mt-3 text-2xl font-bold text-espresso sm:text-3xl">
                {preview.group.name}
              </h1>
              {preview.group.description && (
                <p className="mt-1.5 text-sm text-hazelnut">{preview.group.description}</p>
              )}
              <div className="mt-3 flex flex-wrap items-center justify-center gap-3 text-xs text-hazelnut">
                <span className="inline-flex items-center gap-1">
                  <Users className="h-3.5 w-3.5 text-terracotta" aria-hidden="true" />
                  {t("invites.join.membersCount", { count: preview.member_count })}
                </span>
                {preview.invited_by && (
                  <span>
                    {t("invites.join.invitedBy", { name: preview.invited_by.display_name })}
                  </span>
                )}
              </div>
            </div>

            <div className="space-y-3 rounded-2xl border border-stone-border bg-parchment/50 p-4 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-hazelnut">
                  {t("invites.join.assignedRole")}
                </span>
                <span className="rounded-full bg-espresso px-2.5 py-0.5 font-bold text-parchment">
                  {groupRoleLabel(preview.assigned_group_role)}
                </span>
              </div>

              <div>
                <p className="mb-1.5 font-semibold text-hazelnut">
                  {t("invites.join.assignedCoffeeRoles")}
                </p>
                {preview.assigned_coffee_roles.length === 0 ? (
                  <p className="text-hazelnut">{t("invites.join.noCoffeeRoles")}</p>
                ) : (
                  <div className="flex flex-wrap gap-1.5">
                    {preview.assigned_coffee_roles.map((role) => (
                      <span
                        key={role}
                        className="rounded-full border border-crema/40 bg-crema-soft px-2.5 py-0.5 font-semibold text-roast"
                      >
                        {coffeeRoleLabel(role)}
                      </span>
                    ))}
                  </div>
                )}
              </div>

              <p className="pt-1 text-[11px] text-hazelnut">
                {preview.expires_at
                  ? t("invites.join.expiresOn", {
                      date: formatDate(preview.expires_at.slice(0, 10), language),
                    })
                  : t("invites.join.noExpiration")}
              </p>
            </div>

            {error && (
              <p
                role="alert"
                className="rounded-xl border border-berry/25 bg-berry-soft px-3.5 py-2.5 text-xs font-semibold text-berry"
              >
                {error}
              </p>
            )}

            {preview.already_member ? (
              <div className="space-y-3">
                <p className="inline-flex w-full items-center justify-center gap-2 rounded-xl border border-sage/30 bg-sage-soft px-4 py-2.5 text-xs font-semibold text-sage">
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  {t("invites.join.alreadyMemberBadge")}
                </p>
                <button
                  type="button"
                  disabled={accepting}
                  onClick={() => {
                    void handleGoToGroup();
                  }}
                  className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-espresso px-4 py-3 text-sm font-semibold text-parchment hover:bg-roast disabled:opacity-60"
                >
                  {accepting && <Loader2 className="h-4 w-4 animate-spin" />}
                  {t("invites.join.goToGroupButton")}
                </button>
              </div>
            ) : (
              <button
                type="button"
                disabled={accepting}
                onClick={() => {
                  void handleAccept();
                }}
                className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-terracotta px-4 py-3 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-terracotta-dark disabled:cursor-not-allowed disabled:opacity-60"
              >
                {accepting && <Loader2 className="h-4 w-4 animate-spin" />}
                {accepting
                  ? t("invites.join.acceptingButton")
                  : t("invites.join.acceptButton")}
              </button>
            )}
          </div>
        ) : null}
      </div>
    </div>
  );
}
