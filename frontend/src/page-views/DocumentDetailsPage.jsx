"use client";

import { useQuery } from "@tanstack/react-query";
import { MainLayout } from "@/components/layout/MainLayout";
import { ErrorMessage } from "@/components/common/ErrorMessage";
import { StatusBadge } from "@/components/common/StatusBadge";
import { documentService } from "@/services/documentService";

export function DocumentDetailsPage({ id }) {
  const query = useQuery({ queryKey: ["document", id], queryFn: () => documentService.get(id), enabled: Boolean(id) });
  const document = query.data;
  return <MainLayout>
    <h1 className="page-title">{document?.original_filename || "Document details"}</h1>
    <ErrorMessage error={query.error} />
    {document && <>
      <section className="panel" style={{ marginTop: 16 }}>
        <p><strong>Status:</strong> <StatusBadge status={document.processing_status} /></p>
        <p><strong>File type:</strong> {document.file_type}</p>
        <p><strong>Extraction:</strong> {document.extraction_method || "Pending"}</p>
        {document.error_message && <ErrorMessage error={new Error(document.error_message)} />}
      </section>
      <section className="panel" style={{ marginTop: 16 }}><h2>Invoice data ({document.invoice_count || 0})</h2>
        {(document.invoices || (document.invoice ? [document.invoice] : [])).map((invoice) => <details key={invoice.id} open={(document.invoices?.length || 0) === 1}>
          <summary>{invoice.invoice_number || `Invoice #${invoice.id}`} · {invoice.supplier_name || "Unknown supplier"}</summary>
          <pre>{JSON.stringify(invoice, null, 2)}</pre>
        </details>)}
        {!document.invoice_count && <p className="muted">No invoice records extracted.</p>}
      </section>
      <section className="panel" style={{ marginTop: 16 }}><h2>Extracted text</h2>{document.text?.map((row, index) => <details key={index}><summary>{row.page_number ? `Page ${row.page_number}` : `${row.sheet_name} row ${row.row_number}`}</summary><pre>{row.text}</pre></details>)}</section>
    </>}
  </MainLayout>;
}
