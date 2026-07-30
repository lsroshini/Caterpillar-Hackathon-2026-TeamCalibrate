import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client.js";
import ActionPanel from "../components/dashboard/ActionPanel.jsx";
import EquipmentTable from "../components/dashboard/EquipmentTable.jsx";
import KpiCards from "../components/dashboard/KpiCards.jsx";

export default function DashboardPage() {
  const [summary, setSummary] = useState(null);
  const [actions, setActions] = useState([]);
  const [equipmentPage, setEquipmentPage] = useState({ items: [], total: 0, page: 1, size: 12 });
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [page, setPage] = useState(1);
  const [error, setError] = useState("");

  const loadDashboard = useCallback(async () => {
    try {
      setError("");
      const [summaryData, actionsData, equipmentData] = await Promise.all([
        api.getSummary(),
        api.getActions(),
        api.getEquipment({
          page,
          size: 12,
          ...(search ? { search } : {}),
          ...(statusFilter ? { status: statusFilter } : {}),
        }),
      ]);
      setSummary(summaryData);
      setActions(actionsData);
      setEquipmentPage(equipmentData);
    } catch (err) {
      setError(err.message);
    }
  }, [page, search, statusFilter]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  useEffect(() => {
    setPage(1);
  }, [search, statusFilter]);

  return (
    <div className="grid" style={{ gap: "20px" }}>
      {error && <p className="error">{error}</p>}
      <KpiCards summary={summary} />
      <div className="grid panel-grid">
        <ActionPanel actions={actions} />
        <EquipmentTable
          items={equipmentPage.items}
          total={equipmentPage.total}
          page={page}
          size={equipmentPage.size}
          search={search}
          statusFilter={statusFilter}
          onSearchChange={setSearch}
          onStatusChange={setStatusFilter}
          onPageChange={setPage}
        />
      </div>
    </div>
  );
}
