"use client";

import { useState } from "react";
import { api } from "@/services/api";
import { ErrorMessage } from "@/components/common/ErrorMessage";

export function ValidationWorkspace() {
  const [documentId, setDocumentId] = useState("");
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  async function load(event) {
    event.preventDefault();
    setError(null);
    try {
      setData(await api(`/documents/${encodeURIComponent(documentId)}/validation`));
    } catch (loadError) {
      setError(loadError);
    }
  }
  return <section className="panel">
    <form className="form-row" onSubmit={load}>
      <input value={documentId} onChange={(event) => setDocumentId(event.target.value)} placeholder="Document ID" required />
      <button>Load validation</button>
    </form>
    <div style={{ marginTop: 12 }}><ErrorMessage error={error} /></div>
    {data && <><h3>Status: {data.status}</h3>{data.errors.map((item, index) => <div className="panel" key={`${item.rule_code}-${index}`} style={{ marginBottom: 8 }}><strong>{item.severity}: {item.rule_code}</strong><p>{item.message}</p></div>)}</>}
  </section>;
}
