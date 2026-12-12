"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/services/api";
import { documentService } from "@/services/documentService";
import { ErrorMessage } from "@/components/common/ErrorMessage";
import { ComparisonResults } from "@/components/verification/ComparisonResults";

const initialMapping = "invoice_number=Invoice Number,supplier_name=Supplier Name,customer_name=Customer Name,subtotal=Subtotal,tax=Tax,total_amount=Total,currency=Currency";
const SPREADSHEET_EXTENSIONS = ["xlsx", "xls", "csv"];

export function PdfExcelVerifier() {
  const documents = useQuery({ queryKey: ["documents", "verification"], queryFn: () => documentService.list({ page_size: "100" }) });
  const [pdfIds, setPdfIds] = useState([]);
  const [pdfExtension, setPdfExtension] = useState("pdf");
  const [spreadsheetExtension, setSpreadsheetExtension] = useState("all");
  const [spreadsheetIds, setSpreadsheetIds] = useState([]);
  const [mapping, setMapping] = useState(initialMapping);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);
  const pdfs = (documents.data?.items || []).filter((document) => document.file_type === pdfExtension && document.invoice_count > 0);
  const sheets = (documents.data?.items || []).filter((document) =>
    (spreadsheetExtension === "all" || document.file_type === spreadsheetExtension)
    && SPREADSHEET_EXTENSIONS.includes(document.file_type)
    && document.sheet_count > 0,
  );

  async function compare(event) {
    event.preventDefault();
    setError(null);
    setResult(null);
    setLoading(true);
    try {
      const column_mapping = Object.fromEntries(
        mapping.split(",").map((pair) => pair.split("=").map((value) => value.trim())).filter((pair) => pair.length === 2 && pair[0] && pair[1]),
      );
      setResult(await api("/verification/pdf-to-excel", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pdf_document_ids: pdfIds, spreadsheet_document_ids: spreadsheetIds, column_mapping }),
      }));
    } catch (compareError) {
      setError(compareError);
    } finally {
      setLoading(false);
    }
  }

  return <section className="panel" style={{ marginTop: 16 }}>
    <h2>PDFs to spreadsheets</h2>
    <p className="muted">Choose each file extension first. The next file list filters to uploaded files with that extension. Select up to 20 files in each list; invoice records are checked across all selected spreadsheet sheets.</p>
    <form onSubmit={compare} style={{ display: "grid", gap: 12 }}>
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 280px), 1fr))" }}>
        <label className="muted">PDF file extension
          <select aria-label="PDF file extension" value={pdfExtension} onChange={(event) => { setPdfExtension(event.target.value); setPdfIds([]); setResult(null); }} style={{ display: "block", width: "100%", marginTop: 6 }}>
            <option value="pdf">PDF (.pdf)</option>
          </select>
          <span style={{ display: "block", marginTop: 10 }}>Matching PDFs ({pdfIds.length} selected)</span>
          <select aria-label="Select matching PDFs for spreadsheet cross validation" multiple value={pdfIds} onChange={(event) => { setPdfIds(Array.from(event.target.selectedOptions).map((option) => option.value)); setResult(null); }} style={{ display: "block", width: "100%", minHeight: 180, marginTop: 6 }}>
            {pdfs.map((document) => <option key={document.id} value={document.id}>{document.original_filename}</option>)}
          </select>
        </label>
        <label className="muted">Spreadsheet file extension
          <select aria-label="Spreadsheet file extension" value={spreadsheetExtension} onChange={(event) => { setSpreadsheetExtension(event.target.value); setSpreadsheetIds([]); setResult(null); }} style={{ display: "block", width: "100%", marginTop: 6 }}>
            <option value="all">All spreadsheet formats</option>
            <option value="xlsx">XLSX (.xlsx)</option>
            <option value="xls">XLS (.xls)</option>
            <option value="csv">CSV (.csv)</option>
          </select>
          <span style={{ display: "block", marginTop: 10 }}>Matching spreadsheet files ({spreadsheetIds.length} selected)</span>
          <select aria-label="Select matching spreadsheets for cross validation" multiple value={spreadsheetIds} onChange={(event) => { setSpreadsheetIds(Array.from(event.target.selectedOptions).map((option) => option.value)); setResult(null); }} style={{ display: "block", width: "100%", minHeight: 180, marginTop: 6 }}>
            {sheets.map((document) => <option key={document.id} value={document.id}>{document.original_filename}</option>)}
          </select>
        </label>
      </div>
      <p className="muted" style={{ margin: 0 }}>Hold Ctrl or Command while selecting multiple files.</p>
      <label className="muted">Invoice field = spreadsheet column mapping
        <input value={mapping} onChange={(event) => setMapping(event.target.value)} aria-label="Invoice field to spreadsheet column mappings" style={{ display: "block", width: "100%", marginTop: 6 }} />
      </label>
      <div><button type="submit" disabled={loading || !pdfIds.length || !spreadsheetIds.length || pdfIds.length > 20 || spreadsheetIds.length > 20}>{loading ? "Comparing..." : `Compare ${pdfIds.length} PDF(s) with ${spreadsheetIds.length} spreadsheet(s)`}</button></div>
    </form>
    <div style={{ marginTop: 12 }}><ErrorMessage error={documents.error || error} /></div>
    {result && <>
      <div className="grid" style={{ marginTop: 16 }}>
        {Object.entries(result.summary || {}).map(([name, count]) => <div className="metric" key={name}><span className="muted">{name.replaceAll("_", " ")}</span><div className="metric-value">{count}</div></div>)}
      </div>
      <ComparisonResults items={result.results} />
      {!!result.unmatched_spreadsheet_records?.length && <section className="panel" style={{ marginTop: 14 }}>
        <h3>Spreadsheet invoices not found in selected PDFs</h3>
        <div className="table-wrap"><table><thead><tr><th>Spreadsheet</th><th>Sheet</th><th>Row</th><th>Invoice number</th></tr></thead>
          <tbody>{result.unmatched_spreadsheet_records.map((row, index) => <tr key={`${row.spreadsheet_document_id}-${row.sheet_name}-${row.row_number}-${index}`}><td>{row.spreadsheet_filename}</td><td>{row.sheet_name}</td><td>{row.row_number}</td><td>{row.invoice_number || "—"}</td></tr>)}</tbody>
        </table></div>
      </section>}
    </>}
  </section>;
}
