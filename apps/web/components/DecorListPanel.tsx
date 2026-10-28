"use client";

import { useState } from "react";
import { ApiError, getDecorList, type DecorItem, type DecorList } from "@/lib/api";

type Props = {
  designId: string;
  fileStem: string;
  disabled?: boolean;
  cost?: number;
};

function groupByCategory(items: DecorItem[]): [string, DecorItem[]][] {
  const groups = new Map<string, DecorItem[]>();
  for (const item of items) {
    groups.set(item.category, [...(groups.get(item.category) ?? []), item]);
  }
  return Array.from(groups.entries());
}

function describe(item: DecorItem): string {
  return [item.details, item.size].filter(Boolean).join(", ");
}

function asText(list: DecorList): string {
  const lines = [list.summary, ""];
  for (const [category, items] of groupByCategory(list.items)) {
    lines.push(category);
    for (const item of items) {
      const extra = describe(item);
      lines.push(`- ${item.quantity} x ${item.name}${extra ? ` (${extra})` : ""}`);
    }
    lines.push("");
  }
  return lines.join("\n").trim();
}

function asCsv(list: DecorList): string {
  const cell = (v: string | number | null) => `"${String(v ?? "").replace(/"/g, '""')}"`;
  const rows = [["Category", "Item", "Quantity", "Details", "Approx. size"]];
  for (const i of list.items) rows.push([i.category, i.name, String(i.quantity), i.details, i.size ?? ""]);
  return rows.map((r) => r.map(cell).join(",")).join("\r\n");
}

export function DecorListPanel({ designId, fileStem, disabled, cost }: Props) {
  const [list, setList] = useState<DecorList | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  async function load(refresh = false) {
    setLoading(true);
    setError(null);
    try {
      setList(await getDecorList(designId, refresh));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The decor list could not be made. Try again.");
    } finally {
      setLoading(false);
    }
  }

  async function copy() {
    if (!list) return;
    try {
      await navigator.clipboard.writeText(asText(list));
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setError("Copying isn't allowed in this browser. Use Download CSV instead.");
    }
  }

  function downloadCsv() {
    if (!list) return;
    const url = URL.createObjectURL(new Blob(["\ufeff" + asCsv(list)], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `${fileStem}-decor-list.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  return (
    <section className="decor" aria-labelledby="decor-title" aria-busy={loading}>
      <h2 id="decor-title" className="decor__title">
        Decor list
      </h2>

      {!list && (
        <div className="decor__start">
          <p className="decor__intro">Get an itemised list of everything in this design, ready to quote from.</p>
          <button type="button" className="decor__action" disabled={disabled || loading} onClick={() => load()}>
            {loading ? "Listing items…" : `List the items${cost ? ` (${cost} credit${cost === 1 ? "" : "s"})` : ""}`}
          </button>
        </div>
      )}

      {error && (
        <p className="notice" role="alert">
          {error}
        </p>
      )}

      {list && (
        <>
          {list.summary && <p className="decor__summary">{list.summary}</p>}
          <div className="decor__groups">
            {groupByCategory(list.items).map(([category, items]) => (
              <div key={category} className="decor__group">
                <h3 className="decor__category">{category}</h3>
                <ul className="decor__items">
                  {items.map((item, index) => (
                    <li key={`${item.name}-${index}`} className="decor__item">
                      <span className="decor__qty">{item.quantity}</span>
                      <span>
                        <span className="decor__name">{item.name}</span>
                        {describe(item) && <span className="decor__meta">{describe(item)}</span>}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
          <p className="decor__note">Quantities and sizes are estimated from the image. Check them on site before quoting.</p>
          <div className="decor__buttons">
            <button type="button" className="chip" onClick={copy}>
              {copied ? "Copied" : "Copy list"}
            </button>
            <button type="button" className="chip" onClick={downloadCsv}>
              Download CSV
            </button>
            <button type="button" className="chip" disabled={disabled || loading} onClick={() => load(true)}>
              {loading ? "Listing items…" : `Make the list again${cost ? ` (${cost} credit${cost === 1 ? "" : "s"})` : ""}`}
            </button>
          </div>
        </>
      )}
    </section>
  );
}
