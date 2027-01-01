"use client";

import { useEffect, useState } from "react";
import { ApiError, getReferral, redeemReferral, type Referral } from "@/lib/api";

/** Share a code; when a friend who used it first buys credits, you both get a bonus. Hidden while referrals are switched off. */
export function ReferralSection() {
  const [info, setInfo] = useState<Referral | null>(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ text: string; error?: boolean } | null>(null);

  useEffect(() => {
    getReferral().then(setInfo).catch(() => setInfo(null));
  }, []);

  if (!info?.enabled) return null;

  async function redeem() {
    setBusy(true);
    setMessage(null);
    try {
      setInfo(await redeemReferral(code));
      setCode("");
      setMessage({ text: `Code accepted. When you first buy credits, you and your friend each get ${info?.credits} credits.` });
    } catch (err) {
      setMessage({ text: err instanceof ApiError ? err.message : "That code could not be used.", error: true });
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="ref-h">
      <h2 id="ref-h">Invite a friend</h2>
      <p>
        Share your code: <code>{info.code}</code>. When a friend enters it in their first {14} days and then buys credits,
        you each get {info.credits} credits. {info.rewarded_count > 0 && `So far ${info.rewarded_count} of up to ${info.max} friends have joined.`}
      </p>
      {!info.redeemed && (
        <>
          <label className="field">
            <span className="field__label">Have a friend&apos;s code?</span>
            <input value={code} onChange={(e) => setCode(e.target.value)} autoComplete="off" maxLength={12} />
          </label>
          <button type="button" className="secondary" disabled={busy || !code.trim()} onClick={redeem}>
            Use code
          </button>
        </>
      )}
      {message && (
        <p className={message.error ? "field__help is-error" : "muted"} role={message.error ? "alert" : "status"}>
          {message.text}
        </p>
      )}
    </section>
  );
}
