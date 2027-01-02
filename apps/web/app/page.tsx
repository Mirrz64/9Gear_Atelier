"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { INTERIORS_OPEN } from "@/lib/products";
import { AUTH_ENABLED, supabase } from "@/lib/supabase";
import styles from "./hub.module.css";

export default function Home() {
  const [signedIn, setSignedIn] = useState(!AUTH_ENABLED);

  useEffect(() => {
    supabase?.auth.getSession().then(({ data }) => setSignedIn(Boolean(data.session)));
  }, []);

  const interiors = (
    <>
      <h2>Interior decor</h2>
      <p>Photos of rooms and venues turned into designs, quotes and walkthroughs.</p>
    </>
  );

  return (
    <div className={styles.hub}>
      <header className={styles.bar}>
        <span className="wordmark">9Gear Atelier</span>
        <nav aria-label="Main">
          {signedIn ? (
            AUTH_ENABLED && <Link href="/account">Account</Link>
          ) : (
            <>
              <Link href="/login">Sign in</Link>
              <Link href="/login?mode=signup">Start free</Link>
            </>
          )}
        </nav>
      </header>

      <main>
        <h1 className={styles.title}>What are we styling today?</h1>
        <p className={styles.lede}>One account for everything Atelier does.</p>
        <div className={styles.tiles}>
          <Link href="/fashion" className={styles.fashion}>
            <h2>Fashion</h2>
            <p>Profiles and wardrobes, for yourself or your clients. Outfit suggestions and try-on are on the way.</p>
            <span className={styles.go}>Open fashion →</span>
          </Link>
          {INTERIORS_OPEN ? (
            <Link href="/interiors" className={styles.interiors}>
              {interiors}
              <span className={styles.go}>Open interiors →</span>
            </Link>
          ) : (
            <div className={styles.soon}>
              {interiors}
              <span className={styles.go}>Coming soon</span>
            </div>
          )}
        </div>
      </main>

      <footer className={styles.foot}>9Gear Atelier is made by 9Gear Tech.</footer>
    </div>
  );
}
