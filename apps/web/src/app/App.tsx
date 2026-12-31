import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AppShell } from "@/components/AppShell";
import { OverviewPage } from "@/features/overview/OverviewPage";
import { NewInvestigationPage } from "@/features/investigations/NewInvestigationPage";
import { InvestigationsPage } from "@/features/investigations/InvestigationsPage";
import { InvestigationDetailPage } from "@/features/investigations/InvestigationDetailPage";
import { EntitiesPage } from "@/features/entities/EntitiesPage";
import { ReportsPage } from "@/features/reports/ReportsPage";
import { ModuleSettingsPage } from "@/features/settings/ModuleSettingsPage";
import { GeneralSettingsPage } from "@/features/settings/GeneralSettingsPage";
import { NotFoundPage } from "@/features/overview/NotFoundPage";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/investigations/new" element={<NewInvestigationPage />} />
          <Route path="/investigations" element={<InvestigationsPage />} />
          <Route path="/investigations/:id" element={<InvestigationDetailPage />} />
          <Route path="/entities" element={<EntitiesPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/settings/modules" element={<ModuleSettingsPage />} />
          <Route path="/settings/general" element={<GeneralSettingsPage />} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
