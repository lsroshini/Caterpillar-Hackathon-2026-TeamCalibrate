export default function KpiCards({ summary }) {
  if (!summary) return null;

  const cards = [
    { label: "Total Equipment", value: summary.total_equipment, tone: "" },
    { label: "Rented", value: summary.rented, tone: "success" },
    { label: "Available", value: summary.available, tone: "" },
    { label: "Overdue", value: summary.overdue, tone: summary.overdue ? "critical" : "" },
    { label: "Needs Maintenance", value: summary.needs_maintenance, tone: summary.needs_maintenance ? "warning" : "" },
    { label: "Fleet Utilization", value: `${summary.fleet_utilization_pct}%`, tone: "success" },
    { label: "Open Alerts", value: summary.open_alerts, tone: summary.open_alerts ? "warning" : "" },
    { label: "Active Rentals", value: summary.active_rentals, tone: "" },
  ];

  return (
    <section className="grid kpi-grid">
      {cards.map((card) => (
        <article key={card.label} className={`card kpi-card ${card.tone}`}>
          <div className="label">{card.label}</div>
          <div className="value">{card.value}</div>
        </article>
      ))}
    </section>
  );
}
