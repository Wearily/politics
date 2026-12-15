// Small wording helpers that are safe to use in the browser.
import type { Office } from "./data";

export const money = (amount: number | null) =>
  amount === null ? "Not reported"
    : amount >= 1e6 ? `$${(amount / 1e6).toFixed(1)} million`
    : amount >= 1e3 ? `$${Math.round(amount / 1e3)},000` : `$${amount}`;
export const years = (office: Office) => (office.to ? `${office.from}–${office.to}` : `since ${office.from}`);
