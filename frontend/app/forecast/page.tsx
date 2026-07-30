"use client";

import { useEffect, useState } from "react";
import {
  ResponsiveContainer,
  ComposedChart,
  Line,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  ReferenceLine,
} from "recharts";
import { get, type ForecastResponse } from "@/lib/api";
import { ErrorPanel, LoadingPanel, PanelHeader } from "@/components/shared";

interface Site {
  id: string;
  city: string;
  projectType: string;
}

const EQUIPMENT_TYPES = [
  "Excavator",
  "Crane",
  "Bulldozer",
  "Grader",
  "Loader",
  "Compactor",
  "Dump Truck",
  "Backhoe Loader",
];

export default function ForecastPage() {
  const [sites, setSites] = useState<Site[]>([]);
  const [siteId, setSiteId] = useState("S001");
  const [equipmentType, setEquipmentType] = useState("");
  const [horizon, setHorizon] = useState(56);
  const [data, setData] = useState<ForecastResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    get<Site[]>("/api/sites")
      .then((s) => {
        setSites(s);
        if (s.length > 0 && !s.find((x) => x.id === "S001")) setSiteId(s[0].id);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!siteId) return;
    const params = new URLSearchParams({ horizon: String(horizon) });
    if (equipmentType) params.set("equipmentType", equipmentType);
    get<ForecastResponse>(`/api/forecast/${siteId}?${params}`)
      .then((d) => {
        setData(d);
        setError(null);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [siteId, equipmentType, horizon]);

  /* Merge history + prediction into one series with a shared week axis */
  const series = data
    ? [
        ...data.seasonalPattern.map((p) => ({
          week: p.week_offset,
          actual: p.actual_demand,
          predicted: null as number | null,
          band: null as number[] | null,
        })),
        ...data.predictions.map((p) => ({
          week: p.week_offset,
          actual: null as number | null,
          predicted: p.predicted_demand,
          band: [
            Math.max(0, p.predicted_demand * (1 - (1 - p.confidence))),
            p.predicted_demand * (1 + (1 - p.confidence)),
          ] as number[] | null,
        })),
      ]
    : [];

  return (
    <div className="p-4 md:p-6 max-w-[1440px] mx-auto w-full space-y-6">
      {/* Header + controls */}
      <div className="flex flex-col lg:flex-row justify-between items-start lg:items-end gap-4">
        <div>
          <h1 className="text-3xl font-bold text-foreground">
            Operational Forecast
          </h1>
          <p className="text-sm text-secondary-foreground mt-1">
            SciPy seasonal curve fitting + cross-site pattern transfer.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <select
            className="bg-card border border-border text-foreground text-sm px-3 py-2 focus:border-primary outline-none"
            value={siteId}
            onChange={(e) => {
              setLoading(true);
              setSiteId(e.target.value);
            }}
          >
            {sites.map((s) => (
              <option key={s.id} value={s.id}>
                {s.id} — {s.city} ({s.projectType})
              </option>
            ))}
          </select>
          <select
            className="bg-card border border-border text-foreground text-sm px-3 py-2 focus:border-primary outline-none"
            value={equipmentType}
            onChange={(e) => {
              setLoading(true);
              setEquipmentType(e.target.value);
            }}
          >
            <option value="">All Equipment</option>
            {EQUIPMENT_TYPES.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
          <select
            className="bg-card border border-border text-foreground text-sm px-3 py-2 focus:border-primary outline-none"
            value={horizon}
            onChange={(e) => {
              setLoading(true);
              setHorizon(Number(e.target.value));
            }}
          >
            <option value={28}>4 weeks</option>
            <option value={56}>8 weeks</option>
            <option value={84}>12 weeks</option>
          </select>
        </div>
      </div>

      {error && <ErrorPanel message={error} />}
      {loading && <LoadingPanel label="Fitting demand curve..." />}

      {data && !loading && (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
            {/* Demand chart */}
            <div className="lg:col-span-8 bg-card border border-border flex flex-col h-[420px]">
              <PanelHeader
                title={`Weekly Rental Demand — ${data.city}`}
                right={
                  <div className="flex gap-4 label-caps text-secondary-foreground text-[10px]">
                    <span className="flex items-center gap-1">
                      <span className="w-3 h-0.5 bg-primary-dim inline-block" />
                      Historical
                    </span>
                    <span className="flex items-center gap-1">
                      <span className="w-3 h-0.5 bg-primary-dim inline-block border-b border-dashed" style={{ background: "transparent", borderColor: "#f0c100" }} />
                      Predicted
                    </span>
                  </div>
                }
              />
              <div className="flex-1 p-4 chart-grid">
                {data.insufficientData ? (
                  <div className="h-full flex items-center justify-center text-muted-foreground">
                    Insufficient rental history at this site for a fit — try
                    removing the equipment filter.
                  </div>
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart
                      data={series}
                      margin={{ top: 8, right: 12, bottom: 0, left: -24 }}
                    >
                      <CartesianGrid
                        stroke="#4e4632"
                        strokeOpacity={0.3}
                        vertical={false}
                      />
                      <XAxis
                        dataKey="week"
                        tick={{
                          fill: "#9a9078",
                          fontSize: 10,
                          fontFamily: "var(--font-jetbrains)",
                        }}
                        stroke="#4e4632"
                        tickFormatter={(w: number) =>
                          w <= 0 ? `W${w}` : `+${w}`
                        }
                      />
                      <YAxis
                        allowDecimals={false}
                        tick={{
                          fill: "#9a9078",
                          fontSize: 10,
                          fontFamily: "var(--font-jetbrains)",
                        }}
                        stroke="#4e4632"
                      />
                      <Tooltip
                        contentStyle={{
                          background: "#1f1b10",
                          border: "1px solid #4e4632",
                          borderRadius: 0,
                          fontFamily: "var(--font-jetbrains)",
                          fontSize: 12,
                        }}
                        labelFormatter={(w) =>
                          Number(w) <= 0
                            ? `Week ${w} (history)`
                            : `Week +${w} (forecast)`
                        }
                      />
                      <ReferenceLine
                        x={0}
                        stroke="#c8c6c5"
                        strokeDasharray="2 4"
                        label={{
                          value: "today",
                          fill: "#c8c6c5",
                          fontSize: 10,
                          position: "insideTopRight",
                        }}
                      />
                      <Area
                        dataKey="band"
                        name="Confidence band"
                        stroke="none"
                        fill="#f0c100"
                        fillOpacity={0.12}
                        connectNulls={false}
                        legendType="none"
                        tooltipType="none"
                      />
                      <Line
                        type="monotone"
                        dataKey="actual"
                        name="Actual demand"
                        stroke="#f0c100"
                        strokeWidth={2}
                        dot={{ r: 2, fill: "#f0c100" }}
                        connectNulls={false}
                      />
                      <Line
                        type="monotone"
                        dataKey="predicted"
                        name="Predicted demand"
                        stroke="#f0c100"
                        strokeWidth={2}
                        strokeDasharray="6 4"
                        dot={{ r: 3, fill: "#171309", stroke: "#f0c100" }}
                        connectNulls={false}
                      />
                    </ComposedChart>
                  </ResponsiveContainer>
                )}
              </div>
              {data.fit && (
                <div className="bg-hover px-4 py-2 text-center">
                  <span className="text-xs text-subtle data-mono">
                    model: {data.fit.model} · R² {data.fit.r_squared} ·{" "}
                    {data.fit.weeks_of_data} weeks of history · avg{" "}
                    {data.fit.avg_weekly_demand} rentals/week
                  </span>
                </div>
              )}
            </div>

            {/* Similar sites */}
            <div className="lg:col-span-4 bg-card border border-border flex flex-col border-t-4 border-t-primary-dim">
              <div className="p-4 border-b border-border bg-surface flex items-center gap-2">
                <span className="material-symbols-outlined text-primary-dim">
                  psychology
                </span>
                <h3 className="text-lg font-semibold text-foreground">
                  Similar Site Patterns
                </h3>
              </div>
              <div className="p-4 flex-1 flex flex-col gap-4 overflow-y-auto">
                {data.similarSites.length === 0 && (
                  <p className="text-sm text-muted-foreground">
                    No similar sites found.
                  </p>
                )}
                {data.similarSites.map((s) => (
                  <div
                    key={s.site_id}
                    className="p-3 border border-border bg-background hover:border-primary transition-all"
                  >
                    <div className="flex justify-between items-start mb-2">
                      <span className="label-caps text-primary-dim">
                        {s.site_id} — {s.city}
                      </span>
                      <span className="data-mono text-secondary-foreground text-xs">
                        {(s.similarity_score * 100).toFixed(0)}% match
                      </span>
                    </div>
                    <p className="text-sm text-foreground">{s.project_type}</p>
                    <p className="text-xs text-muted-foreground mt-1 data-mono">
                      corr {s.correlation} · {s.rental_count} rentals
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Week-by-week table */}
          <div className="bg-card border border-border overflow-x-auto">
            <PanelHeader title="Week-by-Week Predictions" />
            <table className="w-full text-left border-collapse">
              <thead className="bg-surface border-b border-border">
                <tr>
                  <th className="p-2 label-caps text-secondary-foreground">
                    Week
                  </th>
                  <th className="p-2 label-caps text-secondary-foreground">
                    Predicted Demand
                  </th>
                  <th className="p-2 label-caps text-secondary-foreground">
                    Confidence
                  </th>
                </tr>
              </thead>
              <tbody className="data-mono text-sm divide-y divide-border">
                {data.predictions.map((p) => (
                  <tr key={p.week_offset} className="hover:bg-hover">
                    <td className="p-2 text-foreground">+{p.week_offset}</td>
                    <td className="p-2 text-primary-dim font-bold">
                      {p.predicted_demand} rentals
                    </td>
                    <td className="p-2">
                      <div className="flex items-center gap-2">
                        <div className="w-32 h-2 bg-accent">
                          <div
                            className="h-full bg-primary-dim"
                            style={{ width: `${p.confidence * 100}%` }}
                          />
                        </div>
                        <span className="text-secondary-foreground text-xs">
                          {(p.confidence * 100).toFixed(0)}%
                        </span>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
