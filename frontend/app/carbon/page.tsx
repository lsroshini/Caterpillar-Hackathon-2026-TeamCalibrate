"use client";

import { useEffect, useState } from "react";
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from "recharts";
import {
  get,
  type CarbonSite,
  type CarbonSummary,
  type CarbonWastage,
} from "@/lib/api";
import { formatCompact, formatINR } from "@/lib/format";
import { ErrorPanel, LoadingPanel, PanelHeader } from "@/components/shared";

function ScoreGauge({ score }: { score: number }) {
  const circumference = 2 * Math.PI * 45;
  const offset = circumference * (1 - score / 100);
  const color = score >= 80 ? "#00ff00" : score >= 60 ? "#f0c100" : "#ff0000";
  return (
    <div className="relative w-36 h-36 flex items-center justify-center">
      <svg className="w-full h-full -rotate-90" viewBox="0 0 100 100">
        <circle cx="50" cy="50" fill="none" r="45" stroke="#2e2a1e" strokeWidth="10" />
        <circle
          cx="50"
          cy="50"
          fill="none"
          r="45"
          stroke={color}
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          strokeLinecap="butt"
          strokeWidth="10"
        />
      </svg>
      <div className="absolute inset-0 flex items-center justify-center flex-col">
        <span className="text-3xl font-bold" style={{ color }}>
          {score}
        </span>
      </div>
    </div>
  );
}

export default function CarbonPage() {
  const [summary, setSummary] = useState<CarbonSummary | null>(null);
  const [bySite, setBySite] = useState<CarbonSite[] | null>(null);
  const [wastage, setWastage] = useState<CarbonWastage | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    get<CarbonSummary>("/api/carbon/summary")
      .then(setSummary)
      .catch((e) => setError(e.message));
    get<CarbonSite[]>("/api/carbon/by-site").then(setBySite).catch(() => {});
    get<CarbonWastage>("/api/carbon/wastage").then(setWastage).catch(() => {});
  }, []);

  if (error)
    return (
      <div className="p-6">
        <ErrorPanel message={error} />
      </div>
    );
  if (!summary) return <LoadingPanel label="Computing emissions..." />;

  const byType = Object.entries(summary.co2_by_type)
    .map(([type, kg]) => ({ type, tonnes: +(kg / 1000).toFixed(1) }))
    .sort((a, b) => b.tonnes - a.tonnes);

  const topSites = (bySite ?? []).slice(0, 10).map((s) => ({
    name: `${s.site_id} ${s.city ?? ""}`,
    tonnes: +(s.total_co2_kg / 1000).toFixed(1),
    rentals: s.rental_count,
    util: s.avg_utilization,
  }));

  return (
    <div className="p-4 md:p-6 grid grid-cols-1 md:grid-cols-12 gap-6 max-w-[1440px] mx-auto w-full">
      {/* Page header */}
      <div className="col-span-1 md:col-span-12">
        <h1 className="display-lg text-foreground mb-1 text-3xl md:text-5xl">
          Carbon &amp; Sustainability
        </h1>
        <p className="text-secondary-foreground">
          Monitoring fleet emissions from {formatCompact(summary.total_fuel_liters)} L
          of diesel burned.
        </p>
      </div>

      {/* Key metric: total emissions */}
      <div className="col-span-1 md:col-span-4 bg-panel border border-border p-6 flex flex-col justify-between hover:border-border-strong transition-colors relative overflow-hidden">
        <div className="absolute top-0 left-0 w-full h-1 bg-error" />
        <div>
          <h3 className="label-caps text-secondary-foreground mb-4">
            Total Emissions
          </h3>
          <div className="flex items-baseline gap-2">
            <span className="display-lg text-error">
              {summary.total_co2_tonnes.toLocaleString("en-IN")}
            </span>
            <span className="text-xl text-secondary-foreground">t CO₂</span>
          </div>
        </div>
        <div className="mt-8 flex items-center gap-2">
          <span className="material-symbols-outlined text-error">
            directions_car
          </span>
          <span className="data-mono text-error text-sm">
            = {summary.car_trip_equivalent.toLocaleString("en-IN")} Mumbai–Delhi
            car trips
          </span>
        </div>
      </div>

      {/* Green fleet score gauge */}
      <div className="col-span-1 md:col-span-4 bg-panel border border-border p-6 flex flex-col relative">
        <div className="absolute top-0 left-0 w-full h-1 bg-primary-dim" />
        <h3 className="label-caps text-secondary-foreground mb-4">
          Green Fleet Score
        </h3>
        <div className="flex flex-col items-center justify-center flex-grow">
          <ScoreGauge score={summary.green_fleet_score} />
          <span className="data-mono text-secondary-foreground mt-2 text-xs">
            40% utilization · 35% fuel efficiency · 25% on-time returns
          </span>
        </div>
      </div>

      {/* Idle waste suggestion card */}
      <div className="col-span-1 md:col-span-4 bg-panel border border-border p-6 flex flex-col justify-between hover:border-primary-dim transition-colors group relative">
        <div className="absolute top-0 left-0 w-1 h-full bg-primary-dim opacity-0 group-hover:opacity-100 transition-opacity" />
        <div>
          <div className="flex items-center gap-2 mb-4 text-primary-dim">
            <span className="material-symbols-outlined filled">lightbulb</span>
            <h3 className="label-caps">Idle Waste Reduction</h3>
          </div>
          {wastage ? (
            <p className="text-foreground mb-4">
              {wastage.idleMachineCount} machines below 50% utilization wasted{" "}
              <span className="font-bold text-primary-dim">
                {formatCompact(wastage.idleEmissionsKg)} kg CO₂
              </span>{" "}
              and an estimated{" "}
              <span className="font-bold text-primary-dim">
                {formatINR(wastage.idleCostEstimateInr)}
              </span>{" "}
              in unproductive rental — equivalent to{" "}
              {wastage.equivalentCarTrips.toLocaleString("en-IN")} car trips.
            </p>
          ) : (
            <p className="text-muted-foreground">Loading wastage data...</p>
          )}
        </div>
        <div className="data-mono text-xs text-secondary-foreground">
          idle share of total: {summary.idle_waste_pct}%
        </div>
      </div>

      {/* CO2 by equipment type */}
      <div className="col-span-1 md:col-span-6 bg-card border border-border flex flex-col h-96">
        <PanelHeader title="CO₂ by Equipment Type (tonnes)" />
        <div className="flex-1 p-4 chart-grid">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={byType}
              margin={{ top: 16, right: 12, bottom: 0, left: -16 }}
            >
              <CartesianGrid
                stroke="#4e4632"
                strokeOpacity={0.3}
                vertical={false}
              />
              <XAxis
                dataKey="type"
                tick={{
                  fill: "#9a9078",
                  fontSize: 9,
                  fontFamily: "var(--font-jetbrains)",
                }}
                stroke="#4e4632"
                angle={-30}
                textAnchor="end"
                height={55}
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
                formatter={(v) => [`${v} t CO₂`, "Emissions"]}
              />
              <Bar dataKey="tonnes" fill="#f0c100" name="Emissions" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* CO2 by site */}
      <div className="col-span-1 md:col-span-6 bg-card border border-border flex flex-col h-96">
        <PanelHeader title="Top Emitting Sites (tonnes)" />
        <div className="flex-1 p-4 chart-grid">
          {bySite ? (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={topSites}
                layout="vertical"
                margin={{ top: 4, right: 24, bottom: 0, left: 30 }}
              >
                <CartesianGrid
                  stroke="#4e4632"
                  strokeOpacity={0.3}
                  horizontal={false}
                />
                <XAxis
                  type="number"
                  tick={{
                    fill: "#9a9078",
                    fontSize: 10,
                    fontFamily: "var(--font-jetbrains)",
                  }}
                  stroke="#4e4632"
                />
                <YAxis
                  type="category"
                  dataKey="name"
                  width={110}
                  tick={{
                    fill: "#9a9078",
                    fontSize: 9,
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
                  formatter={(v, _n, item) => [
                    `${v} t · ${item?.payload?.rentals} rentals · ${item?.payload?.util}% util`,
                    "Site",
                  ]}
                />
                <Bar dataKey="tonnes" fill="#f0c100" name="Emissions" />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <LoadingPanel label="Loading site data..." />
          )}
        </div>
      </div>

      {/* Footer stats strip */}
      <div className="col-span-1 md:col-span-12 grid grid-cols-2 md:grid-cols-4 gap-2">
        <div className="bg-card border border-border p-4">
          <div className="label-caps text-secondary-foreground mb-1">
            Avg / Rental
          </div>
          <div className="data-mono text-foreground text-lg">
            {formatCompact(summary.avg_co2_per_rental_kg)} kg
          </div>
        </div>
        <div className="bg-card border border-border p-4">
          <div className="label-caps text-secondary-foreground mb-1">
            Avg / Engine Hour
          </div>
          <div className="data-mono text-foreground text-lg">
            {summary.avg_co2_per_engine_hour_kg} kg
          </div>
        </div>
        <div className="bg-card border border-border p-4">
          <div className="label-caps text-secondary-foreground mb-1">
            Idle Waste
          </div>
          <div className="data-mono text-error text-lg">
            {formatCompact(summary.idle_waste_co2_kg)} kg
          </div>
        </div>
        <div className="bg-card border border-border p-4">
          <div className="label-caps text-secondary-foreground mb-1">
            Total Fuel
          </div>
          <div className="data-mono text-foreground text-lg">
            {formatCompact(summary.total_fuel_liters)} L
          </div>
        </div>
      </div>
    </div>
  );
}
