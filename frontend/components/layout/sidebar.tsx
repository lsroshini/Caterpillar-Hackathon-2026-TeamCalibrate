"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/", icon: "dashboard", label: "Dashboard" },
  { href: "/equipment", icon: "conveyor_belt", label: "Equipment" },
  { href: "/checkout", icon: "swap_horiz", label: "Check-in/out" },
  { href: "/analytics", icon: "analytics", label: "Analytics" },
  { href: "/advisor", icon: "lightbulb", label: "Advisor" },
  { href: "/alerts", icon: "warning", label: "Alerts" },
  { href: "/anomalies", icon: "error", label: "Anomalies" },
  { href: "/forecast", icon: "query_stats", label: "Forecast" },
  { href: "/carbon", icon: "eco", label: "Carbon" },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <>
      {/* Desktop sidebar */}
      <nav className="hidden md:flex flex-col fixed left-0 top-0 h-full w-64 bg-surface-dim border-r-2 border-border z-40">
        <div className="p-6 border-b-2 border-border">
          <h1 className="text-xl font-black text-primary">HEAVY-DUTY FLEET</h1>
          <p className="label-caps text-muted-foreground mt-1">
            Smart Rental Tracker
          </p>
        </div>
        <div className="flex-1 overflow-y-auto py-4">
          {NAV_ITEMS.map((item) => {
            const active =
              item.href === "/"
                ? pathname === "/"
                : pathname.startsWith(item.href);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-4 px-6 py-4 transition-all active:scale-95 duration-75",
                  active
                    ? "bg-primary text-on-primary-container font-bold border-l-4 border-primary-pale"
                    : "text-secondary-foreground hover:bg-hover hover:text-foreground"
                )}
              >
                <span
                  className={cn("material-symbols-outlined", active && "filled")}
                >
                  {item.icon}
                </span>
                <span className="label-caps">{item.label}</span>
              </Link>
            );
          })}
        </div>
        <div className="p-4 border-t-2 border-border flex items-center gap-4">
          <div className="w-10 h-10 border border-border bg-hover flex items-center justify-center">
            <span className="material-symbols-outlined text-primary">
              engineering
            </span>
          </div>
          <div className="flex-1 overflow-hidden">
            <p className="label-caps text-foreground truncate">Fleet Manager</p>
            <p className="text-sm text-muted-foreground truncate">Unit 01</p>
          </div>
        </div>
      </nav>

      {/* Mobile bottom nav */}
      <nav className="md:hidden fixed bottom-0 left-0 w-full bg-background border-t border-border z-[1100] flex justify-around items-center h-16">
        {NAV_ITEMS.slice(0, 5).map((item) => {
          const active =
            item.href === "/"
              ? pathname === "/"
              : pathname.startsWith(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={cn(
                "flex flex-col items-center justify-center w-full h-full transition-colors",
                active
                  ? "text-primary bg-primary/10 border-t-2 border-primary"
                  : "text-secondary-foreground hover:bg-hover"
              )}
            >
              <span
                className={cn("material-symbols-outlined", active && "filled")}
              >
                {item.icon}
              </span>
            </Link>
          );
        })}
      </nav>
    </>
  );
}
