// Money in BOQ screens (chunks 2.4, 2.5): exact decimals arrive as strings; shown to 2 places with the currency
export function money(v: string | null | undefined, currency?: string | null): string {
  if (v == null) return 'No rate';
  const n = Number(v).toLocaleString('en-GB', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return currency ? `${currency} ${n}` : n;
}

/** An exact quantity, without trailing zeros (up to 3 decimals) */
export const quantity = (v: string) => Number(v).toLocaleString('en-GB', { maximumFractionDigits: 3 });

/** A BOQ's status in words (project_boq.boq_status) */
export const BOQ_STATUS: Record<string, string> = {
  submitted: 'In review', approved: 'Approved', rejected: 'Sent back', withdrawn: 'Withdrawn', draft: 'Draft',
};
