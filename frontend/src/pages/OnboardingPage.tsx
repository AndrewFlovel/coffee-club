import {
  CheckCircle2,
  Loader2,
  MailOpen,
  Shield,
  Ticket,
  XCircle,
} from "lucide-react";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";

import { apiClient } from "../api/client";
import type { PendingInviteOut } from "../api/types";
import { useApp } from "../contexts/AppContext";
import { getApiErrorMessage } from "../utils/errors";
import { formatDate } from "../utils/format";

export function OnboardingPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const {
    language,
    isPlatformAdmin,
    groupRoleLabel,
    coffeeRoleLabel,
    refreshProfile,
  } = useApp();

  const [pendingInvites, setPendingInvites] = useState<PendingInviteOut[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyInviteId, setBusyInviteId] = useState<string | null>(null);
  const [manualCode, setManualCode] = useState("");

  const loadPending = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      const list = await apiClient.listPendingInvites();
      setPendingInvites(list);
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setLoading(false);
    }
  }, [t]);

  useEffect(() => {
    void loadPending();
  }, [loadPending]);

  const handleAccept = async (invite: PendingInviteOut) => {
    setError(null);
    setBusyInviteId(invite.id);
    try {
      await apiClient.acceptInvite(invite.code);
      await refreshProfile();
      navigate("/coffees");
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setBusyInviteId(null);
    }
  };

  const handleDecline = async (invite: PendingInviteOut) => {
    if (!window.confirm(t("invites.onboarding.declineConfirm", { group: invite.group.name }))) {
      return;
    }
    setError(null);
    setBusyInviteId(invite.id);
    try {
      await apiClient.declineInvite(invite.id);
      setPendingInvites((prev) => prev.filter((item) => item.id !== invite.id));
      await refreshProfile();
    } catch (err) {
      setError(getApiErrorMessage(err, t));
    } finally {
      setBusyInviteId(null);
    }
  };

  const handleManualSubmit = (event: FormEvent) => {
    event.preventDefault();
    const cleaned = manualCode.trim();
    if (!cleaned) return;
    navigate(`/join/${encodeURIComponent(cleaned)}`);
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-espresso sm:text-3xl">
          {t("invites.onboarding.title")}
        </h1>
        <p className="mt-1 text-sm text-hazelnut">{t("invites.onboarding.subtitle")}</p>
      </div>

      {error && (
        <p
          role="alert"
          className="rounded-2xl border border-berry/25 bg-berry-soft px-4 py-3 text-xs font-semibold text-berry"
        >
          {error}
        </p>
      )}

      <section className="space-y-4 rounded-3xl border border-stone-border bg-white p-6 shadow-xs">
        <div className="flex items-center gap-2">
          <MailOpen className="h-5 w-5 text-terracotta" aria-hidden="true" />
          <h2 className="font-display text-xl font-bold text-espresso">
            {t("invites.onboarding.pendingTitle")}
          </h2>
        </div>

        {loading ? (
          <div className="flex items-center justify-center py-8 text-sm text-hazelnut">
            <Loader2 className="mr-2 h-4 w-4 animate-spin text-terracotta" />
            {t("app.loading")}
          </div>
        ) : pendingInvites.length === 0 ? (
          <p className="rounded-2xl border border-dashed border-stone-border py-8 text-center text-sm text-hazelnut">
            {t("invites.onboarding.pendingEmpty")}
          </p>
        ) : (
          <div className="space-y-3">
            {pendingInvites.map((invite) => {
              const isBusy = busyInviteId === invite.id;
              return (
                <article
                  key={invite.id}
                  className="flex flex-wrap items-start justify-between gap-4 rounded-2xl border border-stone-border bg-parchment/45 p-4"
                >
                  <div className="min-w-0 flex-1 space-y-1.5">
                    <h3 className="font-display text-lg font-bold text-espresso">
                      {invite.group.name}
                    </h3>
                    {invite.group.description && (
                      <p className="text-xs text-hazelnut">{invite.group.description}</p>
                    )}
                    <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[11px] font-semibold">
                      <span className="rounded-full bg-espresso px-2.5 py-0.5 text-parchment">
                        {groupRoleLabel(invite.assigned_group_role)}
                      </span>
                      {invite.assigned_coffee_roles.map((role) => (
                        <span
                          key={role}
                          className="rounded-full border border-crema/40 bg-crema-soft px-2.5 py-0.5 text-roast"
                        >
                          {coffeeRoleLabel(role)}
                        </span>
                      ))}
                    </div>
                    <p className="text-[11px] text-hazelnut">
                      {invite.invited_by &&
                        `${t("invites.join.invitedBy", { name: invite.invited_by.display_name })} · `}
                      {invite.expires_at
                        ? t("invites.join.expiresOn", {
                            date: formatDate(invite.expires_at.slice(0, 10), language),
                          })
                        : t("invites.join.noExpiration")}
                    </p>
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={busyInviteId !== null}
                      onClick={() => {
                        void handleAccept(invite);
                      }}
                      className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-terracotta px-3.5 py-2 text-xs font-semibold text-white transition-colors hover:bg-terracotta-dark disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {isBusy ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      {t("invites.onboarding.acceptButton")}
                    </button>

                    <button
                      type="button"
                      disabled={busyInviteId !== null}
                      onClick={() => {
                        void handleDecline(invite);
                      }}
                      className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-stone-border bg-white px-3.5 py-2 text-xs font-semibold text-hazelnut transition-colors hover:border-berry/30 hover:bg-berry-soft hover:text-berry disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                      {t("invites.onboarding.declineButton")}
                    </button>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </section>

      <section className="space-y-3 rounded-3xl border border-stone-border bg-white p-6 shadow-xs">
        <div className="flex items-center gap-2">
          <Ticket className="h-5 w-5 text-terracotta" aria-hidden="true" />
          <h2 className="font-display text-xl font-bold text-espresso">
            {t("invites.onboarding.manualTitle")}
          </h2>
        </div>
        <p className="text-xs text-hazelnut">{t("invites.onboarding.manualSubtitle")}</p>

        <form onSubmit={handleManualSubmit} className="flex flex-wrap gap-2.5 pt-1">
          <input
            type="text"
            value={manualCode}
            onChange={(e) => setManualCode(e.target.value)}
            placeholder={t("invites.onboarding.manualPlaceholder")}
            aria-label={t("invites.onboarding.manualTitle")}
            className="min-w-52 flex-1 rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 font-mono text-sm text-espresso uppercase focus:border-terracotta focus:bg-white focus:outline-none"
          />
          <button
            type="submit"
            disabled={!manualCode.trim()}
            className="cursor-pointer rounded-xl bg-espresso px-5 py-2.5 text-sm font-semibold text-parchment transition-colors hover:bg-roast disabled:cursor-not-allowed disabled:opacity-50"
          >
            {t("invites.onboarding.manualButton")}
          </button>
        </form>
      </section>

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-stone-border bg-oat/60 px-5 py-4 text-xs text-hazelnut">
        <span className="inline-flex items-center gap-2">
          <Shield className="h-4 w-4 text-roast" aria-hidden="true" />
          {t("invites.onboarding.platformAdminNote")}
        </span>
        {isPlatformAdmin && (
          <Link
            to="/admin/groups"
            className="inline-flex items-center gap-1.5 rounded-xl bg-espresso px-3.5 py-2 text-xs font-semibold text-parchment hover:bg-roast"
          >
            <Shield className="h-3.5 w-3.5" aria-hidden="true" />
            {t("invites.onboarding.goToAdminButton")}
          </Link>
        )}
      </div>
    </div>
  );
}
