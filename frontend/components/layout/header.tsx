"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  get,
  post,
  type DashboardSummary,
  type SearchResponse,
} from "@/lib/api";
import { STATUS_STYLES } from "@/lib/format";
import { cn } from "@/lib/utils";

export function Header() {
  const [query, setQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [open, setOpen] = useState(false);
  const [alertCount, setAlertCount] = useState<number | null>(null);
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    get<DashboardSummary>("/api/dashboard/summary")
      .then((s) => setAlertCount(s.alertsUnresolved))
      .catch(() => setAlertCount(null));
  }, []);

  useEffect(() => {
    function onClickOutside(e: MouseEvent) {
      if (boxRef.current && !boxRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", onClickOutside);
    return () => document.removeEventListener("mousedown", onClickOutside);
  }, []);

  async function runSearch(e: React.FormEvent) {
    e.preventDefault();
    if (!query.trim()) return;
    setSearching(true);
    setOpen(true);
    try {
      const res = await post<SearchResponse>("/api/search", {
        query,
        limit: 8,
      });
      setResult(res);
    } catch {
      setResult(null);
    } finally {
      setSearching(false);
    }
  }

  return (
    <header className="flex justify-between items-center w-full px-6 h-16 bg-background border-b-2 border-border z-[1100] sticky top-0">
      <div className="md:hidden">
        <span className="text-lg font-bold text-primary">
          HEAVY-DUTY FLEET
        </span>
      </div>
      <div className="flex-1 flex justify-end items-center gap-4">
        {/* Natural language search */}
        <div className="relative hidden sm:block" ref={boxRef}>
          <form onSubmit={runSearch}>
            <span className="material-symbols-outlined absolute left-2 top-1/2 -translate-y-1/2 text-secondary-foreground text-[20px]">
              search
            </span>
            <input
              className="bg-card border border-border pl-9 pr-3 py-1.5 text-sm text-foreground focus:border-primary focus:outline-none w-72 placeholder:text-muted-foreground transition-colors"
              placeholder='Try "overdue excavators"...'
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onFocus={() => result && setOpen(true)}
            />
          </form>
          {open && (
            <div className="absolute right-0 top-full mt-1 w-[420px] max-h-96 overflow-y-auto bg-popover border border-border shadow-xl z-50">
              <div className="px-3 py-2 border-b border-border label-caps text-muted-foreground">
                {searching
                  ? "Parsing query with AI..."
                  : result
                    ? `${result.resultCount} results`
                    : "Search failed — is the backend running?"}
              </div>
              {result?.results.slice(0, 8).map((r) => (
                <Link
                  key={r.id}
                  href={`/equipment/${r.equipment_id}`}
                  className="flex items-center justify-between px-3 py-2 hover:bg-hover transition-colors border-b border-border/50"
                  onClick={() => setOpen(false)}
                >
                  <div>
                    <span className="data-mono text-foreground">
                      {r.equipment_id}
                    </span>
                    <span className="text-xs text-muted-foreground ml-2">
                      {r.equipment_type} · {r.site_city ?? "no site"}
                    </span>
                  </div>
                  <span
                    className={cn(
                      "px-2 py-0.5 text-[10px] font-bold uppercase",
                      STATUS_STYLES[r.status]?.bg ?? "bg-status-gray",
                      STATUS_STYLES[r.status]?.text ?? "text-white"
                    )}
                  >
                    {r.status}
                  </span>
                </Link>
              ))}
              {result && result.resultCount === 0 && (
                <div className="px-3 py-4 text-sm text-muted-foreground">
                  No rentals match that query.
                </div>
              )}
            </div>
          )}
        </div>
        {/* Alerts bell */}
        <Link
          href="/alerts"
          className="relative p-2 text-primary hover:bg-hover transition-colors"
        >
          <span className="material-symbols-outlined">notifications</span>
          {alertCount !== null && alertCount > 0 && (
            <span className="absolute -top-0.5 -right-0.5 min-w-4 h-4 px-0.5 bg-destructive text-white text-[10px] font-bold flex items-center justify-center">
              {alertCount}
            </span>
          )}
        </Link>
      </div>
    </header>
  );
}
