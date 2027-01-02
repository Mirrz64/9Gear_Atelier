import type { QuoteLine } from "./api";

/**
 * What the studio makes on a quote, before VAT. Only lines with a known cost are counted, so a
 * missing cost never shows up as pure profit.
 */
export function profitFor(lines: QuoteLine[], markupPercent: number) {
  let price = 0;
  let cost = 0;
  let costed = 0;
  let uncosted = 0;
  for (const line of lines) {
    if (line.unit_cost == null) {
      uncosted += 1;
      continue;
    }
    costed += 1;
    price += line.quantity * line.unit_price;
    cost += line.quantity * line.unit_cost;
  }
  const revenue = price * (1 + markupPercent / 100);
  const profit = revenue - cost;
  return { costed, uncosted, revenue, cost, profit, margin: revenue > 0 ? (profit / revenue) * 100 : null };
}
