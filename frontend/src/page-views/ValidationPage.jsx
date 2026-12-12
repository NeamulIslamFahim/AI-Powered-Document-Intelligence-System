import { MainLayout } from "@/components/layout/MainLayout";
import { PageHeader } from "@/components/common/PageHeader";
import { ValidationWorkspace } from "@/components/validation/ValidationWorkspace";

export function ValidationPage() {
  return <MainLayout><PageHeader title="Data validation" description="Review deterministic financial validation results." /><ValidationWorkspace /></MainLayout>;
}
