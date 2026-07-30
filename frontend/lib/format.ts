/* Shared formatters — Indian currency notation, compact numbers, dates. */

export function formatINR(value: number): string {
  if (Math.abs(value) >= 1_00_00_000)
    return `₹${(value / 1_00_00_000).toFixed(2)} Cr`;
  if (Math.abs(value) >= 1_00_000) return `₹${(value / 1_00_000).toFixed(1)} L`;
  return `₹${value.toLocaleString("en-IN")}`;
}

export function formatINRFull(value: number): string {
  return `₹${value.toLocaleString("en-IN")}`;
}

export function formatCompact(value: number): string {
  if (Math.abs(value) >= 1_000_000) return `${(value / 1_000_000).toFixed(1)}M`;
  if (Math.abs(value) >= 1_000) return `${(value / 1_000).toFixed(1)}K`;
  return value.toLocaleString("en-IN");
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export const STATUS_STYLES: Record<
  string,
  { bg: string; text: string; label: string }
> = {
  available: { bg: "bg-status-green", text: "text-black", label: "Available" },
  rented: { bg: "bg-status-yellow", text: "text-black", label: "Rented" },
  overdue: { bg: "bg-status-red", text: "text-white", label: "Overdue" },
  returned: { bg: "bg-status-green", text: "text-black", label: "Returned" },
  returned_late: {
    bg: "bg-sev-high",
    text: "text-black",
    label: "Returned Late",
  },
};

export const SEVERITY_STYLES: Record<string, { chip: string; border: string }> =
  {
    critical: { chip: "bg-sev-critical text-black", border: "border-t-sev-critical" },
    high: { chip: "bg-sev-high text-black", border: "border-t-sev-high" },
    medium: { chip: "bg-sev-medium text-black", border: "border-t-sev-medium" },
    low: { chip: "bg-sev-low text-black", border: "border-t-sev-low" },
  };
