"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  ReferenceLine,
  Cell,
} from "recharts";
import {
  get,
  type FuelEntry,
  type OverdueRisk,
  type UsageAnalytics,
} from "@/lib/api";
import { formatCompact, formatINR } from "@/lib/format";
import { ErrorPanel, LoadingPanel, PanelHeader } from "@/components/shared";
import { cn } from "@/lib/utils";

interface Site {
  id: string;
  city: string;
}

const RISK_COLORS: Record<string, string> = {
  high: "text-sev-critical",
  medium: "text-sev-medium",
  low: "text-sev-low",
};

export default function AnalyticsPage() {
  const [usage, setUsage] = useState<UsageAnalytics | null>(null);
  const [fuel, setFuel] = useState<FuelEntry[] | null>(null);
  const [risk, setRisk] = useState<OverdueRisk[] | null>(null);
  const [sites, setSites] = useState<Site[]>([]);
  const [siteId, setSiteId] = useState("");
  const [error, setError] = useState<string | null>(null);

  const loadUsage = useCallback((site: string) => {
    const q = site ? `?siteId=${site}` : "";
    get<UsageAnalytics>(`/api/analytics/usage${q}`)
      .then((u) => {
        setUsage(u);
        setError(null);
      })
      .catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    loadUsage(siteId);
  }, [siteId, loadUsage]);

  useEffect(() => {
    get<FuelEntry[]>("/api/analytics/fuel").then(setFuel).catch(() => {});
    get<OverdueRisk[]>("/api/analytics/overdue-risk")
      .then(setRisk)
      .catch(() => {});
    get<Site[]>("/api/sites").then(setSites).catch(() => {});
  }, []);

  if (error)
    return (
      <div className="p-6">
        <ErrorPanel message={error} />
      </div>
    );
  if (!usage) return <LoadingPanel label="Crunching fleet analytics..." />;

  const worstFuel = fuel?.slice(0, 14) ?? [];

  return (
    <div className="p-6 flex flex-col gap-6 max-w-[1440px] mx-auto w-full">
      {/* Header + site filter */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <h1 className="text-3xl font-bold text-foreground">
            Usage Analytics
          </h1>
          <p className="text-secondary-foreground text-sm mt-1">
            Fleet utilization, fuel efficiency, and overdue risk.
          </p>
        </div>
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
      </div>

      {/* Key metrics row (per analytics.html) */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-card border border-border p-4 relative overflow-hidden hover:border-primary transition-colors">
          <div className="absolute top-0 left-0 w-full h-1 bg-primary" />
          <div className="flex justify-between items-start mb-6">
            <span className="label-caps text-secondary-foreground">
              Avg Utilization
            </span>
            <span className="material-symbols-outlined text-primary">
              trending_up
            </span>
          </div>
          <div className="display-lg text-foreground text-4xl">
            {usage.avgUtilization}
            <span className="text-xl">%</span>
          </div>
          <div className="data-mono text-primary text-xs mt-1">
            across {usage.rentalCount} rentals
          </div>
        </div>
        <div className="bg-card border border-border p-4 relative overflow-hidden hover:border-error transition-colors">
          <div className="absolute top-0 left-0 w-full h-1 bg-error" />
          <div className="flex justify-between items-start mb-6">
            <span className="label-caps text-secondary-foreground">
              Avg Idle Hours
            </span>
            <span className="material-symbols-outlined text-error">
              hourglass_empty
            </span>
          </div>
          <div className="display-lg text-foreground text-4xl">
            {usage.avgIdleHrs}
            <span className="text-xl text-secondary-foreground ml-1">
              h/day
            </span>
          </div>
          <div className="data-mono text-error text-xs mt-1">
            engine avg {usage.avgEngineHrs} h/day
          </div>
        </div>
        <div className="bg-card border border-border p-4 relative overflow-hidden">
          <div className="absolute top-0 left-0 w-full h-1 bg-border-strong" />
          <div className="flex justify-between items-start mb-6">
            <span className="label-caps text-secondary-foreground">
              Fuel Consumed
            </span>
            <span className="material-symbols-outlined text-secondary-foreground">
              local_gas_station
            </span>
          </div>
          <div className="display-lg text-foreground text-4xl">
            {formatCompact(usage.fuelConsumedTotal)}
            <span className="text-xl text-secondary-foreground ml-1">L</span>
          </div>
        </div>
        <div className="bg-card border border-border p-4 relative overflow-hidden">
          <div className="absolute top-0 left-0 w-full h-1 bg-border-strong" />
          <div className="flex justify-between items-start mb-6">
            <span className="label-caps text-secondary-foreground">
              Active Risk Units
            </span>
            <span className="material-symbols-outlined text-secondary-foreground">
              schedule
            </span>
          </div>
          <div className="display-lg text-foreground text-4xl">
            {risk?.length ?? "—"}
          </div>
          <div className="data-mono text-secondary-foreground text-xs mt-1">
            active rentals scored
          </div>
        </div>
      </div>

      {/* Idlers / performers */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="bg-card border border-border">
          <PanelHeader title="Top Idlers — Wasted Rental" tone="error" />
          <table className="w-full text-left border-collapse">
            <thead className="bg-surface border-b border-border">
              <tr>
                {["Unit", "Site", "Util %", "Idle h/d", "Idle Cost"].map((h) => (
                  <th key={h} className="p-2 label-caps text-secondary-foreground">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="data-mono text-sm divide-y divide-border">
              {usage.topIdlers.map((u) => (
                <tr key={u.equipmentId + u.utilizationPct} className="hover:bg-hover">
                  <td className="p-2">
                    <Link
                      href={`/equipment/${u.equipmentId}`}
                      className="text-foreground hover:text-primary font-bold"
                    >
                      {u.equipmentId}
                    </Link>
                  </td>
                  <td className="p-2 text-secondary-foreground">
                    {u.siteCity ?? "—"}
                  </td>
                  <td className="p-2 text-error">{u.utilizationPct}%</td>
                  <td className="p-2 text-secondary-foreground">
                    {u.idleHoursPerDay}
                  </td>
                  <td className="p-2 text-error">
                    {formatINR(u.idleCostEstimateInr)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="bg-card border border-border">
          <PanelHeader title="Top Performers" />
          <table className="w-full text-left border-collapse">
            <thead className="bg-surface border-b border-border">
              <tr>
                {["Unit", "Site", "Util %", "Engine h/d"].map((h) => (
                  <th key={h} className="p-2 label-caps text-secondary-foreground">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="data-mono text-sm divide-y divide-border">
              {usage.topPerformers.map((u) => (
                <tr key={u.equipmentId + u.utilizationPct} className="hover:bg-hover">
                  <td className="p-2">
                    <Link
                      href={`/equipment/${u.equipmentId}`}
                      className="text-foreground hover:text-primary font-bold"
                    >
                      {u.equipmentId}
                    </Link>
                  </td>
                  <td className="p-2 text-secondary-foreground">
                    {u.siteCity ?? "—"}
                  </td>
                  <td className="p-2 text-status-green">{u.utilizationPct}%</td>
                  <td className="p-2 text-secondary-foreground">
                    {u.engineHoursPerDay}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Fuel efficiency chart (fleet-wide, worst first) */}
      <div className="bg-card border border-border flex flex-col">
        <PanelHeader
          title="Fuel Efficiency Ratio vs OEM Spec — Worst Units"
          right={
            <span className="data-mono text-xs text-secondary-foreground">
              &gt;1.8x = FLAGGED
            </span>
          }
        />
        <div className="h-72 p-4 chart-grid">
          {fuel ? (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={worstFuel}
                margin={{ top: 16, right: 12, bottom: 0, left: -24 }}
              >
                <CartesianGrid
                  stroke="#4e4632"
                  strokeOpacity={0.3}
                  vertical={false}
                />
                <XAxis
                  dataKey="equipmentId"
                  tick={{
                    fill: "#9a9078",
                    fontSize: 9,
                    fontFamily: "var(--font-jetbrains)",
                  }}
                  stroke="#4e4632"
                  angle={-40}
                  textAnchor="end"
                  height={50}
                />
                <YAxis
                  tick={{
                    fill: "#9a9078",
                    fontSize: 10,
                    fontFamily: "var(--font-jetbrains)",
                  }}
                  stroke="#4e4632"
                />
                <Tooltip
                  cursor={{ fill: "#393428", opacity: 0.4 }}
                  contentStyle={{
                    background: "#1f1b10",
                    border: "1px solid #4e4632",
                    borderRadius: 0,
                    fontFamily: "var(--font-jetbrains)",
                    fontSize: 12,
                  }}
                  formatter={(value) => [`${value}x OEM`, "Efficiency ratio"]}
                />
                <ReferenceLine
                  y={1}
                  stroke="#c8c6c5"
                  strokeDasharray="4 4"
                  label={{
                    value: "OEM spec",
                    fill: "#c8c6c5",
                    fontSize: 10,
                    position: "insideTopRight",
                  }}
                />
                <Bar dataKey="efficiencyRatio" name="Efficiency ratio">
                  {worstFuel.map((f) => (
                    <Cell
                      key={f.equipmentId}
                      fill={f.anomalyFlag ? "#ef4444" : "#f0c100"}
                    />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <LoadingPanel label="Loading fuel data..." />
          )}
        </div>
      </div>

      {/* Overdue risk */}
      <div className="bg-card border border-border">
        <PanelHeader title="Overdue Risk — Active Rentals (ML Scored)" />
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead className="bg-surface border-b border-border">
              <tr>
                {["Unit", "Type", "Site", "Due", "Risk", "Contributing Factors"].map(
                  (h) => (
                    <th
                      key={h}
                      className="p-2 label-caps text-secondary-foreground"
                    >
                      {h}
                    </th>
                  )
                )}
              </tr>
            </thead>
            <tbody className="data-mono text-sm divide-y divide-border">
              {risk?.slice(0, 12).map((r) => (
                <tr key={r.rentalId} className="hover:bg-hover">
                  <td className="p-2">
                    <Link
                      href={`/equipment/${r.equipmentId}`}
                      className="text-foreground hover:text-primary font-bold"
                    >
                      {r.equipmentId}
                    </Link>
                  </td>
                  <td className="p-2 text-secondary-foreground">
                    {r.equipmentType ?? "—"}
                  </td>
                  <td className="p-2 text-secondary-foreground">
                    {r.siteId ?? "—"}
                  </td>
                  <td className="p-2 text-secondary-foreground">
                    {r.expectedReturnDate ?? "—"}
                  </td>
                  <td className={cn("p-2 font-bold", RISK_COLORS[r.risk_level])}>
                    {r.risk_pct}% {r.risk_level.toUpperCase()}
                  </td>
                  <td className="p-2 text-xs text-subtle max-w-md">
                    {r.contributing_factors.join(" · ") || "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
