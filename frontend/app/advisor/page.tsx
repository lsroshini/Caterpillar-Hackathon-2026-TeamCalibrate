"use client";

import { useCallback, useEffect, useState } from "react";
import { get, type AdvisorResponse, type RecommendationType } from "@/lib/api";
import { ErrorPanel, LoadingPanel, PanelHeader } from "@/components/shared";
import { ImpactSummary } from "@/components/advisor/impact-summary";
import { RecommendationCard } from "@/components/advisor/recommendation-card";

interface Site {
  id: string;
  city: string;
}

const TYPE_OPTIONS: { value: RecommendationType | ""; label: string }[] = [
  { value: "", label: "All Types" },
  { value: "rebalance_transfer", label: "Rebalance" },
  { value: "add_capacity", label: "Add Capacity" },
  { value: "deploy_yard_stock", label: "Deploy Yard Stock" },
  { value: "recall_idle", label: "Recall" },
  { value: "reduce_idle", label: "Reduce Idle" },
  { value: "service_inefficient_unit", label: "Service" },
  { value: "prevent_overdue_penalty", label: "Overdue Risk" },
  { value: "investigate_deviation", label: "Investigate" },
];

export default function AdvisorPage() {
  const [data, setData] = useState<AdvisorResponse | null>(null);
  const [sites, setSites] = useState<Site[]>([]);
  const [siteId, setSiteId] = useState("");
  const [type, setType] = useState<RecommendationType | "">("");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    const params = new URLSearchParams({ period: "90d", limit: "30", explain: "true" });
    if (siteId) params.set("siteId", siteId);
    if (type) params.set("type", type);
    get<AdvisorResponse>(`/api/advisor/recommendations?${params}`)
      .then((d) => {
        setData(d);
        setError(null);
      })
      .catch((e) => setError(e.message));
  }, [siteId, type]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    get<Site[]>("/api/sites").then(setSites).catch(() => {});
  }, []);

  if (error)
    return (
      <div className="p-6">
        <ErrorPanel message={error} />
      </div>
    );
  if (!data) return <LoadingPanel label="Analysing fleet data..." />;

  return (
    <div className="p-4 md:p-6 max-w-[1440px] mx-auto w-full space-y-6">
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <h1 className="text-3xl font-bold text-foreground">Business Advisor</h1>
          <p className="text-sm text-secondary-foreground mt-1">
            Data-driven actions ranked by business impact.
          </p>
        </div>
        <div className="flex flex-col items-start sm:items-end gap-2">
          <div className="flex gap-2">
            <select
              className="bg-card border border-border text-foreground text-sm px-3 py-2 focus:border-primary outline-none"
              value={siteId}
              onChange={(e) => setSiteId(e.target.value)}
            >
              <option value="">All Sites</option>
              {sites.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.id} — {s.city}
                </option>
              ))}
            </select>
            <select
              className="bg-card border border-border text-foreground text-sm px-3 py-2 focus:border-primary outline-none"
              value={type}
              onChange={(e) => setType(e.target.value as RecommendationType | "")}
            >
              {TYPE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
          <span className="data-mono text-xs text-secondary-foreground">
            as of {data.asOf} · {data.window.days ?? "all"}
            {data.window.days ? "d" : ""} · {data.window.rentalCount} rentals
            {data.window.widened ? " (window widened)" : ""}
          </span>
        </div>
      </div>

      <ImpactSummary totals={data.totals} />

      <div>
        <PanelHeader title="Ranked Recommendations" />
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 mt-4">
          {data.recommendations.map((rec) => (
            <RecommendationCard key={rec.id} rec={rec} />
          ))}
        </div>

        {data.recommendations.length === 0 && (
          <div className="text-center p-12 text-muted-foreground border border-border bg-card mt-4">
            Fleet is well balanced — no actions above the impact threshold for the current
            filters.
          </div>
        )}
      </div>
    </div>
  );
}
