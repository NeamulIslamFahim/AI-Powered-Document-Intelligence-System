"use client";

import { useState } from "react";
import { api } from "@/services/api";
import { ErrorMessage } from "@/components/common/ErrorMessage";

const accepted = ".pdf,.jpg,.jpeg,.png,.tif,.tiff,.xlsx,.xls,.csv";

export function FileDropzone() {
  const [files, setFiles] = useState([]);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);

  async function uploadFiles() {
    setLoading(true);
    setError(null);
    setResult(null);
    const form = new FormData();
    files.forEach((file) => form.append("files", file));
    try {
      setResult(await api("/documents/upload", { method: "POST", body: form }));
      setFiles([]);
    } catch (uploadError) {
      setError(uploadError);
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="panel">
      <div className="dropzone">
        <h2>Upload business documents</h2>
        <p className="muted">PDF, images, Excel workbooks, and CSV files</p>
        <input type="file" multiple accept={accepted} onChange={(event) => setFiles(Array.from(event.target.files || []))} />
      </div>
      {!!files.length && <ul>{files.map((file) => <li key={`${file.name}-${file.size}`}>{file.name} ({Math.ceil(file.size / 1024)} KB)</li>)}</ul>}
      <button disabled={!files.length || loading} onClick={uploadFiles}>{loading ? "Uploading..." : `Upload ${files.length || ""} file${files.length === 1 ? "" : "s"}`}</button>
      <div style={{ marginTop: 12 }}><ErrorMessage error={error} /></div>
      {result && <div className="panel" style={{ marginTop: 14 }}><strong>Upload results</strong><pre>{JSON.stringify(result, null, 2)}</pre></div>}
    </section>
  );
}
