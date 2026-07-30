"use client";

import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import {
  get,
  post,
  ApiError,
  type CheckinResponse,
  type CheckoutResponse,
  type EquipmentItem,
  type Paginated,
  type RentalRecord,
} from "@/lib/api";
import { formatDate, formatINRFull } from "@/lib/format";
import { PanelHeader, StatusBadge } from "@/components/shared";
import { QrScanner } from "@/components/checkout/qr-scanner";
import { cn } from "@/lib/utils";

interface Site {
  id: string;
  city: string;
  projectType: string;
}
interface Operator {
  id: string;
  name: string;
}

const METHODS = ["QR_Scan", "Manual_Entry"] as const;

export default function CheckoutPage() {
  const [tab, setTab] = useState<"checkout" | "checkin">("checkout");

  /* Reference data */
  const [available, setAvailable] = useState<EquipmentItem[]>([]);
  const [sites, setSites] = useState<Site[]>([]);
  const [operators, setOperators] = useState<Operator[]>([]);
  const [activeRentals, setActiveRentals] = useState<RentalRecord[]>([]);
  const [recent, setRecent] = useState<RentalRecord[]>([]);

  /* Checkout form state */
  const [method, setMethod] = useState<(typeof METHODS)[number]>("QR_Scan");
  const [equipmentId, setEquipmentId] = useState("");
  const [siteId, setSiteId] = useState("");
  const [operatorId, setOperatorId] = useState("");
  const [returnDate, setReturnDate] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [scannerOpen, setScannerOpen] = useState(false);

  /* Check-in form state */
  const [rentalId, setRentalId] = useState("");
  const [condition, setCondition] = useState("good");
  const [engineHrs, setEngineHrs] = useState("");
  const [idleHrs, setIdleHrs] = useState("");
  const [fuelTotal, setFuelTotal] = useState("");

  const loadRefData = useCallback(() => {
    get<Paginated<EquipmentItem>>(
      "/api/equipment?status=available&page_size=100"
    )
      .then((d) => setAvailable(d.items))
      .catch(() => {});
    get<Site[]>("/api/sites").then(setSites).catch(() => {});
    get<Operator[]>("/api/operators").then(setOperators).catch(() => {});
    get<RentalRecord[]>("/api/rentals/active")
      .then(setActiveRentals)
      .catch(() => {});
    get<RentalRecord[]>("/api/rentals/recent?limit=8")
      .then(setRecent)
      .catch(() => {});
  }, []);

  useEffect(() => {
    loadRefData();
  }, [loadRefData]);

  /* Resolves a scanned QR code against the available-equipment list. */
  function applyScannedId(code: string, source: string) {
    const match = available.find((eq) => eq.id === code.trim());
    if (!match) {
      toast.error(
        `"${code}" doesn't match any available equipment — check the tag or use manual entry.`
      );
      return;
    }
    setEquipmentId(match.id);
    toast.success(`${match.id} identified via ${source}.`);
  }

  async function submitCheckout(e: React.FormEvent) {
    e.preventDefault();
    if (!equipmentId || !returnDate) {
      toast.error("Select equipment and an expected return date.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await post<CheckoutResponse>("/api/checkout", {
        equipmentId,
        siteId: siteId || null,
        operatorId: operatorId || null,
        method,
        expectedReturnDate: returnDate,
      });
      toast.success(
        `${res.equipmentId} dispatched — rental ${res.rentalId.slice(0, 10)}…. T-3 and T-0 return alerts created.`
      );
      setEquipmentId("");
      setSiteId("");
      setOperatorId("");
      setReturnDate("");
      loadRefData();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Checkout failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function submitCheckin(e: React.FormEvent) {
    e.preventDefault();
    if (!rentalId) {
      toast.error("Select an active rental to check in.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await post<CheckinResponse>("/api/checkin", {
        rentalId,
        returnCondition: condition,
        engineHoursPerDay: engineHrs ? Number(engineHrs) : null,
        idleHoursPerDay: idleHrs ? Number(idleHrs) : null,
        fuelConsumedTotalLiters: fuelTotal ? Number(fuelTotal) : null,
      });
      if (res.overdueDays > 0) {
        toast.warning(
          `${res.equipmentId} returned ${res.overdueDays} days late — penalty ${formatINRFull(res.overduePenaltyInr)}. Total ${formatINRFull(res.totalCostInr)}.`
        );
      } else {
        toast.success(
          `${res.equipmentId} cleared — on time. Total ${formatINRFull(res.totalCostInr)}.`
        );
      }
      setRentalId("");
      setEngineHrs("");
      setIdleHrs("");
      setFuelTotal("");
      loadRefData();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Check-in failed");
    } finally {
      setSubmitting(false);
    }
  }

  const inputCls =
    "bg-background border border-border text-foreground p-2 data-mono focus:outline-none focus:border-primary transition-colors w-full";
  const labelCls = "label-caps text-secondary-foreground";

  return (
    <div className="p-4 md:p-6 space-y-6">
      {/* Header */}
      <header className="flex justify-between items-end">
        <div>
          <h2 className="display-lg text-foreground mb-1 text-3xl md:text-5xl">
            Transfer Log
          </h2>
          <p className="text-secondary-foreground">
            Manage equipment dispatch and retrieval.
          </p>
        </div>
      </header>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left column: forms */}
        <div className="lg:col-span-5 flex flex-col gap-6">
          {/* Tab switch */}
          <div className="flex border border-border">
            <button
              className={cn(
                "flex-1 py-2 label-caps transition-colors",
                tab === "checkout"
                  ? "bg-primary text-black"
                  : "bg-panel text-secondary-foreground hover:bg-hover"
              )}
              onClick={() => setTab("checkout")}
            >
              Check-Out
            </button>
            <button
              className={cn(
                "flex-1 py-2 label-caps transition-colors",
                tab === "checkin"
                  ? "bg-primary text-black"
                  : "bg-panel text-secondary-foreground hover:bg-hover"
              )}
              onClick={() => setTab("checkin")}
            >
              Check-In
            </button>
          </div>

          {tab === "checkout" ? (
            <form
              className="bg-panel border border-border flex flex-col"
              onSubmit={submitCheckout}
            >
              <div className="border-b border-border p-4 flex items-center gap-2 bg-hover">
                <span className="material-symbols-outlined text-primary">
                  qr_code_scanner
                </span>
                <h3 className="text-lg font-semibold">Dispatch Equipment</h3>
              </div>
              <div className="p-6 flex flex-col gap-5">
                {/* Method selector */}
                <div className="flex flex-col gap-1">
                  <label className={labelCls}>Checkout Method</label>
                  <div className="flex border border-border">
                    {METHODS.map((m) => (
                      <button
                        type="button"
                        key={m}
                        className={cn(
                          "flex-1 py-1.5 text-xs label-caps transition-colors",
                          method === m
                            ? "bg-primary-dim text-black"
                            : "bg-background text-secondary-foreground hover:bg-hover"
                        )}
                        onClick={() => setMethod(m)}
                      >
                        {m.replace("_", " ")}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Capture surface for the selected method */}
                {method === "QR_Scan" && (
                  <button
                    type="button"
                    onClick={() => setScannerOpen(true)}
                    className="flex items-center justify-center gap-2 border-2 border-dashed border-border hover:border-primary text-secondary-foreground hover:text-primary transition-colors py-4 label-caps"
                  >
                    <span className="material-symbols-outlined">
                      qr_code_scanner
                    </span>
                    Open Camera &amp; Scan Tag
                  </button>
                )}

                <div className="flex flex-col gap-1">
                  <label className={labelCls}>
                    Equipment ({available.length} available)
                  </label>
                  <select
                    className={inputCls}
                    value={equipmentId}
                    onChange={(e) => setEquipmentId(e.target.value)}
                  >
                    <option value="">Select equipment...</option>
                    {available.map((eq) => (
                      <option key={eq.id} value={eq.id}>
                        {eq.id} — {eq.type} ({eq.model})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="grid grid-cols-2 gap-4">
                  <div className="flex flex-col gap-1">
                    <label className={labelCls}>Destination Site</label>
                    <select
                      className={inputCls}
                      value={siteId}
                      onChange={(e) => setSiteId(e.target.value)}
                    >
                      <option value="">Select site...</option>
                      {sites.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.id} — {s.city}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="flex flex-col gap-1">
                    <label className={labelCls}>Operator</label>
                    <select
                      className={inputCls}
                      value={operatorId}
                      onChange={(e) => setOperatorId(e.target.value)}
                    >
                      <option value="">Unassigned</option>
                      {operators.map((o) => (
                        <option key={o.id} value={o.id}>
                          {o.id} ({o.name})
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="flex flex-col gap-1">
                  <label className={labelCls}>Expected Return Date</label>
                  <input
                    type="date"
                    className={inputCls}
                    value={returnDate}
                    onChange={(e) => setReturnDate(e.target.value)}
                  />
                </div>

                <div className="pt-2 flex gap-4">
                  <button
                    type="submit"
                    disabled={submitting}
                    className="flex-1 bg-primary text-black font-bold label-caps py-3 hover:bg-primary-pale transition-colors flex items-center justify-center gap-2 disabled:opacity-50"
                  >
                    {submitting ? "Dispatching..." : "Dispatch"}
                    <span className="material-symbols-outlined text-sm">
                      arrow_forward
                    </span>
                  </button>
                </div>
              </div>
            </form>
          ) : (
            <form
              className="bg-panel border border-border flex flex-col"
              onSubmit={submitCheckin}
            >
              <div className="border-b border-border p-4 flex items-center gap-2 bg-hover">
                <span className="material-symbols-outlined text-primary">
                  assignment_return
                </span>
                <h3 className="text-lg font-semibold">Return Equipment</h3>
              </div>
              <div className="p-6 flex flex-col gap-5">
                <div className="flex flex-col gap-1">
                  <label className={labelCls}>
                    Active Rental ({activeRentals.length} out)
                  </label>
                  <select
                    className={inputCls}
                    value={rentalId}
                    onChange={(e) => setRentalId(e.target.value)}
                  >
                    <option value="">Select rental...</option>
                    {activeRentals.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.equipment_id} — {r.equipment_type} @{" "}
                        {r.site_city ?? "?"} (due{" "}
                        {formatDate(r.expected_return_date)})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex flex-col gap-1">
                  <label className={labelCls}>Return Condition</label>
                  <select
                    className={inputCls}
                    value={condition}
                    onChange={(e) => setCondition(e.target.value)}
                  >
                    <option value="good">Good</option>
                    <option value="fair">Fair</option>
                    <option value="needs_maintenance">Needs Maintenance</option>
                    <option value="damaged">Damaged</option>
                  </select>
                </div>

                <div className="grid grid-cols-3 gap-3">
                  <div className="flex flex-col gap-1">
                    <label className={labelCls}>Engine h/d</label>
                    <input
                      type="number"
                      step="0.1"
                      className={inputCls}
                      value={engineHrs}
                      onChange={(e) => setEngineHrs(e.target.value)}
                      placeholder="6.5"
                    />
                  </div>
                  <div className="flex flex-col gap-1">
                    <label className={labelCls}>Idle h/d</label>
                    <input
                      type="number"
                      step="0.1"
                      className={inputCls}
                      value={idleHrs}
                      onChange={(e) => setIdleHrs(e.target.value)}
                      placeholder="2.0"
                    />
                  </div>
                  <div className="flex flex-col gap-1">
                    <label className={labelCls}>Fuel (L)</label>
                    <input
                      type="number"
                      step="1"
                      className={inputCls}
                      value={fuelTotal}
                      onChange={(e) => setFuelTotal(e.target.value)}
                      placeholder="500"
                    />
                  </div>
                </div>

                <div className="pt-2">
                  <button
                    type="submit"
                    disabled={submitting}
                    className="w-full bg-primary text-black font-bold label-caps py-3 hover:bg-primary-pale transition-colors disabled:opacity-50"
                  >
                    {submitting ? "Processing..." : "Complete Check-In"}
                  </button>
                </div>
              </div>
            </form>
          )}
        </div>

        {/* Right column: recent activity */}
        <div className="lg:col-span-7 bg-panel border border-border flex flex-col self-start">
          <div className="border-b border-border p-4 flex items-center justify-between bg-hover">
            <div className="flex items-center gap-2">
              <span className="material-symbols-outlined text-secondary-foreground">
                list_alt
              </span>
              <h3 className="text-lg font-semibold">Recent Activity</h3>
            </div>
            <span className="bg-accent text-secondary-foreground px-2 py-1 text-xs data-mono">
              LIVE
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-card border-b border-border">
                  {["Checkout", "Equip ID", "Site", "Operator", "Method", "Status"].map(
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
              <tbody className="data-mono text-sm">
                {recent.map((r) => (
                  <tr
                    key={r.id}
                    className="border-b border-border hover:bg-[#1a1a1a] transition-colors"
                  >
                    <td className="p-2 text-secondary-foreground">
                      {formatDate(r.checkout_date)}
                    </td>
                    <td className="p-2 font-bold text-foreground">
                      {r.equipment_id}
                    </td>
                    <td className="p-2 text-secondary-foreground">
                      {r.site_city ?? "—"}
                    </td>
                    <td className="p-2 text-secondary-foreground">
                      {r.operator_id ?? "—"}
                    </td>
                    <td className="p-2 text-secondary-foreground">
                      {r.checkout_method}
                    </td>
                    <td className="p-2">
                      <StatusBadge status={r.status} />
                    </td>
                  </tr>
                ))}
                {recent.length === 0 && (
                  <tr>
                    <td colSpan={6} className="p-6 text-muted-foreground">
                      No recent activity — is the backend running?
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {scannerOpen && (
        <QrScanner
          onScan={(data) => {
            applyScannedId(data, "QR scan");
            setScannerOpen(false);
          }}
          onClose={() => setScannerOpen(false)}
        />
      )}
    </div>
  );
}
