import { Navigate, Route, Routes } from "react-router-dom";
import AppLayout from "./components/AppLayout";
import ConsulterPage from "./pages/ConsulterPage";
import DiscuterPage from "./pages/DiscuterPage";
import EnrichirPage from "./pages/EnrichirPage";
import MemoirePage from "./pages/MemoirePage";
import CoutsPage from "./pages/CoutsPage";
import SystemePage from "./pages/SystemePage";

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<Navigate to="/discuter" replace />} />
        <Route path="discuter" element={<DiscuterPage />} />
        <Route path="enrichir" element={<EnrichirPage />} />
        <Route path="memoire" element={<MemoirePage />} />
        <Route path="consulter" element={<ConsulterPage />} />
        <Route path="couts" element={<CoutsPage />} />
        <Route path="systeme" element={<SystemePage />} />
      </Route>
    </Routes>
  );
}
