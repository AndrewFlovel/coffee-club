import { Loader2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Navigate, Route, Routes } from "react-router-dom";

import { AppShell } from "./components/AppShell";
import { useApp } from "./contexts/AppContext";
import { BrewDetailPage } from "./pages/BrewDetailPage";
import { BrewsPage } from "./pages/BrewsPage";
import { CoffeeDetailPage } from "./pages/CoffeeDetailPage";
import { CoffeesPage } from "./pages/CoffeesPage";
import { LoginPage } from "./pages/LoginPage";
import { ProfilePage } from "./pages/ProfilePage";
import { SummaryPage } from "./pages/SummaryPage";

export function App() {
  const { t } = useTranslation();
  const { authLoading, firebaseUser } = useApp();

  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-parchment text-sm font-semibold text-hazelnut">
        <Loader2 className="mr-2.5 h-5 w-5 animate-spin text-terracotta" />
        {t("app.loading")}
      </div>
    );
  }

  if (!firebaseUser) {
    return <LoginPage />;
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
