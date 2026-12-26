import { AlertTriangle, CheckCircle2, Coffee, Loader2, Sparkles, Ticket } from "lucide-react";
import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router-dom";

import { LanguageSwitcher } from "../components/LanguageSwitcher";
import { useApp } from "../contexts/AppContext";
import {
  mapFirebaseAuthErrorKey,
  signInWithEmail,
  signInWithGoogle,
  signUpWithEmail,
} from "../lib/firebase";
import { getPendingInviteCode } from "../utils/pendingInvite";

export function LoginPage() {
  const { t } = useTranslation();
  const { firebaseConfigured, language } = useApp();
  const [searchParams] = useSearchParams();
  const showVerifiedBanner = searchParams.get("verified") === "1";
  const pendingInviteCode = getPendingInviteCode();

  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorKey, setErrorKey] = useState<string | null>(null);

  const handleGoogleSignIn = async () => {
    setErrorKey(null);
    setSubmitting(true);
    try {
      await signInWithGoogle();
    } catch (err) {
      setErrorKey(mapFirebaseAuthErrorKey(err));
    } finally {
      setSubmitting(false);
    }
  };

  const handleEmailSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setErrorKey(null);
    setSubmitting(true);
    try {
      if (mode === "signin") {
        await signInWithEmail(email, password);
      } else {
        await signUpWithEmail(email, password, displayName, language);
      }
    } catch (err) {
      setErrorKey(mapFirebaseAuthErrorKey(err));
    } finally {
      setSubmitting(false);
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

      <main className="mx-auto flex w-full max-w-5xl flex-1 items-center justify-center px-4 py-8 sm:px-6">
        <div className="grid w-full items-center gap-8 lg:grid-cols-12">
          <div className="space-y-4 lg:col-span-6">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-crema/35 bg-crema-soft px-3 py-1 text-xs font-semibold text-roast">
              <Sparkles className="h-3.5 w-3.5 text-terracotta" aria-hidden="true" />
              Google ADK + Supabase Realtime
            </span>
            <h1 className="font-display text-3xl leading-tight font-bold text-espresso sm:text-4xl">
              {t("auth.welcomeTitle")}
            </h1>
            <p className="max-w-lg text-base leading-relaxed text-hazelnut">
              {t("auth.welcomeSubtitle")}
            </p>
          </div>

          <div className="rounded-3xl border border-stone-border bg-white p-6 shadow-lg sm:p-8 lg:col-span-6">
            {showVerifiedBanner && (
              <div
                role="status"
                className="mb-5 flex items-start gap-2.5 rounded-2xl border border-sage/30 bg-sage-soft p-4 text-xs font-semibold text-sage"
              >
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <p>{t("auth.verifiedBanner")}</p>
              </div>
            )}

            {pendingInviteCode && (
              <div
                role="status"
                className="mb-5 flex items-start gap-2.5 rounded-2xl border border-terracotta/30 bg-crema-soft p-4 text-xs font-semibold text-roast"
              >
                <Ticket className="mt-0.5 h-4 w-4 shrink-0 text-terracotta" aria-hidden="true" />
                <p>{t("auth.pendingInviteBanner", { code: pendingInviteCode })}</p>
              </div>
            )}

            {!firebaseConfigured && (
              <div
                role="alert"
                className="mb-5 flex items-start gap-3 rounded-2xl border border-crema/40 bg-crema-soft p-4 text-xs text-roast"
              >
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-terracotta" />
                <div>
                  <p className="font-bold">{t("auth.firebaseNotConfiguredTitle")}</p>
                  <p className="mt-1 leading-relaxed">{t("auth.firebaseNotConfiguredBody")}</p>
                </div>
              </div>
            )}

            <button
              type="button"
              disabled={!firebaseConfigured || submitting}
              onClick={() => {
                void handleGoogleSignIn();
              }}
              className="flex w-full cursor-pointer items-center justify-center gap-2.5 rounded-xl border border-stone-border bg-white px-4 py-3 text-sm font-semibold text-espresso shadow-2xs transition-colors hover:bg-oat disabled:cursor-not-allowed disabled:opacity-60"
            >
              <svg className="h-4 w-4" viewBox="0 0 24 24" aria-hidden="true">
                <path
                  fill="#EA4335"
                  d="M12 10.2v3.9h5.5c-.24 1.26-.96 2.33-2.04 3.05l3.3 2.56c1.92-1.77 3.04-4.38 3.04-7.48 0-.72-.06-1.41-.19-2.03H12Z"
                />
                <path
                  fill="#34A853"
                  d="M12 22c2.7 0 4.97-.9 6.63-2.43l-3.3-2.56c-.91.61-2.08.98-3.33.98-2.56 0-4.73-1.73-5.51-4.05H3.08v2.64A9.99 9.99 0 0 0 12 22Z"
                />
                <path
                  fill="#4A90E2"
                  d="M6.49 13.94A5.98 5.98 0 0 1 6.18 12c0-.67.11-1.33.31-1.94V7.42H3.08A9.99 9.99 0 0 0 2 12c0 1.61.39 3.14 1.08 4.58l3.41-2.64Z"
                />
                <path
                  fill="#FBBC05"
                  d="M12 6.01c1.47 0 2.79.51 3.83 1.5l2.87-2.87C16.96 3.01 14.7 2 12 2A9.99 9.99 0 0 0 3.08 7.42l3.41 2.64C7.27 7.74 9.44 6.01 12 6.01Z"
                />
              </svg>
              {t("auth.continueWithGoogle")}
            </button>

            <div className="my-5 flex items-center gap-3">
              <div className="h-px flex-1 bg-stone-border" />
              <span className="text-xs font-medium text-hazelnut">{t("auth.orWithEmail")}</span>
              <div className="h-px flex-1 bg-stone-border" />
            </div>

            <div className="mb-4 grid grid-cols-2 rounded-xl bg-oat p-1 text-xs font-semibold">
              <button
                type="button"
                onClick={() => {
                  setMode("signin");
                  setErrorKey(null);
                }}
                className={`cursor-pointer rounded-lg py-2 transition-colors ${
                  mode === "signin" ? "bg-white text-espresso shadow-2xs" : "text-hazelnut"
                }`}
              >
                {t("auth.signInTab")}
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode("signup");
                  setErrorKey(null);
                }}
                className={`cursor-pointer rounded-lg py-2 transition-colors ${
                  mode === "signup" ? "bg-white text-espresso shadow-2xs" : "text-hazelnut"
                }`}
              >
                {t("auth.signUpTab")}
              </button>
            </div>

            <form
              onSubmit={(e) => {
                void handleEmailSubmit(e);
              }}
              className="space-y-4"
            >
              {mode === "signup" && (
                <div>
                  <label
                    htmlFor="auth-display-name"
                    className="mb-1 block text-xs font-semibold text-espresso"
                  >
                    {t("auth.displayNameLabel")} ({t("app.optional")})
                  </label>
                  <input
                    id="auth-display-name"
                    type="text"
                    maxLength={150}
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder={t("auth.displayNamePlaceholder")}
                    className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
                  />
                </div>
              )}

              <div>
                <label
                  htmlFor="auth-email"
                  className="mb-1 block text-xs font-semibold text-espresso"
                >
                  {t("auth.emailLabel")}
                </label>
                <input
                  id="auth-email"
                  type="email"
                  required
                  autoComplete="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder={t("auth.emailPlaceholder")}
                  className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
                />
              </div>

              <div>
                <label
                  htmlFor="auth-password"
                  className="mb-1 block text-xs font-semibold text-espresso"
                >
                  {t("auth.passwordLabel")}
                </label>
                <input
                  id="auth-password"
                  type="password"
                  required
                  minLength={6}
                  autoComplete={mode === "signin" ? "current-password" : "new-password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={t("auth.passwordPlaceholder")}
                  className="w-full rounded-xl border border-stone-border bg-parchment/40 px-3.5 py-2.5 text-sm text-espresso focus:border-terracotta focus:bg-white focus:outline-none"
                />
              </div>

              {errorKey && (
                <p
                  role="alert"
                  className="rounded-xl border border-berry/25 bg-berry-soft px-3.5 py-2.5 text-xs font-semibold text-berry"
                >
                  {t(errorKey)}
                </p>
              )}

              <button
                type="submit"
                disabled={!firebaseConfigured || submitting}
                className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-terracotta px-4 py-3 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-terracotta-dark disabled:cursor-not-allowed disabled:opacity-60"
              >
                {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
                {submitting
                  ? t("auth.submitting")
                  : mode === "signin"
                    ? t("auth.signInButton")
                    : t("auth.signUpButton")}
              </button>
            </form>
          </div>
        </div>
      </main>
    </div>
  );
}
