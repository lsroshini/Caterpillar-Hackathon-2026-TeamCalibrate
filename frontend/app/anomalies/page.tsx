"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { toast } from "sonner";
import {
  get,
  post,
  ApiError,
  type AnomalyRecord,
  type Paginated,
} from "@/lib/api";
import { ErrorPanel, LoadingPanel } from "@/components/shared";
import { cn } from "@/lib/utils";

/* 15 per fetch = hero + 2 side cards + 12 grid cards (4 full rows of 3) */
const PAGE_SIZE = 15;

const TYPE_META: Record<string, { label: string; icon: string }> = {
  ghost_machine: { label: "Ghost Machine", icon: "visibility_off" },
  fuel_theft: { label: "Fuel Theft", icon: "local_gas_station" },
  chronic_idle: { label: "Chronic Idle", icon: "hourglass_empty" },
  gps_mismatch: { label: "GPS Mismatch", icon: "share_location" },
  rough_usage: { label: "Rough Usage", icon: "vibration" },
  never_returned: { label: "Never Returned", icon: "schedule" },
  multivariate_outlier: { label: "Multivariate", icon: "scatter_plot" },
  statistical_outlier: { label: "Statistical", icon: "query_stats" },
};

function FeatureBars({ featuresJson }: { featuresJson: string }) {
  let features: Record<string, unknown> = {};
  try {
    features = JSON.parse(featuresJson);
  } catch {
    return null;
  }
  const entries = Object.entries(features).slice(0, 6);
  if (entries.length === 0) return null;
  return (
    <div className="mt-3 space-y-1">
      {entries.map(([key, val]) => {
        const value =
          typeof val === "object" && val !== null && "value" in val
            ? (val as { value: number }).value
            : val;
        const z =
          typeof val === "object" && val !== null && "z_score" in val
            ? (val as { z_score: number }).z_score
            : null;
        return (
          <div key={key} className="flex items-center gap-2 text-[10px]">
            <span className="data-mono text-muted-foreground w-40 truncate shrink-0">
              {key}
            </span>
            <span className="data-mono text-foreground">
              {typeof value === "number"
                ? value.toLocaleString("en-IN", { maximumFractionDigits: 1 })
                : String(value)}
            </span>
            {z !== null && (
              <span className="data-mono text-error ml-auto">{z}σ</span>
            )}
          </div>
        );
      })}
    </div>
  );
}

export default function AnomaliesPage() {
  const [items, setItems] = useState<AnomalyRecord[] | null>(null);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [typeFilter, setTypeFilter] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [detecting, setDetecting] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(
    (pageNum: number, append: boolean) => {
      const params = new URLSearchParams({
        page: String(pageNum),
        page_size: String(PAGE_SIZE),
        acknowledged: "false",
      });
      if (typeFilter) params.set("type", typeFilter);
      return get<Paginated<AnomalyRecord>>(`/api/anomalies?${params}`)
        .then((d) => {
          setItems((prev) =>
            append && prev ? [...prev, ...d.items] : d.items
          );
          setTotal(d.total);
          setError(null);
        })
        .catch((e) => setError(e.message));
    },
    [typeFilter]
  );

  useEffect(() => {
    load(1, false);
  }, [load]);

  function loadMore() {
    const next = page + 1;
    setPage(next);
    setLoadingMore(true);
    load(next, true).finally(() => setLoadingMore(false));
  }

  async function runDetection() {
    setDetecting(true);
    toast.info("Running SciPy anomaly detection across the fleet...");
    try {
      const res = await post<{ detected: number; aiNarrated: number }>(
        "/api/anomalies/detect"
      );
      toast.success(
        `${res.detected} anomalies detected (${res.aiNarrated} AI-narrated).`
      );
      setPage(1);
      load(1, false);
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Detection failed");
    } finally {
      setDetecting(false);
    }
  }

  async function acknowledge(id: string) {
    setBusy(id);
    try {
      await post(`/api/anomalies/${id}/acknowledge`);
      toast.success("Anomaly acknowledged.");
      setItems((prev) => prev?.filter((a) => a.id !== id) ?? null);
      setTotal((t) => Math.max(0, t - 1));
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Acknowledge failed");
    } finally {
      setBusy(null);
    }
  }

  if (error)
    return (
      <div className="p-6">
        <ErrorPanel message={error} />
      </div>
    );

  const list = items ?? [];
  const [hero, ...rest] = list;

  return (
    <div className="p-4 md:p-6 max-w-[1440px] mx-auto w-full space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <h1 className="text-3xl font-bold text-foreground">
            Anomaly Detection
          </h1>
          <p className="text-sm text-secondary-foreground mt-1">
            Multivariate z-score + rule-based + Mahalanobis detection (SciPy).
          </p>
        </div>
        <div className="flex gap-2 items-center">
          <select
            className="bg-card border border-border text-foreground text-sm px-3 py-2 focus:border-primary outline-none"
            value={typeFilter}
            onChange={(e) => {
              setTypeFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Types</option>
            {Object.entries(TYPE_META).map(([k, v]) => (
              <option key={k} value={k}>
                {v.label}
              </option>
            ))}
          </select>
          <button
            onClick={runDetection}
            disabled={detecting}
            className="bg-primary text-black font-bold label-caps px-4 py-2.5 hover:bg-primary-pale transition-colors disabled:opacity-50 flex items-center gap-2"
          >
            <span
              className={cn(
                "material-symbols-outlined text-[18px]",
                detecting && "animate-spin"
              )}
            >
              {detecting ? "progress_activity" : "radar"}
            </span>
            {detecting ? "Detecting..." : "Run Detection"}
          </button>
        </div>
      </div>

      {!items && <LoadingPanel label="Loading anomalies..." />}

      {items && list.length === 0 && (
        <div className="border border-border bg-card p-12 text-center">
          <p className="text-muted-foreground mb-4">
            No unacknowledged anomalies stored. Run detection to scan the
            fleet.
          </p>
        </div>
      )}

      {/* Bento grid (per anomolies.html) */}
      {hero && (
        <div className="grid grid-cols-1 md:grid-cols-12 gap-4 md:gap-6">
          {/* Hero card */}
          <div className="md:col-span-8 bg-card border border-border border-t-4 border-t-sev-critical p-6 flex flex-col gap-4 hover:border-l-2 hover:border-l-primary transition-all">
            <div className="flex justify-between items-start">
              <div>
                <div className="bg-sev-critical text-black label-caps px-2 py-1 inline-block mb-2 font-bold">
                  {TYPE_META[hero.anomaly_type]?.label ?? hero.anomaly_type}
                </div>
                <h3 className="text-2xl font-bold text-foreground tracking-tight">
                  <Link
                    href={`/equipment/${hero.equipment_id}`}
                    className="hover:text-primary"
                  >
                    {hero.equipment_id}
                  </Link>
                  {hero.equipment_type && ` (${hero.equipment_type})`}
                </h3>
                <p className="data-mono text-subtle text-sm">
                  {hero.model ?? ""}
                </p>
              </div>
              <div className="text-right">
                <p className="label-caps text-subtle mb-1">Severity Score</p>
                <p className="display-lg text-error leading-none text-5xl">
                  {hero.severity}
                </p>
              </div>
            </div>
            <div className="border-y border-border py-4">
              <p className="label-caps text-subtle mb-1">AI Analysis</p>
              <p className="text-lg text-foreground">{hero.description}</p>
            </div>
            <FeatureBars featuresJson={hero.features_json} />
            <button
              onClick={() => acknowledge(hero.id)}
              disabled={busy === hero.id}
              className="w-full bg-hover border border-border py-2 label-caps text-foreground hover:border-primary transition-colors font-bold tracking-widest disabled:opacity-50"
            >
              Acknowledge
            </button>
          </div>

          {/* Secondary cards */}
          <div className="md:col-span-4 flex flex-col gap-4 md:gap-6">
            {rest.slice(0, 2).map((a) => (
              <AnomalyCard
                key={a.id}
                anomaly={a}
                onAck={acknowledge}
                busy={busy === a.id}
                large
              />
            ))}
          </div>

          {/* Remaining grid */}
          {rest.slice(2).map((a) => (
            <div key={a.id} className="md:col-span-4">
              <AnomalyCard anomaly={a} onAck={acknowledge} busy={busy === a.id} />
            </div>
          ))}
        </div>
      )}

      {/* Load more — appends into the same grid instead of paging */}
      {items && list.length < total && (
        <div className="flex justify-center">
          <button
            onClick={loadMore}
            disabled={loadingMore}
            className="border-2 border-primary text-primary font-bold label-caps px-8 py-3 hover:bg-hover transition-colors disabled:opacity-50 flex items-center gap-2"
          >
            <span
              className={cn(
                "material-symbols-outlined text-[18px]",
                loadingMore && "animate-spin"
              )}
            >
              {loadingMore ? "progress_activity" : "expand_more"}
            </span>
            {loadingMore
              ? "Loading..."
              : `Load more (${total - list.length} remaining)`}
          </button>
        </div>
      )}
    </div>
  );
}

function AnomalyCard({
  anomaly,
  onAck,
  busy,
  large,
}: {
  anomaly: AnomalyRecord;
  onAck: (id: string) => void;
  busy: boolean;
  large?: boolean;
}) {
  const meta = TYPE_META[anomaly.anomaly_type] ?? {
    label: anomaly.anomaly_type,
    icon: "error",
  };
  const high = anomaly.severity >= 5;
  return (
    <div
      className={cn(
        "bg-card border border-border p-5 flex flex-col gap-3 hover:border-l-2 hover:border-l-primary transition-all h-full",
        high && "border-t-4 border-t-primary-dim"
      )}
    >
      <div className="flex justify-between items-start">
        <div>
          {high && (
            <div className="bg-primary-dim text-black label-caps px-2 py-0.5 inline-block mb-2 font-bold">
              {meta.label}
            </div>
          )}
          <h3 className="text-lg font-semibold text-foreground tracking-tight">
            <Link
              href={`/equipment/${anomaly.equipment_id}`}
              className="hover:text-primary"
            >
              {anomaly.equipment_id}
            </Link>
            {anomaly.equipment_type && (
              <span className="text-secondary-foreground">
                {" "}
                ({anomaly.equipment_type})
              </span>
            )}
          </h3>
          {!high && (
            <p className="data-mono text-xs text-subtle flex items-center gap-1 mt-0.5">
              <span className="material-symbols-outlined text-[14px]">
                {meta.icon}
              </span>
              {meta.label}
            </p>
          )}
        </div>
        <p
          className={cn(
            "leading-none font-bold",
            large ? "text-4xl" : "text-2xl",
            high ? "text-primary-dim" : "text-foreground"
          )}
        >
          {anomaly.severity}
        </p>
      </div>
      <div className={cn("flex-1", large && "border-y border-border py-2")}>
        <p className="label-caps text-subtle mb-1">Analysis</p>
        <p className="text-sm text-foreground">{anomaly.description}</p>
      </div>
      <button
        onClick={() => onAck(anomaly.id)}
        disabled={busy}
        className="w-full bg-transparent border border-border py-1.5 label-caps text-secondary-foreground hover:border-primary hover:text-primary transition-colors disabled:opacity-50"
      >
        Acknowledge
      </button>
    </div>
  );
}
