"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from "recharts";
import { get, type EquipmentDetail } from "@/lib/api";
import { formatDate, formatINR, formatINRFull } from "@/lib/format";
import {
  ErrorPanel,
  KpiTile,
  LoadingPanel,
  PanelHeader,
  StatusBadge,
  SeverityChip,
} from "@/components/shared";
import { EquipmentQrCode } from "@/components/equipment/qr-code";

export default function EquipmentDetailPage() {
  const params = useParams<{ id: string }>();
  const [detail, setDetail] = useState<EquipmentDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!params.id) return;
    get<EquipmentDetail>(`/api/equipment/${params.id}`)
      .then(setDetail)
      .catch((e) => setError(e.message));
  }, [params.id]);

  if (error)
    return (
      <div className="p-6">
        <ErrorPanel message={error} />
      </div>
    );
  if (!detail) return <LoadingPanel label="Loading unit record..." />;

  const utilSeries = [...detail.rentalHistory]
    .reverse()
    .map((r) => ({
      date: r.checkout_date ?? "",
      util: r.utilization_pct,
      fuelRatio: r.fuel_efficiency_ratio,
    }));

  return (
    <div className="p-4 md:p-6 space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <Link
            href="/equipment"
            className="label-caps text-secondary-foreground hover:text-primary flex items-center gap-1 mb-2"
          >
            <span className="material-symbols-outlined text-[16px]">
              arrow_back
            </span>
            Equipment Roster
          </Link>
          <h1 className="text-3xl font-bold text-foreground flex items-center gap-3">
            {detail.id}
            <StatusBadge status={detail.currentStatus} />
          </h1>
          <p className="text-secondary-foreground mt-1">
            {detail.type} · {detail.model} ·{" "}
            <span className="data-mono">
              {formatINRFull(detail.dailyRateInr)}/day
            </span>{" "}
            · OEM {detail.oemFuelRateLph} L/h
          </p>
        </div>
        <div className="bg-card border border-border p-4">
          <div className="label-caps text-secondary-foreground mb-3 text-center">
            Asset Tag
          </div>
          <EquipmentQrCode equipmentId={detail.id} size={140} />
        </div>
      </div>

      {/* Lifetime stats */}
      <section className="grid grid-cols-2 lg:grid-cols-4 gap-2">
        <KpiTile label="Rentals" value={detail.stats.rentalCount} />
        <KpiTile
          label="Total Revenue"
          value={formatINR(detail.stats.totalRevenueInr)}
        />
        <KpiTile
          label="Total CO2"
          value={`${(detail.stats.totalCo2Kg / 1000).toFixed(1)} t`}
        />
        <KpiTile
          label="Avg Utilization"
          value={`${detail.stats.avgUtilizationPct}%`}
        />
      </section>

      <section className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Utilization trend */}
        <div className="lg:col-span-8 bg-card border border-border flex flex-col h-72">
          <PanelHeader title="Utilization per Rental (%)" />
          <div className="flex-1 p-4 chart-grid">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={utilSeries} margin={{ top: 8, right: 12, bottom: 0, left: -20 }}>
                <CartesianGrid stroke="#4e4632" strokeOpacity={0.3} vertical={false} />
                <XAxis
                  dataKey="date"
                  tick={{ fill: "#9a9078", fontSize: 10, fontFamily: "var(--font-jetbrains)" }}
                  stroke="#4e4632"
                  tickFormatter={(d: string) => d.slice(5)}
                />
                <YAxis
                  domain={[0, 100]}
                  tick={{ fill: "#9a9078", fontSize: 10, fontFamily: "var(--font-jetbrains)" }}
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
                  labelStyle={{ color: "#c8c6c5" }}
                />
                <Line
                  type="monotone"
                  dataKey="util"
                  name="Utilization %"
                  stroke="#ffcd00"
                  strokeWidth={2}
                  dot={{ r: 3, fill: "#ffcd00" }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Anomaly flags */}
        <div className="lg:col-span-4 bg-card border border-border flex flex-col">
          <PanelHeader title={`Anomaly Flags (${detail.anomalies.length})`} />
          <div className="flex-1 overflow-y-auto max-h-64 divide-y divide-border">
            {detail.anomalies.length === 0 && (
              <p className="p-4 text-sm text-muted-foreground">
                No anomalies detected for this unit.
              </p>
            )}
            {detail.anomalies.map((a) => (
              <div key={a.id} className="p-3">
                <div className="flex justify-between items-center mb-1">
                  <span className="label-caps text-error">
                    {a.anomaly_type.replace(/_/g, " ")}
                  </span>
                  <span className="data-mono text-secondary-foreground text-xs">
                    sev {a.severity}
                  </span>
                </div>
                <p className="text-xs text-subtle">{a.description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Rental history */}
      <div className="bg-panel border border-border overflow-x-auto">
        <PanelHeader title="Rental History" />
        <table className="w-full text-left border-collapse">
          <thead className="bg-[#1a1a1a] border-b border-border">
            <tr>
              {[
                "Checkout",
                "Return",
                "Site",
                "Operator",
                "Days",
                "Util %",
                "Fuel Ratio",
                "Cost",
                "Status",
              ].map((h) => (
                <th
                  key={h}
                  className="p-2 label-caps text-secondary-foreground whitespace-nowrap"
                >
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="data-mono divide-y divide-border text-sm">
            {detail.rentalHistory.map((r) => (
              <tr key={r.id} className="hover:bg-[#1a1a1a] transition-colors">
                <td className="p-2 text-subtle">{formatDate(r.checkout_date)}</td>
                <td className="p-2 text-subtle">
                  {formatDate(r.actual_return_date)}
                </td>
                <td className="p-2 text-subtle">
                  {r.site_city ?? r.site_id ?? "—"}
                </td>
                <td className="p-2 text-subtle">{r.operator_id ?? "—"}</td>
                <td className="p-2 text-foreground">{r.rental_days}</td>
                <td className="p-2 text-foreground">{r.utilization_pct}%</td>
                <td
                  className={
                    r.fuel_efficiency_ratio > 1.8
                      ? "p-2 text-error font-bold"
                      : "p-2 text-foreground"
                  }
                >
                  {r.fuel_efficiency_ratio.toFixed(2)}x
                </td>
                <td className="p-2 text-foreground">
                  {formatINRFull(r.total_cost_inr)}
                  {r.overdue_penalty_inr > 0 && (
                    <span className="text-error text-xs ml-1">
                      (+{formatINR(r.overdue_penalty_inr)} penalty)
                    </span>
                  )}
                </td>
                <td className="p-2">
                  <StatusBadge status={r.status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
