"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, fileUrl, getProposal, type DecorItem, type Proposal } from "@/lib/api";
import { ProposalFeedback } from "@/components/ProposalFeedback";
import { formatMoney } from "@/lib/money";

function groups(items: DecorItem[]): [string, DecorItem[]][] {
  const map = new Map<string, DecorItem[]>();
  for (const item of items) map.set(item.category, [...(map.get(item.category) ?? []), item]);
  return Array.from(map.entries());
}

function longDate(value: string): string {
  const d = value ? new Date(`${value}T00:00:00`) : new Date();
  return Number.isNaN(d.getTime()) ? value : d.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}

export default function ProposalPage() {
  const { id } = useParams<{ id: string }>();
  const [p, setP] = useState<Proposal | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getProposal(id)
      .then((data) => {
        setP(data);
        document.title = `${data.studio.business_name}: ${data.style_name} proposal`;
      })
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : "The proposal could not be loaded."));
  }, [id]);

  if (!p) {
    return (
      <div className="shell">
        <p className={error ? "notice" : "muted"}>{error ?? "Preparing the proposal…"}</p>
      </div>
    );
  }

  const { studio, design, quote } = p;
  const money = (n: number) => formatMoney(n, quote?.currency ?? studio.currency);
  const title = design.mode === "interior" ? `${p.style_name} ${design.room}` : p.style_name;
  const swatches = design.palette.match(/#[0-9A-F]{6}/gi) ?? [];

  return (
    <div className="proposal-wrap" style={{ "--brand": studio.brand_colour } as React.CSSProperties}>
      <div className="proposal-bar no-print">
        <Link href="/design" className="text-button">
          Back to designing
        </Link>
        {!quote && <span className="muted">Build and save a quote to include prices.</span>}
        <button type="button" className="primary" onClick={() => window.print()}>
          Save as PDF or print
        </button>
      </div>

      <article className="proposal">
        <header className="proposal__header">
          <div>
            {studio.logo_url ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={fileUrl(studio.logo_url)} alt={studio.business_name} className="proposal__logo" />
            ) : (
              <p className="proposal__business">{studio.business_name}</p>
            )}
            {studio.tagline && <p className="proposal__tagline">{studio.tagline}</p>}
          </div>
          <div className="proposal__meta">
            <p className="proposal__kind">Design proposal</p>
            {quote?.client_name && <p>Prepared for {quote.client_name}</p>}
            {quote?.event_date && <p>{design.mode === "event" ? "Event date" : "Date"}: {longDate(quote.event_date)}</p>}
            <p>Issued {longDate("")}</p>
          </div>
        </header>

        <h1 className="proposal__title">{title}</h1>
        {design.palette && design.palette !== "Auto colours" && (
          <p className="proposal__palette">
            {swatches.map((hex) => (
              <span key={hex} className="proposal__swatch" style={{ background: hex }} />
            ))}
            {design.palette.startsWith("Custom") ? "Your chosen colours" : design.palette}
          </p>
        )}

        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={fileUrl(design.image_url)} alt={`${title} design`} className="proposal__hero" />

        <section className="proposal__pair">
          <figure>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={fileUrl(p.before_url)} alt="The space today" />
            <figcaption>The space today</figcaption>
          </figure>
          <figure>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={fileUrl(design.image_url)} alt="The proposed design" />
            <figcaption>The proposed design</figcaption>
          </figure>
        </section>

        {(p.walkthrough_url || p.reel_url) && (
          <p className="proposal__links no-print">
            {p.walkthrough_url && (
              <a href={fileUrl(p.walkthrough_url)} target="_blank" rel="noreferrer">
                Watch the walkthrough video
              </a>
            )}
            {p.reel_url && (
              <a href={fileUrl(p.reel_url)} target="_blank" rel="noreferrer">
                Watch the before and after reel
              </a>
            )}
          </p>
        )}

        {quote ? (
          <section className="proposal__section">
            <h2>Your quote</h2>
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
                <tr>
                  <th colSpan={3} scope="row">Subtotal</th>
                  <td className="num">{money(quote.totals.subtotal)}</td>
                </tr>
                {quote.totals.markup_amount > 0 && (
                  <tr>
                    <th colSpan={3} scope="row">Design and styling</th>
                    <td className="num">{money(quote.totals.markup_amount)}</td>
                  </tr>
                )}
                {quote.totals.vat_amount > 0 && (
                  <tr>
                    <th colSpan={3} scope="row">VAT ({quote.vat_percent}%)</th>
                    <td className="num">{money(quote.totals.vat_amount)}</td>
                  </tr>
                )}
                <tr className="is-total">
                  <th colSpan={3} scope="row">Total</th>
                  <td className="num">{money(quote.totals.total)}</td>
                </tr>
                <tr>
                  <th colSpan={3} scope="row">Deposit to secure ({quote.deposit_percent}%)</th>
                  <td className="num">{money(quote.totals.deposit_amount)}</td>
                </tr>
                <tr>
                  <th colSpan={3} scope="row">Balance</th>
                  <td className="num">{money(quote.totals.balance)}</td>
                </tr>
              </tfoot>
            </table>
            </div>
            {quote.notes && <p className="proposal__notes">{quote.notes}</p>}
          </section>
        ) : (
          p.items && (
            <section className="proposal__section">
              <h2>What&apos;s included</h2>
              <div className="proposal__items">
                {groups(p.items.items).map(([category, items]) => (
                  <div key={category}>
                    <h3>{category}</h3>
                    <ul>
                      {items.map((item, i) => (
                        <li key={i}>
                          {item.quantity} × {item.name}
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </section>
          )
        )}

        <ProposalFeedback designId={id} proposal={p} />

        {studio.terms && (
          <section className="proposal__section">
            <h2>Terms</h2>
            <p className="proposal__terms">{studio.terms}</p>
          </section>
        )}

        <footer className="proposal__footer">
          <p>
            <strong>{studio.business_name}</strong>
            {studio.email && <> &nbsp;|&nbsp; {studio.email}</>}
            {studio.phone && <> &nbsp;|&nbsp; {studio.phone}</>}
            {studio.website && <> &nbsp;|&nbsp; {studio.website}</>}
          </p>
          {studio.footer_note && <p className="muted">{studio.footer_note}</p>}
          <p className="proposal__credit">Visuals created with 9Gear Atelier. Final pieces may vary slightly from the images.</p>
        </footer>
      </article>
    </div>
  );
}
