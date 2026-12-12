"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/services/api";
import { documentService } from "@/services/documentService";
import { ErrorMessage } from "@/components/common/ErrorMessage";

const editableFields = [
  "invoice_number", "invoice_date", "due_date", "supplier_name", "supplier_address", "supplier_tax_id",
  "customer_name", "customer_address", "subtotal", "discount", "tax", "shipping_cost",
  "total_amount", "currency", "payment_terms",
];
const numericFields = new Set([
  "subtotal", "discount", "tax", "shipping_cost", "total_amount",
  "quantity", "unit_price", "line_total",
]);
const lineItemFields = ["description", "product_code", "quantity", "unit", "unit_price", "discount", "tax", "line_total"];
const lineItemNumericFields = new Set(["quantity", "unit_price", "discount", "tax", "line_total"]);
const dateFields = new Set(["invoice_date", "due_date"]);

function ReviewCard({ document, invoice, onSaved }) {
  const [values, setValues] = useState(() => Object.fromEntries(editableFields.map((field) => [field, invoice[field] ?? ""])));
  const [lineItems, setLineItems] = useState(() => (invoice.line_items || []).map((item) => ({ ...item })));
  const mutation = useMutation({
    mutationFn: (corrections) => api(`/documents/${document.id}/corrections?invoice_id=${invoice.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(corrections),
    }),
    onSuccess: onSaved,
  });
  function submit(event) {
    event.preventDefault();
    const corrections = editableFields
      .filter((field) => String(values[field]) !== String(invoice[field] ?? ""))
      .map((field) => ({
        field_name: field,
        corrected_value: values[field] === "" ? null : numericFields.has(field) ? Number(values[field]) : values[field],
        reason: "Verified during manual document review.",
      }));
    const originalLineItems = invoice.line_items || [];
    if (JSON.stringify(lineItems) !== JSON.stringify(originalLineItems)) {
      corrections.push({
        field_name: "line_items",
        corrected_value: lineItems.map((item) => Object.fromEntries(lineItemFields.map((field) => [
          field,
          lineItemNumericFields.has(field)
            ? item[field] === "" || item[field] == null ? null : Number(item[field])
            : item[field] || null,
        ]))),
        reason: "Verified during manual document review.",
      });
    }
    if (corrections.length) mutation.mutate(corrections);
  }
  return <section className="panel" style={{ marginBottom: 14 }}>
    <h3><Link href={`/documents/${document.id}`}>{document.original_filename}</Link> · {invoice.invoice_number || `Invoice #${invoice.id}`}</h3>
    <p className="muted">{document.error_message || "Check extracted values against the source."}</p>
    <form onSubmit={submit} className="review-form">
      <div className="grid review-fields">{editableFields.map((field) => <label key={field} className="muted">
        {field.replaceAll("_", " ")}
        <input
          type={numericFields.has(field) ? "number" : dateFields.has(field) ? "date" : "text"}
          step={numericFields.has(field) ? "any" : undefined}
          style={{ display: "block", width: "100%", marginTop: 5 }}
          value={values[field]}
          onChange={(event) => setValues((current) => ({ ...current, [field]: event.target.value }))}
        />
      </label>)}</div>
      <div className="review-line-items">
        <h4>Line items</h4>
        <div className="table-wrap">
          <table>
            <thead><tr>{lineItemFields.map((field) => <th key={field}>{field.replaceAll("_", " ")}</th>)}<th>Action</th></tr></thead>
            <tbody>{lineItems.map((item, index) => <tr key={index}>
              {lineItemFields.map((field) => <td key={field}>
                <input
                  aria-label={`Line ${index + 1} ${field}`}
                  type={lineItemNumericFields.has(field) ? "number" : "text"}
                  step={lineItemNumericFields.has(field) ? "any" : undefined}
                  value={item[field] ?? ""}
                  onChange={(event) => setLineItems((current) => current.map((row, rowIndex) => (
                    rowIndex === index ? { ...row, [field]: event.target.value } : row
                  )))}
                />
              </td>)}
              <td><button type="button" onClick={() => setLineItems((current) => current.filter((_, rowIndex) => rowIndex !== index))}>Remove</button></td>
            </tr>)}</tbody>
          </table>
        </div>
        <button type="button" onClick={() => setLineItems((current) => [...current, Object.fromEntries(lineItemFields.map((field) => [field, ""]))])}>Add line item</button>
      </div>
      <button className="review-save" disabled={mutation.isPending}>{mutation.isPending ? "Saving..." : "Save corrections"}</button>
    </form>
    {mutation.isError && <div style={{ marginTop: 10 }}><ErrorMessage error={mutation.error} /></div>}
    {mutation.isSuccess && <p className="muted">Corrections saved. Review status: {mutation.data.review_status}.</p>}
  </section>;
}

export function ManualReviewWorkspace() {
  const client = useQueryClient();
  const [page, setPage] = useState(1);
  const query = useQuery({
    queryKey: ["documents", "review"],
    queryFn: () => documentService.list({ status: "needs_review", page_size: "100", include_invoices: "true" }),
  });
  const pendingInvoices = (query.data?.items || []).flatMap((document) =>
    (document.invoices || (document.invoice ? [document.invoice] : []))
      .filter((invoice) => invoice.review_status === "pending")
      .map((invoice) => ({ document, invoice })),
  );
  const pageSize = 10;
  const pageCount = Math.max(1, Math.ceil(pendingInvoices.length / pageSize));
  const visibleInvoices = pendingInvoices.slice((page - 1) * pageSize, page * pageSize);
  return <>
    <ErrorMessage error={query.error} />
    {visibleInvoices.map(({ document, invoice }) => <ReviewCard key={`${document.id}-${invoice.id}`} document={document} invoice={invoice} onSaved={() => {
        setPage(1);
        client.invalidateQueries({ queryKey: ["documents"] });
        client.invalidateQueries({ queryKey: ["documents", "review"] });
      }} />)}
    {pageCount > 1 && <div className="form-row" style={{ justifyContent: "center", margin: "16px 0" }}>
      <button type="button" disabled={page === 1} onClick={() => setPage((current) => current - 1)}>Previous</button>
      <span className="muted">Page {page} of {pageCount} ({pendingInvoices.length} invoices)</span>
      <button type="button" disabled={page === pageCount} onClick={() => setPage((current) => current + 1)}>Next</button>
    </div>}
    {pendingInvoices.length === 0 && <section className="panel muted">No invoices currently need review.</section>}
  </>;
}
