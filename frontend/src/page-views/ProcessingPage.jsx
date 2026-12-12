"use client";

import { useQuery } from "@tanstack/react-query";
import { MainLayout } from "@/components/layout/MainLayout";
import { PageHeader } from "@/components/common/PageHeader";
import { ErrorMessage } from "@/components/common/ErrorMessage";
import { api } from "@/services/api";

export function ProcessingPage() {
  const query = useQuery({
    queryKey: ["jobs"],
    queryFn: () => api("/jobs"),
    refetchInterval: (state) => {
      const jobs = state.state.data || [];
      return jobs.some((job) => ["queued", "processing"].includes(job.status)) ? 2000 : false;
    },
  });
  return <MainLayout><PageHeader title="Processing queue" description="Background document-processing jobs." />
    <ErrorMessage error={query.error} />
    <div className="table-wrap"><table><thead><tr><th>Job ID</th><th>Document</th><th>Status</th><th>Progress</th><th>Error</th></tr></thead>
      <tbody>{(query.data || []).map((job) => <tr key={job.id}><td>{job.id}</td><td>{job.document_id}</td><td>{job.status}</td><td>{job.progress}%</td><td>{job.error || "—"}</td></tr>)}</tbody>
    </table></div>
  </MainLayout>;
}
