const LOCALES: Record<string, string> = { GBP: "en-GB", NGN: "en-NG", USD: "en-US", EUR: "en-IE" };

export function formatMoney(amount: number, currency: string): string {
  try {
    return new Intl.NumberFormat(LOCALES[currency] ?? "en-GB", {
      style: "currency",
      currency,
      maximumFractionDigits: currency === "NGN" ? 0 : 2,
    }).format(amount);
  } catch {
    return `${currency} ${amount.toFixed(2)}`;
  }
}
