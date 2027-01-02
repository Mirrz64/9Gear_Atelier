"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AccountBar } from "@/components/AccountBar";
import { AuthGate } from "@/components/AuthGate";
import { ReferralSection } from "@/components/ReferralSection";
import { TeamSection } from "@/components/TeamSection";
import { useAccount } from "@/lib/account";
import { ApiError, deleteMyAccount, downloadMyData, type DeletedAccount } from "@/lib/api";
import { supabase } from "@/lib/supabase";

export default function AccountPage() {
  return (
    <AuthGate>
      <Account />
    </AuthGate>
  );
}

function Account() {
  const me = useAccount();
  const router = useRouter();
  const [busy, setBusy] = useState<"download" | "delete" | null>(null);
  const [typed, setTyped] = useState("");
  const [message, setMessage] = useState<{ text: string; error?: boolean } | null>(null);
  const [deleted, setDeleted] = useState<DeletedAccount | null>(null);

  const fail = (err: unknown, fallback: string) =>
    setMessage({ text: err instanceof ApiError ? err.message : fallback, error: true });

  async function download() {
    setBusy("download");
    setMessage(null);
    try {
      await downloadMyData();
      setMessage({ text: "Your data was downloaded as a file." });
    } catch (err) {
      fail(err, "Your data could not be downloaded.");
    } finally {
      setBusy(null);
    }
  }

  async function remove() {
    setBusy("delete");
    setMessage(null);
    try {
      const result = await deleteMyAccount();
      await supabase?.auth.signOut();
      setDeleted(result);
    } catch (err) {
      fail(err, "Your account could not be deleted.");
    } finally {
      setBusy(null);
    }
  }

  if (deleted) {
    return (
      <div className="shell">
        <header className="masthead">
          <Link href="/" className="wordmark">
            9Gear Atelier
          </Link>
        </header>
        <h1 className="page-title">Your account has been deleted</h1>
        <p>
          We removed {deleted.designs_removed} design{deleted.designs_removed === 1 ? "" : "s"} and{" "}
          {deleted.floor_plans_removed} floor plan{deleted.floor_plans_removed === 1 ? "" : "s"} and {deleted.fashion_profiles_removed ?? 0} fashion profile
          {deleted.fashion_profiles_removed === 1 ? "" : "s"}, along with your photos,
          studio settings and email address. {deleted.note}
        </p>
        {!deleted.sign_in_removed && (
          <p className="muted">
            Your sign-in itself may still exist. If you want it removed too, email us and we will remove it.
          </p>
        )}
        <p>
          <button type="button" className="secondary" onClick={() => router.replace("/login")}>
            Back to sign in
          </button>
        </p>
      </div>
    );
  }

  return (
    <div className="shell">
      <header className="masthead">
        <Link href="/" className="wordmark">
          9Gear Atelier
        </Link>
        <AccountBar current="account" />
      </header>

      <h1 className="page-title">Your account</h1>
      {me && <p className="muted">Signed in as {me.email}</p>}

      <TeamSection />

      <ReferralSection />

      <section aria-labelledby="download-h">
        <h2 id="download-h">Download your data</h2>
        <p>
          Get everything we hold about you in one file: your account, credit history, orders, designs with their quotes,
          floor plans, studio settings, fashion profiles and wardrobes. Room pictures are listed by link and stay available
          while your account exists.
        </p>
        <button type="button" className="secondary" disabled={busy !== null} onClick={download}>
          {busy === "download" ? "Preparing…" : "Download my data"}
        </button>
      </section>

      <section aria-labelledby="delete-h">
        <h2 id="delete-h">Delete your account</h2>
        <p>
          This permanently removes your designs, floor plans, room photos, studio settings, fashion profiles, wardrobes,
          body photos and email address. It can&apos;t
          be undone. Payment records are kept without your email, because we have to keep them for accounting. Any credits
          you have left are lost.
        </p>
        <label className="field">
          <span className="field__label">Type DELETE to confirm</span>
          <input value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" disabled={busy !== null} />
        </label>
        <p>
          <button
            type="button"
            className="secondary"
            disabled={busy !== null || typed.trim().toUpperCase() !== "DELETE"}
            onClick={remove}
          >
            {busy === "delete" ? "Deleting…" : "Delete my account"}
          </button>
        </p>
      </section>

      {message && (
        <p className={message.error ? "field__help is-error" : "muted"} role={message.error ? "alert" : "status"}>
          {message.text}
        </p>
      )}
    </div>
  );
}
