export function ComparisonResults({ items = [] }) {
  if (!items.length) return <p className="muted">No comparison results.</p>;

  return <div style={{ display: "grid", gap: 12, marginTop: 16 }}>
    {items.map((item, index) => {
      const leftName = item.pdf_filename || item.source_document_id;
      const rightName = item.target_filename || item.spreadsheet_filename || item.target_document_id || "Selected comparison files";
      return <section className="panel" key={`${item.source_document_id}-${item.target_document_id || item.spreadsheet_document_id}-${item.invoice_number || "invoice"}-${index}`}>
        <div className="form-row" style={{ justifyContent: "space-between" }}>
          <div>
            <strong>{item.invoice_number || "Invoice record"}</strong>
            <div className="muted">{leftName} ↔ {rightName}{item.sheet_name ? ` · ${item.sheet_name}, row ${item.row_number}` : ""}</div>
          </div>
          <span className="status">{item.status.replaceAll("_", " ")}</span>
        </div>
        {item.fields?.length > 0 && <div className="table-wrap" style={{ marginTop: 12 }}>
          <table style={{ minWidth: 560 }}>
            <thead><tr><th>Field</th><th>PDF</th><th>Other file</th><th>Result</th></tr></thead>
            <tbody>{item.fields.map((field) => <tr key={field.field}>
              <td>{field.field.replaceAll("_", " ")}</td>
              <td>{field.left_value ?? field.pdf_value ?? "—"}</td>
              <td>{field.right_value ?? field.spreadsheet_value ?? "—"}</td>
              <td>{field.status}</td>
            </tr>)}</tbody>
          </table>
        </div>}
      </section>;
    })}
  </div>;
}
