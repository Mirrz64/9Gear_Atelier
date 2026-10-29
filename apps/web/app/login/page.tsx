"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AUTH_ENABLED, supabase } from "@/lib/supabase";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [signingUp, setSigningUp] = useState(false);

  useEffect(() => {
    setSigningUp(new URLSearchParams(window.location.search).get("mode") === "signup");
    if (!supabase) {
      router.replace("/design"); // local dev mode has no sign-in
      return;
    }
    supabase.auth.getSession().then(({ data }) => {
      if (data.session) router.replace("/design");
    });
    const { data } = supabase.auth.onAuthStateChange((_event, session) => {
      if (session) router.replace("/design");
    });
    return () => data.subscription.unsubscribe();
  }, [router]);

  async function sendLink() {
    if (!supabase) return;
    setBusy(true);
    setError(null);
    const { error: err } = await supabase.auth.signInWithOtp({
      email: email.trim(),
      options: { emailRedirectTo: `${window.location.origin}/login` },
    });
    setBusy(false);
    if (err) setError(err.message);
    else setSent(true);
  }

  async function google() {
    if (!supabase) return;
    const { error: err } = await supabase.auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: `${window.location.origin}/login` },
    });
    if (err) setError(err.message);
  }

  if (!AUTH_ENABLED) return null;

  return (
    <div className="login">
      <div className="login__card">
        <Link href="/" className="wordmark">
          9Gear Atelier
        </Link>
        <p className="masthead__line">Design any room or venue from a photo.</p>

        {sent ? (
          <div className="login__sent" role="status">
            <h1 className="group__title">Check your email</h1>
            <p>
              We sent a sign-in link to <strong>{email.trim()}</strong>. Open it on this device to continue.
            </p>
            <button type="button" className="text-button" onClick={() => setSent(false)}>
              Use a different email
            </button>
          </div>
        ) : (
          <form
            className="login__form"
            onSubmit={(e) => {
              e.preventDefault();
              if (email.includes("@")) sendLink();
            }}
          >
            <h1 className="group__title">{signingUp ? "Create your free account" : "Sign in to Atelier"}</h1>
            <button type="button" className="secondary login__google" onClick={google}>
              Continue with Google
            </button>
            <p className="login__or">or use your email</p>
            <label htmlFor="email" className="field__label">
              Email
            </label>
            <input
              id="email"
              type="email"
              autoComplete="email"
              required
              className="field__input"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            <button type="submit" className="primary" disabled={busy || !email.includes("@")}>
              {busy ? "Sending…" : "Email me a sign-in link"}
            </button>
            <p className="field__help">
              {signingUp
                ? "No password needed. We'll email you a link, and you start with free credits to try everything."
                : "New here? The same link creates your account, with free credits to try everything."}
            </p>
          </form>
        )}
        {error && (
          <p className="notice" role="alert">
            {error}
          </p>
        )}
      </div>
    </div>
  );
}
