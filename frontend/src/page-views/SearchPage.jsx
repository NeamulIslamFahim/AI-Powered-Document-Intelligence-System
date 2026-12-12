import { MainLayout } from "@/components/layout/MainLayout";
import { PageHeader } from "@/components/common/PageHeader";
import { SearchWorkspace } from "@/components/search/SearchWorkspace";

export function SearchPage() {
  return <MainLayout><PageHeader title="Search documents" description="Search invoice metadata and extracted content." /><SearchWorkspace /></MainLayout>;
}
