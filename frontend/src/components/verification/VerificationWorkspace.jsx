"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/services/api";
import { documentService } from "@/services/documentService";
import { ErrorMessage } from "@/components/common/ErrorMessage";
import { PdfExcelVerifier } from "@/components/verification/PdfExcelVerifier";
import { ComparisonResults } from "@/components/verification/ComparisonResults";

const FILE_FORMATS = [
  ["pdf", "PDF (.pdf)"],
  ["jpg", "JPG (.jpg/.jpeg)"],
  ["png", "PNG (.png)"],
  ["tiff", "TIFF (.tif/.tiff)"],
  ["xlsx", "XLSX (.xlsx)"],
  ["xls", "XLS (.xls)"],
  ["csv", "CSV (.csv)"],
];

export function VerificationWorkspace() {
  const documents = useQuery({ queryKey: ["documents"], queryFn: () => documentService.list({ page_size: "100" }) });
  const [sourceExtension, setSourceExtension] = useState("pdf");
  const [targetExtension, setTargetExtension] = useState("pdf");
  const [sourceIds, setSourceIds] = useState([]);
  const [targetIds, setTargetIds] = useState([]);
  const [comparison, setComparison] = useState(null);
  const [error, setError] = useState(null);
  const sourceFiles = (documents.data?.items || []).filter((document) => document.file_type === sourceExtension && document.invoice_count > 0);
  const targetFiles = (documents.data?.items || []).filter((document) => document.file_type === targetExtension && document.invoice_count > 0);
  const overlappingSelection = sourceIds.some((id) => targetIds.includes(id));

  async function compare() {
    setError(null);
    setComparison(null);
    try {
      setComparison(await api("/verification/documents-to-documents", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ source_document_ids: sourceIds, target_document_ids: targetIds }),
      }));
    } catch (compareError) {
      setError(compareError);
    }
  }

  return <div>
    <section className="panel">
      <h2>File to file</h2>
      <p className="muted">Choose an extension in each column; the matching uploaded files appear in the next list. Supported formats: PDF, JPG, PNG, TIFF, XLSX, XLS, and CSV. Select up to 20 files on each side.</p>
      <ErrorMessage error={documents.error || error} />
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 300px), 1fr))" }}>
        <label className="muted">Source file extension
          <select aria-label="Source file extension" value={sourceExtension} onChange={(event) => { setSourceExtension(event.target.value); setSourceIds([]); setComparison(null); }} style={{ display: "block", width: "100%", marginTop: 6 }}>
            {FILE_FORMATS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
          <span style={{ display: "block", marginTop: 10 }}>Matching source files ({sourceIds.length} selected)</span>
          <select aria-label="Select source files" multiple value={sourceIds} onChange={(event) => { setSourceIds(Array.from(event.target.selectedOptions).map((option) => option.value)); setComparison(null); }} style={{ display: "block", width: "100%", minHeight: 180, marginTop: 6 }}>
            {sourceFiles.map((document) => <option key={document.id} value={document.id} disabled={targetIds.includes(document.id)}>{document.original_filename}</option>)}
          </select>
        </label>
        <label className="muted">Compare against file extension
          <select aria-label="Comparison file extension" value={targetExtension} onChange={(event) => { setTargetExtension(event.target.value); setTargetIds([]); setComparison(null); }} style={{ display: "block", width: "100%", marginTop: 6 }}>
            {FILE_FORMATS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
          <span style={{ display: "block", marginTop: 10 }}>Matching comparison files ({targetIds.length} selected)</span>
          <select aria-label="Select comparison files" multiple value={targetIds} onChange={(event) => { setTargetIds(Array.from(event.target.selectedOptions).map((option) => option.value)); setComparison(null); }} style={{ display: "block", width: "100%", minHeight: 180, marginTop: 6 }}>
            {targetFiles.map((document) => <option key={document.id} value={document.id} disabled={sourceIds.includes(document.id)}>{document.original_filename}</option>)}
          </select>
        </label>
      </div>
      <p className="muted" style={{ marginBottom: 0 }}>Hold Ctrl or Command to select multiple files.</p>
      {overlappingSelection && <p role="alert" className="error">The same file cannot be selected on both sides.</p>}
      <div className="form-row" style={{ marginTop: 12 }}>
        <button disabled={!sourceIds.length || !targetIds.length || overlappingSelection || sourceIds.length > 20 || targetIds.length > 20} onClick={compare}>Compare selected files</button>
        <span className="muted">{sourceIds.length} source · {targetIds.length} comparison</span>
      </div>
      {comparison && <>
        <p className="muted">{comparison.comparisons.length} invoice comparisons across selected files.</p>
        <ComparisonResults items={comparison.comparisons} />
      </>}
    </section>
    <PdfExcelVerifier />
  </div>;
}
