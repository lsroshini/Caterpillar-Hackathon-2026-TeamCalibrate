"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { get, type EquipmentItem, type Paginated } from "@/lib/api";
import { formatINRFull } from "@/lib/format";
import { ErrorPanel, LoadingPanel, StatusBadge } from "@/components/shared";

const TYPES = [
  "Excavator",
  "Crane",
  "Bulldozer",
  "Grader",
  "Loader",
  "Compactor",
  "Dump Truck",
  "Backhoe Loader",
];

export default function EquipmentPage() {
  const [data, setData] = useState<Paginated<EquipmentItem> | null>(null);
  const [status, setStatus] = useState("");
  const [type, setType] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    const params = new URLSearchParams({ page: String(page), page_size: "15" });
    if (status) params.set("status", status);
    if (type) params.set("type", type);
    if (search) params.set("search", search);
    get<Paginated<EquipmentItem>>(`/api/equipment?${params}`)
      .then((d) => {
        setData(d);
        setError(null);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [page, status, type, search]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="p-4 md:p-6 space-y-6">
      {/* Filters bar (per equip.html) */}
      <div className="bg-panel border border-border p-4 flex flex-col lg:flex-row justify-between items-start lg:items-center gap-4 sticky top-0 z-20">
        <div className="flex flex-wrap gap-4 w-full lg:w-auto items-center">
          <span className="flex items-center gap-2 text-subtle">
            <span className="material-symbols-outlined text-secondary-foreground">
              conveyor_belt
            </span>
            <span className="text-lg font-semibold">Equipment Roster</span>
          </span>
          <div className="flex items-center gap-2">
            <label className="label-caps text-secondary-foreground">
              Status
            </label>
            <select
              className="bg-background border border-border focus:border-primary text-foreground text-sm py-1 pl-2 pr-6 outline-none cursor-pointer"
              value={status}
              onChange={(e) => {
                setStatus(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Statuses</option>
              <option value="available">Available</option>
              <option value="rented">Rented</option>
              <option value="overdue">Overdue</option>
            </select>
          </div>
          <div className="flex items-center gap-2">
            <label className="label-caps text-secondary-foreground">Type</label>
            <select
              className="bg-background border border-border focus:border-primary text-foreground text-sm py-1 pl-2 pr-6 outline-none cursor-pointer"
              value={type}
              onChange={(e) => {
                setType(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Types</option>
              {TYPES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </div>
        </div>
        <input
          className="bg-background border border-border focus:border-primary text-foreground text-sm px-3 py-1.5 outline-none transition-colors w-full lg:w-56"
          placeholder="Search ID or Model..."
          type="text"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
        />
      </div>

      {error && <ErrorPanel message={error} />}

      {/* Data table */}
      <div className="bg-panel border border-border overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead className="bg-[#1a1a1a] border-b border-border">
            <tr>
              {["ID", "Type", "Model", "Status", "Daily Rate", "OEM Fuel"].map(
                (h) => (
                  <th
                    key={h}
                    className="p-3 label-caps text-secondary-foreground whitespace-nowrap"
                  >
                    {h}
                  </th>
                )
              )}
              <th className="p-3 label-caps text-secondary-foreground text-right">
                Actions
              </th>
            </tr>
          </thead>
          <tbody className="data-mono divide-y divide-border">
            {loading && !data && (
              <tr>
                <td colSpan={7}>
                  <LoadingPanel label="Loading roster..." />
                </td>
              </tr>
            )}
            {data?.items.map((e) => (
              <tr
                key={e.id}
                className="hover:bg-[#1a1a1a] transition-colors group border-l-2 border-transparent hover:border-l-primary"
              >
                <td className="p-3 text-foreground font-bold">{e.id}</td>
                <td className="p-3 text-subtle">{e.type}</td>
                <td className="p-3 text-subtle">{e.model}</td>
                <td className="p-3">
                  <StatusBadge status={e.currentStatus} />
                </td>
                <td className="p-3 text-subtle">
                  {formatINRFull(e.dailyRateInr)}/day
                </td>
                <td className="p-3 text-subtle">{e.oemFuelRateLph} L/h</td>
                <td className="p-3 text-right whitespace-nowrap">
                  <Link
                    href={`/equipment/${e.id}`}
                    className="text-primary hover:text-primary-pale p-1 inline-flex"
                    title="View Details"
                  >
                    <span className="material-symbols-outlined text-[20px]">
                      visibility
                    </span>
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        {/* Pagination */}
        {data && (
          <div className="p-2 border-t border-border flex justify-between items-center bg-panel">
            <span className="text-sm text-secondary-foreground">
              Showing {(data.page - 1) * data.pageSize + 1}–
              {Math.min(data.page * data.pageSize, data.total)} of {data.total}{" "}
              units
            </span>
            <div className="flex items-center gap-1">
              <button
                className="p-1 text-secondary-foreground hover:text-foreground disabled:opacity-40"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
              >
                <span className="material-symbols-outlined text-[20px]">
                  chevron_left
                </span>
              </button>
              <span className="data-mono text-foreground px-2">
                {data.page} / {data.totalPages}
              </span>
              <button
                className="p-1 text-secondary-foreground hover:text-foreground disabled:opacity-40"
                disabled={page >= data.totalPages}
                onClick={() => setPage((p) => p + 1)}
              >
                <span className="material-symbols-outlined text-[20px]">
                  chevron_right
                </span>
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
