import { Link } from "react-router-dom";
import styles from "./AppShell.module.css";

export default function AppFooter() {
  return (
    <footer className={styles.footer}>
      <div className={styles.footerInner}>
        <div className={styles.identity}>
          <span className={styles.footerWordmark}>CRITIC</span>
          <span>Circular RNA Interaction and Transcript Isoform Catalog</span>
          <span>Minho Lee Lab @ Dongguk University</span>
        </div>
        <div className={styles.resources}>
          <span className={styles.footerHeading}>Resource</span>
          <Link to="/search">Search</Link>
          <Link to="/statistics">Statistics</Link>
          <Link to="/download">Download</Link>
          <Link to="/about">About &amp; citation</Link>
        </div>
        <div className={styles.contact}>
          <span className={styles.footerHeading}>Contact</span>
          <a href="mailto:hambokk1219@dgu.ac.kr">hambokk1219@dgu.ac.kr</a>
        </div>
      </div>
    </footer>
  );
}
