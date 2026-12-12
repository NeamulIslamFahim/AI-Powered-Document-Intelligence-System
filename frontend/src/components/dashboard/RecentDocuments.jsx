import Link from "next/link";
import { StatusBadge } from "@/components/common/StatusBadge";

export function RecentDocuments({ items = [] }) {
  return (
    <section className="panel" style={{ marginTop: 18 }}>
      <h2>Recent documents</h2>
      <div className="table-wrap"><table>
        <thead><tr><th>Filename</th><th>Type</th><th>Status</th><th>Created</th></tr></thead>
        <tbody>{items.map((item) => <tr key={item.id}>
          <td><Link href={`/documents/${item.id}`}>{item.original_filename}</Link></td>
          <td>{item.file_type}</td><td><StatusBadge status={item.processing_status} /></td>
          <td>{item.created_at ? new Date(item.created_at).toLocaleString() : "—"}</td>
        </tr>)}</tbody>
      </table></div>
      {!items.length && <p className="muted">No documents uploaded yet.</p>}
    </section>
  );
}
