/**
 * money.ts — Canonical frontend financial conventions mirroring backend/money.py.
 *  - Currency: INR (₹)
 *  - Minor units: integer paise (1 INR = 100 paise)
 *  - Timezone: Asia/Kolkata (for Indian FY / calendar display)
 *  - Rounding: ROUND_HALF_UP for deterministic statutory outputs
 */

export const CURRENCY_CODE = "INR" as const;
export const CURRENCY_SYMBOL = "₹" as const;
export const APP_TIMEZONE = "Asia/Kolkata" as const;
export const PAISE_PER_RUPEE = 100 as const;

export type Paise = number & { readonly __brand: "Paise" };

/** Convert major INR amount to integer paise using half-up rounding. */
export function toPaise(amount: number): Paise {
  if (!Number.isFinite(amount)) throw new RangeError("Monetary amount must be finite");
  const sign = amount < 0 ? -1 : 1;
  return (sign * Math.floor(Math.abs(amount) * PAISE_PER_RUPEE + 0.5 + Number.EPSILON)) as Paise;
}

/** Convert integer paise back to major INR number. */
export function fromPaise(paise: Paise | number): number {
  return Math.round(paise) / PAISE_PER_RUPEE;
}

/** Round major INR amount to nearest whole rupee (ROUND_HALF_UP). */
export function roundRupeeHalfUp(amount: number): number {
  if (!Number.isFinite(amount)) throw new RangeError("Monetary amount must be finite");
  const sign = amount < 0 ? -1 : 1;
  return sign * Math.floor(Math.abs(amount) + 0.5 + Number.EPSILON);
}

/** Return Indian Financial Year string 'FY YYYY-YY' (April 1 – March 31) in Asia/Kolkata. */
export function currentIndianFY(now: Date = new Date()): string {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: APP_TIMEZONE,
    year: "numeric",
    month: "2-digit",
  }).formatToParts(now);
  const year = Number(parts.find((p) => p.type === "year")?.value ?? now.getUTCFullYear());
  const month = Number(parts.find((p) => p.type === "month")?.value ?? now.getUTCMonth() + 1);
  const startYear = month >= 4 ? year : year - 1;
  return `FY ${startYear}-${String(startYear + 1).slice(-2)}`;
}
