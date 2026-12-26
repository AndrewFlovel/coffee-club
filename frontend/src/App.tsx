import { AlertTriangle, Loader2 } from "lucide-react";
import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { Navigate, Route, Routes, useLocation, useParams } from "react-router-dom";

import { AppShell } from "./components/AppShell";
import { useApp } from "./contexts/AppContext";
import { BrewDetailPage } from "./pages/BrewDetailPage";
import { BrewsPage } from "./pages/BrewsPage";
import { CoffeeDetailPage } from "./pages/CoffeeDetailPage";
import { CoffeesPage } from "./pages/CoffeesPage";
import { GroupManagementPage } from "./pages/GroupManagementPage";
import { JoinInvitePage } from "./pages/JoinInvitePage";
import { LoginPage } from "./pages/LoginPage";
import { OnboardingPage } from "./pages/OnboardingPage";
import { PlatformAdminGroupsPage } from "./pages/PlatformAdminGroupsPage";
import { ProfilePage } from "./pages/ProfilePage";
import { SummaryPage } from "./pages/SummaryPage";
import { VerifyEmailPage } from "./pages/VerifyEmailPage";
import { getPendingInviteCode, savePendingInviteCode } from "./utils/pendingInvite";

function InviteAuthRedirect({ to }: { to: string }) {
  const { code } = useParams<{ code: string }>();

  useEffect(() => {
    if (code) {
      savePendingInviteCode(code);
    }
  }, [code]);

  return <Navigate to={to} replace />;
}

export function App() {
  const { t } = useTranslation();
  const {
    authLoading,
    emailVerificationRequired,
    firebaseUser,
    profile,
    profileError,
    refreshProfile,
    memberships,
    isPlatformAdmin,
  } = useApp();
  const location = useLocation();

  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-parchment text-sm font-semibold text-hazelnut">
        <Loader2 className="mr-2.5 h-5 w-5 animate-spin text-terracotta" />
        {t("app.loading")}
      </div>
    );
  }

  if (!firebaseUser) {
    const loginTarget = location.search === "?verified=1" ? "/login?verified=1" : "/login";
    return (
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/join/:code" element={<InviteAuthRedirect to={loginTarget} />} />
        <Route path="*" element={<Navigate to={loginTarget} replace />} />
      </Routes>
    );
  }

  if (emailVerificationRequired) {
    const verifyTarget =
      location.search === "?verified=1" ? "/verify-email?verified=1" : "/verify-email";
    return (
      <Routes>
        <Route path="/verify-email" element={<VerifyEmailPage />} />
        <Route path="/join/:code" element={<InviteAuthRedirect to={verifyTarget} />} />
        <Route path="*" element={<Navigate to={verifyTarget} replace />} />
      </Routes>
    );
  }

  if (!profile && profileError) {
    return (
      <AppShell>
        <div
          role="alert"
          className="mx-auto max-w-md rounded-3xl border border-berry/25 bg-white p-6 text-center shadow-xs"
        >
          <AlertTriangle className="mx-auto h-8 w-8 text-berry" aria-hidden="true" />
          <p className="mt-3 text-sm font-semibold text-espresso">{profileError}</p>
          <button
            type="button"
            onClick={() => {
              void refreshProfile();
            }}
            className="mt-4 cursor-pointer rounded-xl bg-terracotta px-4 py-2 text-xs font-semibold text-white hover:bg-terracotta-dark"
          >
            {t("app.retry")}
          </button>
        </div>
      </AppShell>
    );
  }

  // After login / verification, honor any pending /join/:code saved in sessionStorage.
  const pendingCode = getPendingInviteCode();
  if (pendingCode && !location.pathname.startsWith("/join/")) {
    return <Navigate to={`/join/${encodeURIComponent(pendingCode)}`} replace />;
  }

  if (profile && memberships.length === 0) {
    return (
      <AppShell>
        <Routes>
          <Route path="/onboarding" element={<OnboardingPage />} />
          <Route path="/join/:code" element={<JoinInvitePage />} />
          <Route path="/profile" element={<ProfilePage />} />
          {isPlatformAdmin && <Route path="/admin/groups" element={<PlatformAdminGroupsPage />} />}
          <Route path="*" element={<Navigate to="/onboarding" replace />} />
        </Routes>
      </AppShell>
    );
  }

  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<Navigate to="/coffees" replace />} />
        <Route path="/coffees" element={<CoffeesPage />} />
        <Route path="/coffees/:coffeeId" element={<CoffeeDetailPage />} />
        <Route path="/brews" element={<BrewsPage />} />
        <Route path="/brews/:brewId" element={<BrewDetailPage />} />
        <Route path="/summary" element={<SummaryPage />} />
        <Route path="/group" element={<GroupManagementPage />} />
        <Route path="/onboarding" element={<OnboardingPage />} />
        <Route path="/join/:code" element={<JoinInvitePage />} />
        <Route path="/profile" element={<ProfilePage />} />
        {isPlatformAdmin && <Route path="/admin/groups" element={<PlatformAdminGroupsPage />} />}
        <Route path="*" element={<Navigate to="/coffees" replace />} />
      </Routes>
    </AppShell>
  );
}
