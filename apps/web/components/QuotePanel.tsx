"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import {
  ApiError,
  createQuote,
  getQuote,
  getStudio,
  saveQuote,
  saveStudio,
  type Quote,
  type QuoteLine,
} from "@/lib/api";
import { formatMoney } from "@/lib/money";
import { profitFor } from "@/lib/profit";

type Props = {
  /** The design's id, or the floor plan's id when `plan` is set. */
  designId: string;
  disabled?: boolean;
  /** Quote the furniture on a floor plan instead of a design's decor list. */
  plan?: boolean;
};

// Mirrors the server's sums so totals update as you type; the server recalculates on save.
function totalsFor(q: Quote) {
  const subtotal = q.lines.reduce((sum, l) => sum + l.quantity * l.unit_price, 0);
  const markup = (subtotal * q.markup_percent) / 100;
  const vat = ((subtotal + markup) * q.vat_percent) / 100;
  const total = subtotal + markup + vat;
  const deposit = (total * q.deposit_percent) / 100;
  return { subtotal, markup, vat, total, deposit, balance: total - deposit };
}

export function QuotePanel({ designId, disabled, plan = false }: Props) {
  const base = plan ? "/floorplans" : "/designs";
  const [quote, setQuote] = useState<Quote | null>(null);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  useEffect(() => {
    getQuote(designId, base)
      .then(setQuote)
      .catch(() => setQuote(null));
  }, [designId]);

  const t = useMemo(() => (quote ? totalsFor(quote) : null), [quote]);
  const profit = useMemo(() => (quote ? profitFor(quote.lines, quote.markup_percent) : null), [quote]);
  const money = (n: number) => formatMoney(n, quote?.currency ?? "GBP");
  const newPrices = quote?.lines.filter((l) => !l.priced_from && l.unit_price > 0) ?? [];

  function edit(patch: Partial<Quote>) {
    if (!quote) return;
    setQuote({ ...quote, ...patch });
    setDirty(true);
    setNote(null);
  }

  function editLine(i: number, patch: Partial<QuoteLine>) {
    if (!quote) return;
    edit({ lines: quote.lines.map((l, j) => (j === i ? { ...l, ...patch } : l)) });
  }

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  }

  const build = (refresh = false) =>
    run(async () => {
      setQuote(await createQuote(designId, refresh, base));
      setDirty(false);
    });

  const save = () =>
    run(async () => {
      if (!quote) return;
      setQuote(await saveQuote(designId, quote, base));
      setDirty(false);
      setNote("Quote saved.");
    });

  const rememberPrices = () =>
    run(async () => {
      const ref = plan ? { plan: designId } : { design: designId };
      const studio = await getStudio(ref);
      const known = new Set(studio.price_list.map((p) => p.name.toLowerCase()));
      const additions = newPrices
        .filter((l) => !known.has(l.name.toLowerCase()))
        .map((l) => ({ name: l.name, unit: l.unit, price: l.unit_price, cost: l.unit_cost ?? null }));
      await saveStudio({ ...studio, price_list: [...studio.price_list, ...additions] }, ref);
      if (quote) {
        setQuote({ ...quote, lines: quote.lines.map((l) => (l.priced_from || l.unit_price <= 0 ? l : { ...l, priced_from: l.name })) });
      }
      setNote(`${additions.length} price${additions.length === 1 ? "" : "s"} added to your price list.`);
    });

  /** A CSV grouped by supplier, for buying or hiring. It has unit prices but not your markup, so it is for you, not the client. */
  function shoppingList() {
    if (!quote) return;
    const cell = (v: string | number) => `"${String(v).replace(/"/g, '""')}"`;
    const lines = [...quote.lines].sort((a, b) => (a.supplier || "zzz").localeCompare(b.supplier || "zzz") || a.name.localeCompare(b.name));
    const rows = [["Supplier", "Item", "Quantity", "Unit", "Unit price", "Line total"], ...lines.map((l) => [
      l.supplier || "(no supplier)", l.name, l.quantity, l.unit, l.unit_price.toFixed(2), (l.quantity * l.unit_price).toFixed(2),
    ])];
    const blob = new Blob([rows.map((r) => r.map(cell).join(",")).join("\r\n")], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "shopping-list.csv";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  return (
    <section className="walk" aria-labelledby="quote-title" aria-busy={busy}>
      <h2 id="quote-title" className="decor__title">
        Quote
      </h2>

      {!quote ? (
        <div className="decor__start">
          <p className="decor__intro">
            {plan ? "Price the furniture on this plan using your price list." : "Turn the decor list into a priced quote using your price list."} Set prices in{" "}
            <Link href="/studio" className="inline-link">
              studio settings
            </Link>
            .
          </p>
          <button type="button" className="decor__action" disabled={disabled || busy} onClick={() => build()}>
            {busy ? "Building…" : "Build quote"}
          </button>
        </div>
      ) : (
        <>
          <div className="quote__client">
            <label className="quote__field">
              <span>Client</span>
              <input
                value={quote.client_name}
                placeholder="Client name"
                onChange={(e) => edit({ client_name: e.target.value })}
              />
            </label>
            <label className="quote__field">
              <span>Date</span>
              <input type="date" value={quote.event_date} onChange={(e) => edit({ event_date: e.target.value })} />
            </label>
          </div>

          <div className="quote__lines">
            <div className="quote__head" aria-hidden="true">
              <span>Item</span>
              <span>Qty</span>
              <span>Unit price</span>
              <span>Unit cost</span>
              <span>Total</span>
            </div>
            {quote.lines.map((line, i) => (
              <div key={i} className={`quote__line${line.unit_price === 0 ? " is-unpriced" : ""}`}>
                <input
                  aria-label="Item"
                  value={line.name}
                  onChange={(e) => editLine(i, { name: e.target.value, priced_from: null })}
                />
                <input
                  aria-label={`Quantity for ${line.name}`}
                  type="number"
                  min={0}
                  value={line.quantity}
                  onChange={(e) => editLine(i, { quantity: Number(e.target.value) || 0 })}
                />
                <input
                  aria-label={`Unit price for ${line.name}`}
                  type="number"
                  min={0}
                  step="0.01"
                  value={line.unit_price}
                  onChange={(e) => editLine(i, { unit_price: Number(e.target.value) || 0 })}
                />
                <input
                  aria-label={`Unit cost for ${line.name}`}
                  type="number"
                  min={0}
                  step="0.01"
                  placeholder="Cost"
                  value={line.unit_cost ?? ""}
                  onChange={(e) => editLine(i, { unit_cost: e.target.value === "" ? null : Number(e.target.value) })}
                />
                <span className="quote__total">{money(line.quantity * line.unit_price)}</span>
                <button
                  type="button"
                  className="quote__remove"
                  aria-label={`Remove ${line.name}`}
                  onClick={() => edit({ lines: quote.lines.filter((_, j) => j !== i) })}
                >
                  ×
                </button>
              </div>
            ))}
            <button
              type="button"
              className="chip"
              onClick={() =>
                edit({
                  lines: [
                    ...quote.lines,
                    { name: "New item", category: "Other", quantity: 1, unit: "each", unit_price: 0, priced_from: null },
                  ],
                })
              }
            >
              Add line
            </button>
          </div>

          {quote.lines.some((l) => l.unit_price === 0) && (
            <p className="decor__note">Highlighted lines have no price yet. Type one in, then add them to your price list for next time.</p>
          )}

          <div className="quote__rates">
            {(
              [
                ["markup_percent", "Markup %"],
                ["vat_percent", "VAT %"],
                ["deposit_percent", "Deposit %"],
              ] as const
            ).map(([key, label]) => (
              <label key={key} className="quote__field">
                <span>{label}</span>
                <input
                  type="number"
                  min={0}
                  step="0.5"
                  value={quote[key]}
                  onChange={(e) => edit({ [key]: Number(e.target.value) || 0 } as Partial<Quote>)}
                />
              </label>
            ))}
          </div>

          {t && (
            <dl className="quote__sums">
              <div>
                <dt>Subtotal</dt>
                <dd>{money(t.subtotal)}</dd>
              </div>
              {quote.markup_percent > 0 && (
                <div>
                  <dt>Design and styling ({quote.markup_percent}%)</dt>
                  <dd>{money(t.markup)}</dd>
                </div>
              )}
              {quote.vat_percent > 0 && (
                <div>
                  <dt>VAT ({quote.vat_percent}%)</dt>
                  <dd>{money(t.vat)}</dd>
                </div>
              )}
              <div className="is-total">
                <dt>Total</dt>
                <dd>{money(t.total)}</dd>
              </div>
              <div>
                <dt>Deposit ({quote.deposit_percent}%)</dt>
                <dd>{money(t.deposit)}</dd>
              </div>
            </dl>
          )}

          {profit && quote.lines.length > 0 && (
            <div className="quote__profit">
              <h3 className="decor__category">Your profit (clients never see this)</h3>
              {profit.costed === 0 ? (
                <p className="decor__note">Add what each item costs you to see your profit.</p>
              ) : (
                <dl className="quote__sums">
                  <div>
                    <dt>Your costs</dt>
                    <dd>{money(profit.cost)}</dd>
                  </div>
                  <div className="is-total">
                    <dt>Profit before VAT</dt>
                    <dd>{money(profit.profit)}</dd>
                  </div>
                  {profit.margin !== null && (
                    <div>
                      <dt>Margin</dt>
                      <dd>{profit.margin.toFixed(1)}%</dd>
                    </div>
                  )}
                </dl>
              )}
              {profit.costed > 0 && profit.uncosted > 0 && (
                <p className="decor__note">
                  {profit.uncosted} line{profit.uncosted === 1 ? " has" : "s have"} no cost, so {profit.uncosted === 1 ? "it is" : "they are"} left out.
                </p>
              )}
            </div>
          )}

          {error && (
            <p className="notice" role="alert">
              {error}
            </p>
          )}
          {note && <p className="decor__note" role="status">{note}</p>}

          <div className="decor__buttons">
            <button type="button" className="decor__action" disabled={busy || !dirty} onClick={save}>
              {busy ? "Saving…" : dirty ? "Save quote" : "Saved"}
            </button>
            {dirty ? (
              <span className="decor__note">Save to update the proposal.</span>
            ) : plan ? null : (
              <Link href={`/proposal/${designId}`} target="_blank" className="decor__action decor__action--link">
                Open proposal
              </Link>
            )}
          </div>
          <div className="decor__buttons">
            {newPrices.length > 0 && (
              <button type="button" className="chip" disabled={busy} onClick={rememberPrices}>
                Add {newPrices.length} new price{newPrices.length === 1 ? "" : "s"} to my price list
              </button>
            )}
            <button type="button" className="chip" disabled={busy || !quote || quote.lines.length === 0} onClick={shoppingList}>
              Download shopping list (CSV)
            </button>
            <button type="button" className="chip" disabled={busy} onClick={() => build(true)}>
              Rebuild from decor list
            </button>
          </div>
        </>
      )}
    </section>
  );
}
