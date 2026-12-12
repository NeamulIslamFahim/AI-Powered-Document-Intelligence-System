"use client";

import { useQuery } from "@tanstack/react-query";
import { MainLayout } from "@/components/layout/MainLayout";
import { PageHeader } from "@/components/common/PageHeader";
import { DocumentTable } from "@/components/documents/DocumentTable";
import { ErrorMessage } from "@/components/common/ErrorMessage";
import { documentService } from "@/services/documentService";

export function ExtractionPage() {
  const query = useQuery({ queryKey: ["documents"], queryFn: () => documentService.list({ page_size: "100" }) });
  return <MainLayout><PageHeader title="Data extraction" description="Inspect extracted invoice records." /><ErrorMessage error={query.error} /><DocumentTable items={query.data?.items} /></MainLayout>;
}
