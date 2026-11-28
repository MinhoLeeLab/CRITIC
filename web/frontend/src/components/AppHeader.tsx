import SearchBox from "../features/home/SearchBox";
import { NavLink, useLocation } from "react-router-dom";
import styles from "./AppShell.module.css";

export default function AppHeader() {
  const location = useLocation();
  const entry = location.pathname.startsWith("/circrna/");
  const statistics = ["/statistics", "/download", "/about"].includes(
    location.pathname,
  );
  return (
    <header className={styles.header}>
      <div className={styles.headerInner}>
        <NavLink to="/" className={styles.wordmark} aria-label="CRITIC Home">
          <svg width="30" height="30" viewBox="0 0 28 28" aria-hidden="true">
            <circle
              cx="14"
              cy="14"
              r="10"
              fill="none"
              stroke="currentColor"
              strokeWidth="3.2"
              strokeDasharray="56 6.8"
              transform="rotate(-70 14 14)"
            />
            <circle cx="14" cy="4" r="2.8" className={styles.markAccent} />
          </svg>
          <span>CRITIC</span>
        </NavLink>
        <nav aria-label="Primary" className={styles.navigation}>
          {[
            ["/", "Home"],
            ["/search", "Search"],
            ["/statistics", "Statistics"],
            ["/download", "Download"],
            ["/about", "About"],
          ].map(([path, label]) => (
            <NavLink
              key={path}
              to={path}
              end={path === "/"}
              className={({ isActive }) =>
                isActive || (entry && path === "/search")
                  ? styles.activeLink
                  : styles.navLink
              }
            >
              {label}
            </NavLink>
          ))}
        </nav>
        {(entry || statistics) && (
          <>
            <div className={styles.headerSpacer} />
            <SearchBox compact />
          </>
        )}
      </div>
    </header>
  );
}
