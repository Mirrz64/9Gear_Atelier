"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { AccountBar } from "@/components/AccountBar";
import { AuthGate } from "@/components/AuthGate";
import { useAccount } from "@/lib/account";
import {
  ApiError,
  confirmOrder,
  getOrders,
  getPacks,
  getStudio,
  startCheckout,
  type Order,
  type Pack,
  type PayProvider,
} from "@/lib/api";
import { formatMoney } from "@/lib/money";

const PAY_LABELS: Record<string, { title: string; detail: string }> = {
  GBP: { title: "Pay in pounds", detail: "Card, Apple Pay or Google Pay, through Stripe" },
  NGN: { title: "Pay in naira", detail: "Card, bank transfer or USSD, through Paystack" },
};

type Notice = { tone: "good" | "wait" | "bad"; text: string };

function Credits() {
  const me = useAccount();
  const [packs, setPacks] = useState<Pack[]>([]);
  const [providers, setProviders] = useState<PayProvider[]>([]);
  const [currency, setCurrency] = useState("GBP");
  const [orders, setOrders] = useState<Order[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const polls = useRef(0);

  useEffect(() => {
    getPacks()
      .then((r) => {
        setPacks(r.packs);
        setProviders(r.providers);
      })
      .catch((err: unknown) => setNotice({ tone: "bad", text: err instanceof ApiError ? err.message : "Packs could not be loaded." }));
    getStudio()
      .then((s) => setCurrency(s.currency === "NGN" ? "NGN" : "GBP"))
      .catch(() => undefined);
    getOrders()
      .then((r) => setOrders(r.orders))
      .catch(() => undefined);

    // Back from Stripe or Paystack: /credits?order=<id>
    const params = new URLSearchParams(window.location.search);
    const orderId = params.get("order");
    if (orderId) check(orderId, params.has("cancelled"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function check(orderId: string, cancelled: boolean) {
    try {
      const r = await confirmOrder(orderId);
      if (r.status === "paid") {
        setNotice({ tone: "good", text: `Payment received. ${r.order.credits} credits added, and you now have ${r.credits}.` });
        window.history.replaceState(null, "", "/credits");
        getOrders().then((o) => setOrders(o.orders)).catch(() => undefined);
      } else if (r.status === "pending" && !cancelled && polls.current < 10) {
        // Some payments (bank transfer, USSD) take a little while to confirm.
        polls.current += 1;
        setNotice({ tone: "wait", text: "Confirming your payment. This can take a minute for bank transfers…" });
        setTimeout(() => check(orderId, false), 4000);
      } else if (r.status === "pending" || r.status === "failed") {
        setNotice({
          tone: cancelled || r.status === "failed" ? "bad" : "wait",
          text:
            cancelled || r.status === "failed"
              ? "The payment wasn't completed, so nothing was charged. You can try again below."
              : "We haven't had confirmation yet. If you paid, your credits will appear shortly; refresh this page in a few minutes.",
        });
      } else {
        setNotice({ tone: "bad", text: "The payment didn't match this order, so no credits were added. Please contact us and we'll sort it out." });
      }
    } catch (err) {
      setNotice({ tone: "bad", text: err instanceof ApiError ? err.message : "We couldn't check the payment. Refresh to try again." });
    }
  }

  async function buy(pack: Pack) {
    const provider = providers.find((p) => p.currency === currency);
    if (!provider) return;
    setBusy(pack.key);
    setNotice(null);
    try {
      const { url } = await startCheckout(pack.key, provider.key);
      window.location.href = url; // the provider's secure payment page
    } catch (err) {
      setNotice({ tone: "bad", text: err instanceof ApiError ? err.message : "The payment page couldn't be opened." });
      setBusy(null);
    }
  }

  const available = packs.filter((p) => p.prices[currency]);
  const currencies = providers.map((p) => p.currency);

  return (
    <div className="shell">
      <header className="masthead">
        <Link href="/design" className="wordmark">
          9Gear Atelier
        </Link>
        <AccountBar />
      </header>

      <h1 className="page-title">Credits</h1>
      {me && (
        <p className="credits__balance">
          You have <strong>{me.credits}</strong> credit{me.credits === 1 ? "" : "s"}.
        </p>
      )}

      {notice && (
        <p className={`credits__notice is-${notice.tone}`} role={notice.tone === "bad" ? "alert" : "status"}>
          {notice.text}
        </p>
      )}

      {currencies.length > 1 && (
        <div className="credits__pay" role="radiogroup" aria-label="How you'd like to pay">
          {currencies.map((c) => (
            <button
              key={c}
              type="button"
              role="radio"
              aria-checked={currency === c}
              className={`credits__pay-option${currency === c ? " is-on" : ""}`}
              onClick={() => setCurrency(c)}
            >
              <span className="credits__pay-title">{PAY_LABELS[c]?.title ?? c}</span>
              <span className="credits__pay-detail">{PAY_LABELS[c]?.detail}</span>
            </button>
          ))}
        </div>
      )}

      <ul className="packs">
        {available.map((pack) => {
          const price = pack.prices[currency];
          return (
            <li key={pack.key} className="pack">
              <p className="pack__name">{pack.name}</p>
              <p className="pack__credits">{pack.credits} credits</p>
              <p className="pack__price">{formatMoney(price, currency)}</p>
              <p className="pack__unit">{formatMoney(price / pack.credits, currency)} per credit</p>
              <button type="button" className="primary" disabled={busy !== null} onClick={() => buy(pack)}>
                {busy === pack.key ? "Opening secure checkout…" : `Buy ${pack.name}`}
              </button>
            </li>
          );
        })}
      </ul>

      {me && (
        <section className="credits__costs">
          <h2 className="group__title">What credits buy</h2>
          <ul>
            <li>One design option: {me.costs.design_option} credit{me.costs.design_option === 1 ? "" : "s"}</li>
            <li>A change to a design: {me.costs.refine}</li>
            <li>A decor list: {me.costs.items}</li>
            <li>A walkthrough video: {me.costs.walkthrough}</li>
            {"floorplan" in me.costs && <li>Reading a floor plan: {(me.costs as Record<string, number>).floorplan}</li>}
            {"furnish_room" in me.costs && <li>Furnishing a room: {(me.costs as Record<string, number>).furnish_room}</li>}
            {"topdown_render" in me.costs && <li>Styled top-down picture: {(me.costs as Record<string, number>).topdown_render}</li>}
            <li>Reveal reels, fabric colour match, quotes and proposals: free</li>
          </ul>
          <p className="field__help">If an AI step fails, its credits are returned automatically. Credits don&apos;t expire.</p>
        </section>
      )}

      {orders.length > 0 && (
        <section className="credits__history">
          <h2 className="group__title">Your purchases</h2>
          <table className="proposal__table">
            <thead>
              <tr>
                <th scope="col">Date</th>
                <th scope="col">Credits</th>
                <th scope="col" className="num">Amount</th>
                <th scope="col">Status</th>
              </tr>
            </thead>
            <tbody>
              {orders.map((o) => (
                <tr key={o.id}>
                  <td>{new Date(o.created_at * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}</td>
                  <td>{o.credits}</td>
                  <td className="num">{formatMoney(o.amount_minor / 100, o.currency)}</td>
                  <td>{{ paid: "Paid", pending: "Not completed", failed: "Not completed", mismatch: "Needs checking" }[o.status]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </div>
  );
}

export default function CreditsPage() {
  return (
    <AuthGate>
      <Credits />
    </AuthGate>
  );
}
