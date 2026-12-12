"use client";

import { useQuery } from "@tanstack/react-query";
import { MainLayout } from "@/components/layout/MainLayout";
import { PageHeader } from "@/components/common/PageHeader";
import { ErrorMessage } from "@/components/common/ErrorMessage";
import { DashboardStats } from "@/components/dashboard/DashboardStats";
import { RecentDocuments } from "@/components/dashboard/RecentDocuments";
import { documentService } from "@/services/documentService";

export function DashboardPage() {
  const dashboard = useQuery({ queryKey: ["dashboard"], queryFn: documentService.dashboard });
  const documents = useQuery({ queryKey: ["documents", "recent"], queryFn: () => documentService.list({ page_size: "8" }) });
  return <MainLayout>
    <PageHeader title="Document intelligence" description="Monitor extraction, validation, and review activity." />
    <ErrorMessage error={dashboard.error || documents.error} />
    <DashboardStats data={dashboard.data} />
    <RecentDocuments items={documents.data?.items} />
  </MainLayout>;
}
