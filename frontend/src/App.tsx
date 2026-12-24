import { Loader2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";

import { AppShell } from "./components/AppShell";
import { useApp } from "./contexts/AppContext";
import { BrewDetailPage } from "./pages/BrewDetailPage";
import { BrewsPage } from "./pages/BrewsPage";
import { CoffeeDetailPage } from "./pages/CoffeeDetailPage";
import { CoffeesPage } from "./pages/CoffeesPage";
import { LoginPage } from "./pages/LoginPage";
import { ProfilePage } from "./pages/ProfilePage";
import { SummaryPage } from "./pages/SummaryPage";
import { VerifyEmailPage } from "./pages/VerifyEmailPage";

export function App() {
  const { t } = useTranslation();
  const { authLoading, emailVerificationRequired, firebaseUser } = useApp();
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
        <Route path="*" element={<Navigate to={verifyTarget} replace />} />
      </Routes>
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
        <Route path="/profile" element={<ProfilePage />} />
        <Route path="*" element={<Navigate to="/coffees" replace />} />
      </Routes>
    </AppShell>
  );
}
