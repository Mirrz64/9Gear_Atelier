"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AUTH_ENABLED, supabase } from "@/lib/supabase";

/** Shows the page only to signed-in users; everyone else goes to the sign-in page. */
export function AuthGate({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [ready, setReady] = useState(!AUTH_ENABLED);

  useEffect(() => {
    if (!supabase) return;
    supabase.auth.getSession().then(({ data }) => {
      if (data.session) setReady(true);
      else router.replace("/login");
    });
    const { data } = supabase.auth.onAuthStateChange((_event, session) => {
      if (!session) router.replace("/login");
    });
    return () => data.subscription.unsubscribe();
  }, [router]);

  if (!ready) {
    return (
      <div className="shell">
        <p className="muted">Checking your sign-in…</p>
      </div>
    );
  }
  return <>{children}</>;
}
