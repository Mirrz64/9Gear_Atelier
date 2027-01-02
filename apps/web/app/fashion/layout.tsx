import Link from "next/link";
import { AuthGate } from "@/components/AuthGate";
import styles from "./fashion.module.css";

export default function FashionLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className={styles.root}>
      <div className={styles.page}>
        <header className={styles.bar}>
          <Link href="/fashion" className={styles.brand}>
            Atelier Fashion
          </Link>
          <nav aria-label="Main">
            <Link href="/">Home</Link>
            <Link href="/account">Account</Link>
          </nav>
        </header>
        <AuthGate>{children}</AuthGate>
      </div>
    </div>
  );
}
