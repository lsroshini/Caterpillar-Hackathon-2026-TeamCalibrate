import Link from "next/link";
import { EvidencePanel } from "@/components/advisor/evidence-panel";
import { formatINR } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Recommendation } from "@/lib/api";

const PRIORITY_STYLES: Record<string, { border: string; text: string; bg: string }> = {
  high: { border: "border-t-sev-critical", text: "text-sev-critical", bg: "bg-sev-critical" },
  medium: { border: "border-t-sev-medium", text: "text-sev-medium", bg: "bg-sev-medium" },
  low: { border: "border-t-sev-low", text: "text-sev-low", bg: "bg-sev-low" },
};

const TYPE_LABELS: Record<string, string> = {
  rebalance_transfer: "Rebalance",
  add_capacity: "Add Capacity",
  deploy_yard_stock: "Deploy Yard Stock",
  recall_idle: "Recall",
  reduce_idle: "Reduce Idle",
  service_inefficient_unit: "Service",
  prevent_overdue_penalty: "Overdue Risk",
  investigate_deviation: "Investigate",
};

const TYPE_ICONS: Record<string, string> = {
  rebalance_transfer: "sync_alt",
  add_capacity: "add_box",
  deploy_yard_stock: "outbound",
  recall_idle: "keyboard_return",
  reduce_idle: "hourglass_empty",
  service_inefficient_unit: "build",
  prevent_overdue_penalty: "gpp_maybe",
  investigate_deviation: "location_searching",
};

export function RecommendationCard({ rec }: { rec: Recommendation }) {
  const style = PRIORITY_STYLES[rec.priority] ?? PRIORITY_STYLES.low;
  const { impact } = rec;

  return (
    <div
      className={cn(
        "bg-card border border-border border-t-4 p-4 flex flex-col gap-3",
        style.border
      )}
    >
      <div className="flex justify-between items-start gap-3">
        <div className="flex items-center gap-2">
          <span className={cn("material-symbols-outlined", style.text)}>
            {TYPE_ICONS[rec.type] ?? "info"}
          </span>
          <span className={cn("label-caps px-2 py-0.5 text-black", style.bg)}>
            {rec.priority}
          </span>
          <span className="label-caps text-secondary-foreground">
            {TYPE_LABELS[rec.type] ?? rec.type}
          </span>
        </div>
        <span className="data-mono text-lg font-bold text-status-green shrink-0">
          {formatINR(impact.netSavingsInr)} net
        </span>
      </div>

      <div>
        <h3 className="text-base font-semibold text-foreground">
          {rec.action.equipmentId ? (
            <Link href={`/equipment/${rec.action.equipmentId}`} className="hover:text-primary">
              {rec.title}
            </Link>
          ) : (
            rec.title
          )}
        </h3>
        <p className="text-sm text-secondary-foreground mt-1">{rec.reason}</p>
      </div>

      <div className="data-mono text-xs flex flex-wrap gap-x-4 gap-y-1 text-subtle">
        {impact.utilizationDeltaPct !== 0 && (
          <span className="text-primary">
            {impact.utilizationDeltaPct > 0 ? "+" : ""}
            {impact.utilizationDeltaPct}% utilization
          </span>
        )}
        {impact.co2ReductionKg !== 0 && (
          <span className="text-status-green">
            {impact.co2ReductionKg > 0 ? "−" : "+"}
            {Math.abs(impact.co2ReductionKg).toLocaleString("en-IN")} kg CO₂
          </span>
        )}
        {impact.idleHoursRecoveredPerDay !== 0 && (
          <span>+{impact.idleHoursRecoveredPerDay} idle h/day recovered</span>
        )}
        {impact.workloadReductionPct !== undefined && (
          <span>−{impact.workloadReductionPct}% workload per machine</span>
        )}
        <span className="ml-auto">confidence {Math.round(rec.confidence * 100)}%</span>
      </div>

      {rec.alsoFlagged.length > 0 && (
        <p className="text-xs text-subtle">
          Also flagged: {rec.alsoFlagged.join(", ")} — folded into this recommendation rather
          than shown separately.
        </p>
      )}

      <EvidencePanel evidence={rec.evidence} />
    </div>
  );
}
