import Link from "next/link";
import type { RecommendationEvidence } from "@/lib/api";

/* Collapsible "show the data" panel — proves explainability by rendering every
   evidence field rather than a curated subset. */
export function EvidencePanel({ evidence }: { evidence: RecommendationEvidence }) {
  return (
    <details className="mt-3 group">
      <summary className="label-caps text-xs text-primary cursor-pointer select-none flex items-center gap-1">
        <span className="material-symbols-outlined text-[14px] transition-transform group-open:rotate-90">
          chevron_right
        </span>
        Supporting data ({evidence.metrics.length} metrics · {evidence.rentalIds.length}{" "}
        rentals · window {evidence.window.days ?? "all"}
        {evidence.window.days ? "d" : ""}
        {evidence.window.widened ? ", widened" : ""})
      </summary>

      <div className="mt-2 border border-border bg-surface p-3 space-y-3 text-xs">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-border">
              <th className="p-1 label-caps text-secondary-foreground font-normal">Metric</th>
              <th className="p-1 label-caps text-secondary-foreground font-normal">Value</th>
              <th className="p-1 label-caps text-secondary-foreground font-normal">Source</th>
            </tr>
          </thead>
          <tbody className="data-mono divide-y divide-border">
            {evidence.metrics.map((m, i) => (
              <tr key={i}>
                <td className="p-1 text-foreground">{m.label}</td>
                <td className="p-1 text-primary">
                  {m.value}
                  {m.unit ? ` ${m.unit}` : ""}
                </td>
                <td className="p-1 text-subtle break-all">{m.source}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <div>
          <div className="label-caps text-secondary-foreground mb-1">Formula</div>
          <p className="data-mono text-subtle">{evidence.formula}</p>
        </div>

        <div>
          <div className="label-caps text-secondary-foreground mb-1">Assumptions</div>
          <div className="data-mono text-subtle flex flex-wrap gap-x-4 gap-y-1">
            {Object.entries(evidence.assumptions).map(([key, value]) => (
              <span key={key}>
                {key}: {value}
              </span>
            ))}
          </div>
        </div>

        <div>
          <div className="label-caps text-secondary-foreground mb-1">
            Rentals behind this recommendation
          </div>
          <div className="data-mono text-subtle flex flex-wrap gap-2">
            {evidence.rentalIds.map((id) => (
              <span key={id} className="border border-border px-1.5 py-0.5">
                {id}
              </span>
            ))}
          </div>
        </div>

        <p className="text-subtle">
          As of {evidence.window.asOf} · {evidence.window.rentalCount} rentals in the analysis
          window ·{" "}
          <Link href="/equipment" className="text-primary hover:underline">
            browse equipment
          </Link>
        </p>
      </div>
    </details>
  );
}
