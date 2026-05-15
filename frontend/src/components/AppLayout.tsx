import { NavLink, Outlet, useLocation } from "react-router-dom";
import { getApiBaseUrl } from "../api";
import "../App.css";

const NAV_ITEMS = [
  { to: "/discuter", label: "Discuter" },
  { to: "/enrichir", label: "Enrichir" },
  { to: "/memoire", label: "Mémoire" },
  { to: "/consulter", label: "Consulter" },
  { to: "/couts", label: "Coûts" },
  { to: "/systeme", label: "Système" },
] as const;

export default function AppLayout() {
  const { pathname } = useLocation();
  const layoutClass = pathname === "/couts" ? "layout layoutWide" : "layout";

  return (
    <div className={layoutClass}>
      <header className="header">
        <h1>Digital Twin — POC</h1>
        <p className="subtitle">
          Interface minimale branchée sur l’API (<code>{getApiBaseUrl()}</code>)
        </p>
        <nav className="appNav" aria-label="Actions métier">
          {NAV_ITEMS.map(({ to, label }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) => (isActive ? "navLink navLinkActive" : "navLink")}
            >
              {label}
            </NavLink>
          ))}
        </nav>
      </header>
      <Outlet />
    </div>
  );
}
