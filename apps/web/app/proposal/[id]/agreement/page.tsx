"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, getAgreement, type Agreement } from "@/lib/api";
import { formatMoney } from "@/lib/money";

const when = (seconds: number) =>
  new Date(seconds * 1000).toLocaleString("en-GB", { dateStyle: "long", timeStyle: "short" });

/** The signed copy, shown from the saved record rather than the live quote, so later edits don't change it. */
export default function AgreementPage() {
  const { id } = useParams<{ id: string }>();
  const [a, setA] = useState<Agreement | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getAgreement(id)
      .then(setA)
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : "The agreement could not be loaded."));
  }, [id]);

  if (!a) {
    return (
      <div className="shell">
        <p className={error ? "notice" : "muted"}>{error ?? "Loading the signed copy…"}</p>
      </div>
    );
  }

  const { studio, terms, quote } = a.document;
  const money = (n: number) => formatMoney(n, quote.currency);
  const { totals } = quote;
  const sums: [string, number][] = [
    ["Subtotal", totals.subtotal],
    ["Design and styling", totals.markup_amount],
    [`VAT (${quote.vat_percent}%)`, totals.vat_amount],
    ["Total", totals.total],
    [`Deposit (${quote.deposit_percent}%)`, totals.deposit_amount],
    ["Balance", totals.balance],
  ];

  return (
    <div className="proposal-wrap">
      <div className="proposal-bar no-print">
        <Link href={`/proposal/${id}`} className="text-button">
          Back to the proposal
        </Link>
        <button type="button" className="primary" onClick={() => window.print()}>
          Save as PDF or print
        </button>
      </div>

      <article className="proposal">
        <h1 className="proposal__title">Signed agreement</h1>
        <p>
          {studio.business_name}
          {studio.email && ` | ${studio.email}`}
          {studio.phone && ` | ${studio.phone}`}
        </p>
        {quote.client_name && <p>Prepared for {quote.client_name}</p>}
        {quote.event_date && <p>Date: {quote.event_date}</p>}
        {a.withdrawn_at && <p className="notice">This approval was reopened on {when(a.withdrawn_at)}.</p>}
        {!a.withdrawn_at && a.changed_since && (
          <p className="notice">The proposal has changed since this was signed. This copy shows what was signed.</p>
        )}

        <section className="proposal__section">
          <h2>Quote</h2>
          <div className="proposal__table-wrap">
            <table className="proposal__table">
              <thead>
                <tr>
                  <th scope="col">Item</th>
                  <th scope="col" className="num">Qty</th>
                  <th scope="col" className="num">Unit price</th>
                  <th scope="col" className="num">Amount</th>
                </tr>
              </thead>
              <tbody>
                {quote.lines.map((l, i) => (
                  <tr key={i}>
                    <td>
                      {l.name}
                      {l.unit !== "each" && <span className="proposal__unit"> ({l.unit})</span>}
                    </td>
                    <td className="num">{l.quantity}</td>
                    <td className="num">{money(l.unit_price)}</td>
                    <td className="num">{money(l.line_total ?? l.quantity * l.unit_price)}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                {sums.map(([label, value]) => (
                  <tr key={label} className={label === "Total" ? "is-total" : undefined}>
                    <th colSpan={3} scope="row">{label}</th>
                    <td className="num">{money(value)}</td>
                  </tr>
                ))}
              </tfoot>
            </table>
          </div>
          {quote.notes && <p className="proposal__notes">{quote.notes}</p>}
        </section>

        {terms && (
          <section className="proposal__section">
            <h2>Terms</h2>
            <p className="proposal__terms">{terms}</p>
          </section>
        )}

        <section className="proposal__section">
          <h2>Signature</h2>
          <p>
            Signed by typing the name <strong>{a.name}</strong> on {when(a.signed_at)}.
          </p>
          <p className="muted">Reference {a.fingerprint.slice(0, 16)}</p>
        </section>
      </article>
    </div>
  );
}
