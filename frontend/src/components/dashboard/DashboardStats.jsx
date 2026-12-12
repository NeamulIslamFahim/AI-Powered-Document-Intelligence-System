const metricLabels = [
  ["total_documents", "Total documents"],
  ["completed", "Successfully processed"],
  ["processing", "Processing"],
  ["failed", "Failed"],
  ["needs_review", "Requires review"],
  ["invoices", "Extracted invoices"],
  ["validation_errors", "Validation errors"],
];

export function DashboardStats({ data = {} }) {
  return <div className="grid">{metricLabels.map(([key, label]) => (
    <div className="metric" key={key}><span className="muted">{label}</span><div className="metric-value">{data[key] ?? "—"}</div></div>
  ))}</div>;
}
