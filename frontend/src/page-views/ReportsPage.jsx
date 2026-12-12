"use client";

import { useQuery } from "@tanstack/react-query";
import { MainLayout } from "@/components/layout/MainLayout";
import { PageHeader } from "@/components/common/PageHeader";
import { DashboardStats } from "@/components/dashboard/DashboardStats";
import { documentService } from "@/services/documentService";
import { ErrorMessage } from "@/components/common/ErrorMessage";

export function ReportsPage() {
  const query = useQuery({ queryKey: ["dashboard"], queryFn: documentService.dashboard });
  return <MainLayout><PageHeader title="Reports & analytics" description="Current document-processing and validation totals." /><ErrorMessage error={query.error} /><DashboardStats data={query.data} /></MainLayout>;
}
