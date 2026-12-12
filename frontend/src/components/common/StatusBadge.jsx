export function StatusBadge({ status }) {
  return <span className="status">{String(status || "unknown").replaceAll("_", " ")}</span>;
}
