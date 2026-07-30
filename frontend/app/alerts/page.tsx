"use client";

import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import {
  get,
  post,
  ApiError,
  type AlertRecord,
  type Paginated,
} from "@/lib/api";
import { formatDate, SEVERITY_STYLES } from "@/lib/format";
import { ErrorPanel, LoadingPanel, SeverityChip } from "@/components/shared";
import { cn } from "@/lib/utils";

const TYPE_ICONS: Record<string, string> = {
  overdue: "report",
  return_due: "schedule",
  return_reminder: "notifications",
  anomaly: "error",
};

export default function AlertsPage() {
  const [alerts, setAlerts] = useState<Paginated<AlertRecord> | null>(null);
  const [digest, setDigest] = useState<string | null>(null);
  const [severity, setSeverity] = useState("");
  const [resolved, setResolved] = useState("false");
  const [page, setPage] = useState(1);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(() => {
    const params = new URLSearchParams({ page: String(page), page_size: "12" });
    if (severity) params.set("severity", severity);
    if (resolved) params.set("resolved", resolved);
    get<Paginated<AlertRecord>>(`/api/alerts?${params}`)
      .then((d) => {
        setAlerts(d);
        setError(null);
      })
      .catch((e) => setError(e.message));
  }, [page, severity, resolved]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    get<{ digest: string; alertCount: number }>("/api/alerts/digest")
      .then((d) => setDigest(d.digest))
      .catch(() => {});
  }, []);

  async function resolve(id: string) {
    setBusy(id);
    try {
      await post(`/api/alerts/${id}/resolve`);
      toast.success("Alert resolved.");
      load();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Resolve failed");
    } finally {
      setBusy(null);
    }
  }

  async function sendSms(id: string) {
    setBusy(id);
    try {
      const res = await post<{ to: string; twilioSid: string }>(
        `/api/alerts/${id}/notify`
      );
      toast.success(`SMS sent to ${res.to} (${res.twilioSid.slice(0, 12)}…)`);
    } catch (e) {
      if (e instanceof ApiError && e.status === 503) {
        toast.warning("SMS not configured — set Twilio credentials in backend .env");
      } else {
        toast.error(e instanceof ApiError ? e.message : "SMS failed");
      }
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

  return (
    <div className="p-4 md:p-6 max-w-[1440px] mx-auto w-full space-y-6">
      {/* Header + filters */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
        <div>
          <h1 className="text-3xl font-bold text-foreground">Active Alerts</h1>
          <p className="text-sm text-secondary-foreground mt-1">
            Prioritized notification center for fleet events.
          </p>
        </div>
        <div className="flex gap-2">
          <select
            className="bg-card border border-border text-foreground text-sm px-3 py-2 focus:border-primary outline-none"
            value={severity}
            onChange={(e) => {
              setSeverity(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Severities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
            <option value="low">Low</option>
          </select>
          <select
            className="bg-card border border-border text-foreground text-sm px-3 py-2 focus:border-primary outline-none"
            value={resolved}
            onChange={(e) => {
              setResolved(e.target.value);
              setPage(1);
            }}
          >
            <option value="false">Unresolved</option>
            <option value="true">Resolved</option>
            <option value="">All</option>
          </select>
        </div>
      </div>

      {/* AI digest banner */}
      <div className="bg-card border border-border border-l-4 border-l-primary p-4 flex gap-3">
        <span className="material-symbols-outlined text-primary shrink-0">
          auto_awesome
        </span>
        <div>
          <div className="label-caps text-primary mb-1">Morning Briefing</div>
          <p className="text-sm text-subtle whitespace-pre-line">
            {digest ?? "Generating AI digest..."}
          </p>
        </div>
      </div>

      {!alerts && <LoadingPanel label="Loading alerts..." />}

      {/* Alert cards grid (per alerts.html) */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {alerts?.items.map((a) => {
          const sev = SEVERITY_STYLES[a.severity] ?? SEVERITY_STYLES.low;
          return (
            <div
              key={a.id}
              className={cn(
                "bg-card border border-border p-4 flex flex-col border-t-4 hover:bg-panel-header transition-colors",
                sev.border,
                a.severity === "low" && "opacity-80"
              )}
            >
              <div className="flex justify-between items-start mb-2">
                <div className="flex items-center gap-2">
                  <span
                    className={cn(
                      "material-symbols-outlined",
                      a.severity === "critical"
                        ? "text-sev-critical filled"
                        : a.severity === "high"
                          ? "text-sev-high"
                          : a.severity === "medium"
                            ? "text-sev-medium"
                            : "text-sev-low"
                    )}
                  >
                    {TYPE_ICONS[a.alert_type] ?? "warning"}
                  </span>
                  <SeverityChip severity={a.severity} />
                </div>
                <span className="data-mono text-secondary-foreground text-xs">
                  {formatDate(a.trigger_date)}
                </span>
              </div>
              <h3 className="text-lg font-semibold text-foreground mb-1 capitalize">
                {a.alert_type.replace(/_/g, " ")}
              </h3>
              <p className="text-sm text-secondary-foreground mb-4">
                {a.message}
              </p>
              <div className="data-mono text-xs text-subtle bg-surface p-2 border border-border mb-4">
                Unit: {a.equipment_id ?? "?"} | Site: {a.site_id ?? "—"}
              </div>
              <div className="mt-auto flex gap-2">
                {!a.is_resolved ? (
                  <>
                    <button
                      disabled={busy === a.id}
                      onClick={() => resolve(a.id)}
                      className="flex-1 bg-primary text-on-primary-container font-bold label-caps py-2 hover:bg-primary-pale transition-colors disabled:opacity-50"
                    >
                      Resolve
                    </button>
                    <button
                      disabled={busy === a.id}
                      onClick={() => sendSms(a.id)}
                      className="flex-1 border-2 border-primary text-primary font-bold label-caps py-2 hover:bg-hover transition-colors disabled:opacity-50 flex items-center justify-center gap-1"
                    >
                      <span className="material-symbols-outlined text-[16px]">
                        sms
                      </span>
                      Send SMS
                    </button>
                  </>
                ) : (
                  <span className="label-caps text-status-green py-2">
                    ✓ Resolved {formatDate(a.resolved_date)}
                  </span>
                )}
              </div>
            </div>
          );
        })}
      </div>

      {alerts && alerts.items.length === 0 && (
        <div className="text-center p-12 text-muted-foreground">
          No alerts match the current filters.
        </div>
      )}

      {/* Pagination */}
      {alerts && alerts.totalPages > 1 && (
        <div className="flex justify-center items-center gap-2">
          <button
            className="p-1 text-secondary-foreground hover:text-foreground disabled:opacity-40"
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
          >
            <span className="material-symbols-outlined">chevron_left</span>
          </button>
          <span className="data-mono text-foreground">
            {alerts.page} / {alerts.totalPages}
          </span>
          <button
            className="p-1 text-secondary-foreground hover:text-foreground disabled:opacity-40"
            disabled={page >= alerts.totalPages}
            onClick={() => setPage((p) => p + 1)}
          >
            <span className="material-symbols-outlined">chevron_right</span>
          </button>
        </div>
      )}
    </div>
  );
}
