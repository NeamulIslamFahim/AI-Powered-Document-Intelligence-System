"use client";

import { useState } from "react";
import Link from "next/link";
import { api } from "@/services/api";
import { ErrorMessage } from "@/components/common/ErrorMessage";

export function SearchWorkspace() {
  const [query, setQuery] = useState("");
  const [mode, setMode] = useState("keyword");
  const [items, setItems] = useState([]);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);
  async function search(event) {
    event.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const result = await api(`/search?q=${encodeURIComponent(query)}&mode=${mode}`);
      setItems(result.items);
    } catch (searchError) {
      setError(searchError);
    } finally {
      setLoading(false);
    }
  }
  return (
    <section className="panel">
      <form className="form-row" onSubmit={search}>
        <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Invoice, supplier, filename, or extracted text" />
        <select value={mode} onChange={(event) => setMode(event.target.value)} aria-label="Search mode">
          <option value="keyword">Keyword</option>
          <option value="semantic">Semantic</option>
        </select>
        <button disabled={loading || !query.trim()}>{loading ? "Searching..." : "Search"}</button>
      </form>
      <div style={{ marginTop: 12 }}><ErrorMessage error={error} /></div>
      {items.map((item) => <div key={item.document_id} style={{ padding: 12, borderBottom: "1px solid var(--line)" }}>
        <Link href={`/documents/${item.document_id}`}>{item.filename}</Link>
        <div className="muted">{item.invoice_number || "No invoice number"} · {item.supplier_name || "Supplier unknown"}</div>
      </div>)}
      {!items.length && !error && <p className="muted">Search processed document text and invoice metadata.</p>}
    </section>
  );
}
