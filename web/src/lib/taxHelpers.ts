import { CURRENCY_CODE, roundRupeeHalfUp } from "./money";

export { CURRENCY_CODE, roundRupeeHalfUp };

const inr0 = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });

export function formatRupee(n: number | null | undefined): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return "Unknown";
  return inr0.format(roundRupeeHalfUp(n));
}
