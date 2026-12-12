"use client";

import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { StatusBadge } from "@/components/common/StatusBadge";
import { documentService } from "@/services/documentService";

export function DocumentTable({ items = [], showDelete = false }) {
  const queryClient = useQueryClient();
  const deleteMutation = useMutation({
    mutationFn: documentService.delete,
    onSuccess: (_result, id) => {
      queryClient.invalidateQueries({ queryKey: ["documents"] });
      queryClient.invalidateQueries({ queryKey: ["dashboard"] });
      queryClient.removeQueries({ queryKey: ["document", id] });
    },
  });

  function deleteDocument(item) {
    if (!window.confirm(`Delete "${item.original_filename}"? This permanently removes the uploaded file and its extracted data.`)) return;
    deleteMutation.mutate(item.id);
  }

  return (
    <>
      {deleteMutation.error && <div className="error-box" role="alert">{deleteMutation.error.message}</div>}
      <div className="table-wrap"><table>
        <thead><tr><th>Filename</th><th>Type</th><th>Pages</th><th>Invoices</th><th>Status</th><th>Uploaded</th>{showDelete && <th>Actions</th>}</tr></thead>
        <tbody>{items.map((item) => <tr key={item.id}>
          <td><Link href={`/documents/${item.id}`}>{item.original_filename}</Link></td>
          <td>{item.file_type}</td><td>{item.page_count ?? item.sheet_count ?? "—"}</td>
          <td>{item.invoice_count ?? (item.invoice ? 1 : 0)}</td>
          <td><StatusBadge status={item.processing_status} /></td>
          <td>{item.created_at ? new Date(item.created_at).toLocaleDateString() : "—"}</td>
          {showDelete && <td><button type="button" className="button-danger" disabled={deleteMutation.isPending && deleteMutation.variables === item.id} onClick={() => deleteDocument(item)}>{deleteMutation.isPending && deleteMutation.variables === item.id ? "Deleting…" : "Delete"}</button></td>}
        </tr>)}</tbody>
      </table></div>
    </>
  );
}
