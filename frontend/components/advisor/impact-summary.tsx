import { KpiTile } from "@/components/shared";
import { formatCompact, formatINR } from "@/lib/format";
import type { AdvisorTotals } from "@/lib/api";

export function ImpactSummary({ totals }: { totals: AdvisorTotals }) {
  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
      <KpiTile
        label="Total Opportunity"
        value={formatINR(totals.netSavingsInr)}
        icon="payments"
      />
      <KpiTile
        label="CO₂ Avoidable"
        value={`${formatCompact(totals.co2ReductionKg)} kg`}
        icon="eco"
      />
      <KpiTile
        label="High Priority"
        value={totals.byPriority.high}
        icon="priority_high"
        accent="error"
      />
      <KpiTile label="Actions" value={totals.recommendationCount} icon="checklist" />
    </div>
  );
}
