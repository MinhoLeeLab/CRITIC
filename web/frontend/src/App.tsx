import { BrowserRouter, Routes, Route, Navigate, Link } from "react-router-dom";
import AppHeader from "./components/AppHeader";
import AppFooter from "./components/AppFooter";
import styles from "./components/AppShell.module.css";
import "./styles/tokens.css";
import Home from "./pages/Home";
import Search from "./pages/Search";
import CircRNAEntry from "./pages/CircRNAEntry";
import Statistics from "./pages/Statistics";
import Download from "./pages/Download";
import About from "./pages/About";
export default function App() {
  return (
    <BrowserRouter>
      <div className={styles.shell}>
        <AppHeader />
        <main className={styles.main}>
          <Routes>
            <Route path="/" element={<Home />} />
            <Route path="/search" element={<Search />} />
            <Route path="/circrna/:id" element={<CircRNAEntry />} />
            <Route path="/statistics" element={<Statistics />} />
            <Route path="/download" element={<Download />} />
            <Route path="/api-docs" element={<Navigate to="/" replace />} />
            <Route path="/about" element={<About />} />
            <Route
              path="*"
              element={
                <section className={styles.notFound}>
                  <h1>Page not found.</h1>
                  <nav aria-label="Recovery links">
                    <Link to="/">Home</Link>
                    <Link to="/search">Search</Link>
                  </nav>
                </section>
              }
            />
          </Routes>
        </main>
        <AppFooter />
      </div>
    </BrowserRouter>
  );
}
