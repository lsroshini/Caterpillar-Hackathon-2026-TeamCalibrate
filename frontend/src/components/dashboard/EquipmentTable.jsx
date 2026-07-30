function StatusChip({ status }) {
  return <span className={`status-chip ${status}`}>{status.replace("_", " ")}</span>;
}

function ConditionChip({ condition }) {
  return <span className={`condition-chip ${condition}`}>{condition.replace("_", " ")}</span>;
}

export default function EquipmentTable({
  items,
  total,
  page,
  size,
  search,
  statusFilter,
  onSearchChange,
  onStatusChange,
  onPageChange,
}) {
  const totalPages = Math.max(1, Math.ceil(total / size));

  return (
    <section className="card">
      <h2>Live Equipment Fleet</h2>
      <div className="toolbar">
        <input
          type="search"
          placeholder="Search by code or type"
          value={search}
          onChange={(event) => onSearchChange(event.target.value)}
        />
        <select value={statusFilter} onChange={(event) => onStatusChange(event.target.value)}>
          <option value="">All statuses</option>
          <option value="available">Available</option>
          <option value="rented">Rented</option>
          <option value="overdue">Overdue</option>
          <option value="maintenance">Maintenance</option>
        </select>
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Code</th>
              <th>Type</th>
              <th>Status</th>
              <th>Site</th>
              <th>Condition</th>
              <th>Utilization</th>
              <th>Return In</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.id}>
                <td>{item.code}</td>
                <td>{item.type}</td>
                <td>
                  <StatusChip status={item.status} />
                </td>
                <td>{item.current_site_code || <span className="muted">Unassigned</span>}</td>
                <td>
                  <ConditionChip condition={item.current_condition} />
                </td>
                <td>{item.utilization_pct != null ? `${item.utilization_pct}%` : "—"}</td>
                <td>
                  {item.active_rental?.days_to_return != null
                    ? `${item.active_rental.days_to_return}d`
                    : "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="pagination">
        <span className="muted">
          Showing {(page - 1) * size + 1}-{Math.min(page * size, total)} of {total}
        </span>
        <div>
          <button type="button" disabled={page <= 1} onClick={() => onPageChange(page - 1)}>
            Previous
          </button>{" "}
          <button type="button" disabled={page >= totalPages} onClick={() => onPageChange(page + 1)}>
            Next
          </button>
        </div>
      </div>
    </section>
  );
}
