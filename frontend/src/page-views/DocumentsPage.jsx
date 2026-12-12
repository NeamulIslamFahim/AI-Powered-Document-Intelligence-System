"use client";

import { useQuery } from "@tanstack/react-query";
import { MainLayout } from "@/components/layout/MainLayout";
import { PageHeader } from "@/components/common/PageHeader";
import { ErrorMessage } from "@/components/common/ErrorMessage";
import { DocumentTable } from "@/components/documents/DocumentTable";
import { documentService } from "@/services/documentService";

export function DocumentsPage() {
  const query = useQuery({ queryKey: ["documents"], queryFn: () => documentService.list({ page_size: "100" }) });
  return <MainLayout><PageHeader title="All documents" description="Uploaded documents and processing status." />
    <ErrorMessage error={query.error} /><DocumentTable items={query.data?.items} showDelete />
  </MainLayout>;
}
