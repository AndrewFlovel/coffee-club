import { CheckCircle2, Coffee, Loader2, LogOut, MailCheck, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router-dom";

import { LanguageSwitcher } from "../components/LanguageSwitcher";
import { useApp } from "../contexts/AppContext";
import { mapFirebaseAuthErrorKey, resendVerificationEmail } from "../lib/firebase";

const RESEND_COOLDOWN_SECONDS = 60;

export function VerifyEmailPage() {
  const { t } = useTranslation();
  const { firebaseUser, language, reloadVerificationStatus, signOut } = useApp();
  const [searchParams] = useSearchParams();

  const [checking, setChecking] = useState(false);
  const [resending, setResending] = useState(false);
  const [stillUnverified, setStillUnverified] = useState(false);
  const [resentSuccess, setResentSuccess] = useState(false);
  const [errorKey, setErrorKey] = useState<string | null>(null);
  const [cooldownSeconds, setCooldownSeconds] = useState(0);

  const autoCheckedRef = useRef(false);

  useEffect(() => {
    if (cooldownSeconds <= 0) return undefined;
    const timerId = window.setInterval(() => {
      setCooldownSeconds((prev) => (prev <= 1 ? 0 : prev - 1));
    }, 1000);
    return () => {
      window.clearInterval(timerId);
    };
  }, [cooldownSeconds]);

  const handleCheckVerification = useCallback(async () => {
    setErrorKey(null);
    setStillUnverified(false);
    setResentSuccess(false);
    setChecking(true);
    try {
      const verified = await reloadVerificationStatus();
      if (!verified) {
        setStillUnverified(true);
      }
    } catch (err) {
      setErrorKey(mapFirebaseAuthErrorKey(err));
    } finally {
      setChecking(false);
    }
  }, [reloadVerificationStatus]);

  useEffect(() => {
    if (searchParams.get("verified") === "1" && !autoCheckedRef.current) {
      autoCheckedRef.current = true;
      void handleCheckVerification();
    }
  }, [searchParams, handleCheckVerification]);

  const handleResend = async () => {
    if (cooldownSeconds > 0 || resending) return;
    setErrorKey(null);
    setStillUnverified(false);
    setResentSuccess(false);
    setResending(true);
    try {
      await resendVerificationEmail(language);
      setResentSuccess(true);
      setCooldownSeconds(RESEND_COOLDOWN_SECONDS);
    } catch (err) {
      setErrorKey(mapFirebaseAuthErrorKey(err));
    } finally {
      setResending(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-parchment">
      <header className="mx-auto flex w-full max-w-5xl items-center justify-between px-4 py-5 sm:px-6">
        <div className="flex items-center gap-2.5">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-espresso text-parchment shadow-sm">
            <Coffee className="h-5 w-5 text-crema" aria-hidden="true" />
          </div>
          <span className="font-display text-xl font-bold text-espresso">
            {t("app.brandFallback")}
          </span>
        </div>
        <LanguageSwitcher />
      </header>

      <main className="mx-auto flex w-full max-w-lg flex-1 items-center justify-center px-4 py-8 sm:px-6">
        <div className="w-full rounded-3xl border border-stone-border bg-white p-6 shadow-lg sm:p-8">
          <div className="flex flex-col items-center text-center">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-crema/35 bg-crema-soft px-3 py-1 text-xs font-semibold text-roast">
              <MailCheck className="h-3.5 w-3.5 text-terracotta" aria-hidden="true" />
              {t("auth.verifyEmail.badge")}
            </span>

            <h1 className="mt-4 font-display text-2xl font-bold text-espresso sm:text-3xl">
              {t("auth.verifyEmail.title")}
            </h1>

            <p className="mt-2 text-sm leading-relaxed text-hazelnut">
              {t("auth.verifyEmail.subtitle")}
            </p>

            {firebaseUser?.email && (
              <p className="mt-4 w-full rounded-2xl border border-stone-border bg-parchment/60 px-4 py-3 text-sm font-semibold text-espresso">
                {t("auth.verifyEmail.sentTo", { email: firebaseUser.email })}
              </p>
            )}

            <p className="mt-3 text-xs text-hazelnut">{t("auth.verifyEmail.checkSpamHint")}</p>
          </div>

          <div className="mt-6 space-y-3">
            {resentSuccess && (
              <p
                role="status"
                className="flex items-center gap-2 rounded-xl border border-sage/30 bg-sage-soft px-3.5 py-2.5 text-xs font-semibold text-sage"
              >
                <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                {t("auth.verifyEmail.resentSuccess")}
              </p>
            )}

            {stillUnverified && (
              <p
                role="status"
                className="rounded-xl border border-crema/40 bg-crema-soft px-3.5 py-2.5 text-xs font-semibold text-roast"
              >
                {t("auth.verifyEmail.stillUnverified")}
              </p>
            )}

            {errorKey && (
              <p
                role="alert"
                className="rounded-xl border border-berry/25 bg-berry-soft px-3.5 py-2.5 text-xs font-semibold text-berry"
              >
                {t(errorKey)}
              </p>
            )}

            <button
              type="button"
              disabled={checking}
              onClick={() => {
                void handleCheckVerification();
              }}
              className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-terracotta px-4 py-3 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-terracotta-dark disabled:cursor-not-allowed disabled:opacity-60"
            >
              {checking ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <RefreshCw className="h-4 w-4" aria-hidden="true" />
              )}
              {checking
                ? t("auth.verifyEmail.checkingButton")
                : t("auth.verifyEmail.continueButton")}
            </button>

            <button
              type="button"
              disabled={resending || cooldownSeconds > 0}
              onClick={() => {
                void handleResend();
              }}
              className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl border border-stone-border bg-white px-4 py-3 text-sm font-semibold text-espresso transition-colors hover:bg-oat disabled:cursor-not-allowed disabled:opacity-60"
            >
              {resending && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
              {resending
                ? t("auth.verifyEmail.resendingButton")
                : cooldownSeconds > 0
                  ? t("auth.verifyEmail.resendCooldown", { seconds: cooldownSeconds })
                  : t("auth.verifyEmail.resendButton")}
            </button>

            <button
              type="button"
              onClick={() => {
                void signOut();
              }}
              className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-xs font-semibold text-hazelnut transition-colors hover:bg-oat hover:text-espresso"
            >
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              {t("auth.verifyEmail.signOutButton")}
            </button>
          </div>
        </div>
      </main>
    </div>
  );
}
