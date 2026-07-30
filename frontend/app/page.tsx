"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import {
  get,
  type AlertRecord,
  type DashboardSummary,
  type MapMarker,
  type Paginated,
} from "@/lib/api";
import { formatCompact, formatINR } from "@/lib/format";
import { ErrorPanel, KpiTile, LoadingPanel, PanelHeader } from "@/components/shared";

/* Leaflet touches `window` — load the map client-side only */
const FleetMap = dynamic(
  () => import("@/components/dashboard/fleet-map").then((m) => m.FleetMap),
  { ssr: false, loading: () => <LoadingPanel label="Loading map..." /> }
);

export default function DashboardPage() {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [markers, setMarkers] = useState<MapMarker[] | null>(null);
  const [digest, setDigest] = useState<string | null>(null);
  const [overdue, setOverdue] = useState<AlertRecord[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    get<DashboardSummary>("/api/dashboard/summary")
      .then(setSummary)
      .catch((e) => setError(e.message));
    get<MapMarker[]>("/api/dashboard/map").then(setMarkers).catch(() => {});
    get<{ digest: string; alertCount: number }>("/api/alerts/digest")
      .then((d) => setDigest(d.digest))
      .catch(() => setDigest(null));
    get<Paginated<AlertRecord>>(
      "/api/alerts?alertType=overdue&resolved=false&page_size=6"
    )
      .then((r) => setOverdue(r.items))
      .catch(() => setOverdue([]));
  }, []);

  if (error) {
    return (
      <div className="p-6">
        <ErrorPanel message={error} />
      </div>
    );
  }

  if (!summary) return <LoadingPanel label="Loading fleet telemetry..." />;

  const deviants = markers?.filter((m) => (m.deviationKm ?? 0) > 50).length ?? 0;

  return (
    <div className="p-6 grid gap-6 content-start">
      {/* KPI Row (8 tiles per dashboard.html) */}
      <section className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2">
        <KpiTile label="Total Fleet" value={summary.totalEquipment} />
        <KpiTile label="Active Rentals" value={summary.activeRentals} />
        <KpiTile
          label="Overdue"
          value={summary.overdueCount}
          accent="error"
          icon="warning"
        />
        <KpiTile
          label="Penalties"
          value={formatINR(summary.overduePenaltyTotal)}
        />
        <KpiTile label="Avg Util" value={`${summary.avgUtilization}%`} />
        <KpiTile
          label="Fuel Consumed"
          value={`${formatCompact(summary.totalFuelLiters)} L`}
        />
        <KpiTile
          label="CO2 Emitted"
          value={`${summary.totalCO2Tonnes.toLocaleString("en-IN")} t`}
        />
        <KpiTile label="Unresolved Alerts" value={summary.alertsUnresolved} />
      </section>

      {/* Middle Section: Map & Insights */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-6 min-h-[420px]">
        {/* Fleet Map */}
        <div className="lg:col-span-7 bg-card border border-border flex flex-col relative overflow-hidden h-[420px] lg:h-auto">
          <PanelHeader
            title="Live Fleet Telemetry"
            right={
              <span className="data-mono text-secondary-foreground text-xs">
                {deviants} UNITS DEV &gt; 50KM
              </span>
            }
          />
          {markers ? (
            <FleetMap markers={markers} />
          ) : (
            <LoadingPanel label="Plotting fleet..." />
          )}
        </div>

        {/* Right column */}
        <div className="lg:col-span-5 flex flex-col gap-6">
          {/* AI Digest */}
          <div className="bg-card border border-border p-4 relative overflow-hidden group">
            <div className="absolute top-0 right-0 w-16 h-16 bg-primary/10 blur-xl rounded-full -translate-y-1/2 translate-x-1/2 group-hover:bg-primary/20 transition-colors" />
            <div className="flex items-center gap-2 mb-2 border-b border-border pb-1">
              <span className="material-symbols-outlined text-primary">
                auto_awesome
              </span>
              <h3 className="label-caps text-foreground">AI Digest</h3>
            </div>
            <p className="text-sm text-subtle mt-2 whitespace-pre-line">
              {digest ?? "Generating fleet briefing..."}
            </p>
          </div>

          {/* Critical overdue table */}
          <div className="bg-card border border-border flex-1 flex flex-col border-t-4 border-t-error">
            <PanelHeader title="Critical Overdue Details" tone="error" />
            <div className="flex-1 overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="border-b border-border bg-surface">
                    <th className="p-2 label-caps text-secondary-foreground">
                      Machine
                    </th>
                    <th className="p-2 label-caps text-secondary-foreground">
                      Detail
                    </th>
                  </tr>
                </thead>
                <tbody className="data-mono text-foreground">
                  {overdue === null && (
                    <tr>
                      <td colSpan={2} className="p-4 text-muted-foreground">
                        Loading...
                      </td>
                    </tr>
                  )}
                  {overdue?.map((a) => (
                    <tr
                      key={a.id}
                      className="border-b border-border hover:bg-hover transition-colors"
                    >
                      <td className="p-2">
                        <Link
                          href={`/equipment/${a.equipment_id}`}
                          className="hover:text-primary"
                        >
                          {a.equipment_id}
                        </Link>
                      </td>
                      <td className="p-2 text-error text-xs">{a.message}</td>
                    </tr>
                  ))}
                  {overdue?.length === 0 && (
                    <tr>
                      <td colSpan={2} className="p-4 text-muted-foreground">
                        No unresolved overdue alerts.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
