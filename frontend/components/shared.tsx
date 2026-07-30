import { cn } from "@/lib/utils";
import { SEVERITY_STYLES, STATUS_STYLES } from "@/lib/format";

/* Small building blocks shared across pages, styled per design/*.html */

export function KpiTile({
  label,
  value,
  accent,
  icon,
}: {
  label: string;
  value: string | number;
  accent?: "error" | "primary";
  icon?: string;
}) {
  return (
    <div
      className={cn(
        "bg-card border border-border p-4 flex flex-col justify-between hover:border-border-strong transition-colors relative group min-h-20",
        accent === "error" && "border-t-4 border-t-error"
      )}
    >
      <div className="absolute left-0 top-0 bottom-0 w-[2px] bg-primary opacity-0 group-hover:opacity-100 transition-opacity" />
      <span className="label-caps text-secondary-foreground mb-2 flex items-center gap-1">
        {icon && (
          <span
            className={cn(
              "material-symbols-outlined text-[16px]",
              accent === "error" ? "text-error" : "text-primary"
            )}
          >
            {icon}
          </span>
        )}
        {label}
      </span>
      <span
        className={cn(
          "data-mono text-xl font-semibold",
          accent === "error" ? "text-error" : "text-foreground"
        )}
      >
        {value}
      </span>
    </div>
  );
}

export function PanelHeader({
  title,
  right,
  tone,
}: {
  title: string;
  right?: React.ReactNode;
  tone?: "error" | "default";
}) {
  return (
    <div className="px-4 py-2 border-b border-border bg-panel-header flex justify-between items-center">
      <h2
        className={cn(
          "label-caps",
          tone === "error" ? "text-error" : "text-foreground"
        )}
      >
        {title}
      </h2>
      {right}
    </div>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const s = STATUS_STYLES[status] ?? {
    bg: "bg-status-gray",
    text: "text-foreground",
    label: status,
  };
  return (
    <span
      className={cn(
        "px-2 py-1 text-[10px] font-bold uppercase inline-block label-caps",
        s.bg,
        s.text,
        status === "overdue" && "animate-pulse"
      )}
    >
      {s.label}
    </span>
  );
}

export function SeverityChip({ severity }: { severity: string }) {
  const s = SEVERITY_STYLES[severity] ?? SEVERITY_STYLES.low;
  return (
    <span className={cn("label-caps px-2 py-1", s.chip)}>{severity}</span>
  );
}

export function LoadingPanel({ label = "Loading..." }: { label?: string }) {
  return (
    <div className="flex items-center justify-center p-12 gap-3 text-muted-foreground">
      <span className="material-symbols-outlined animate-spin">
        progress_activity
      </span>
      <span className="data-mono">{label}</span>
    </div>
  );
}

export function ErrorPanel({ message }: { message: string }) {
  return (
    <div className="border border-error-container bg-card p-6 flex items-center gap-3">
      <span className="material-symbols-outlined text-error">error</span>
      <div>
        <p className="label-caps text-error">Backend unreachable</p>
        <p className="text-sm text-muted-foreground mt-1">
          {message} — make sure the FastAPI server is running on{" "}
          <code className="data-mono">localhost:8000</code>.
        </p>
      </div>
    </div>
  );
}
