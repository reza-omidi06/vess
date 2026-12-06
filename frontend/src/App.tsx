import { Navigate, Route, Routes } from "react-router-dom";

import AppLayout from "./components/AppLayout";
import RequireAuth from "./components/RequireAuth";
import CamerasPage from "./features/cameras/CamerasPage";
import DashboardPage from "./features/dashboard/DashboardPage";
import EventsPage from "./features/events/EventsPage";
import LiveViewPage from "./features/liveview/LiveViewPage";
import LoginPage from "./features/auth/LoginPage";
import PlaybackPage from "./features/playback/PlaybackPage";
import RolesPage from "./features/users/RolesPage";
import UsersPage from "./features/users/UsersPage";
import AnalyticsPage from "./features/analytics/AnalyticsPage";
import AccessPage from "./features/access/AccessPage";
import MapsPage from "./features/maps/MapsPage";
import FederationPage from "./features/federation/FederationPage";
import EvidencePage from "./features/evidence/EvidencePage";
import ReportsPage from "./features/reports/ReportsPage";
import HealthPage from "./features/health/HealthPage";
import RulesPage from "./features/rules/RulesPage";
import StorageSettingsPage from "./features/settings/StorageSettingsPage";

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        element={
          <RequireAuth>
            <AppLayout />
          </RequireAuth>
        }
      >
        <Route path="/" element={<DashboardPage />} />
        <Route path="/live" element={<LiveViewPage />} />
        <Route path="/playback" element={<PlaybackPage />} />
        <Route path="/cameras" element={<CamerasPage />} />
        <Route path="/analytics" element={<AnalyticsPage />} />
        <Route path="/access" element={<AccessPage />} />
        <Route path="/maps" element={<MapsPage />} />
        <Route path="/federation" element={<FederationPage />} />
        <Route path="/evidence" element={<EvidencePage />} />
        <Route path="/automation" element={<Navigate to="/rules?source=event" replace />} />
        <Route path="/reports" element={<ReportsPage />} />
        <Route path="/health" element={<HealthPage />} />
        <Route path="/events" element={<EventsPage />} />
        <Route path="/rules" element={<RulesPage />} />
        <Route path="/settings/users" element={<UsersPage />} />
        <Route path="/settings/roles" element={<RolesPage />} />
        <Route path="/settings/storage" element={<StorageSettingsPage />} />
        <Route path="/users" element={<Navigate to="/settings/users" replace />} />
        <Route path="/roles" element={<Navigate to="/settings/roles" replace />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
