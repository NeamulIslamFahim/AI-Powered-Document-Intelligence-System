import { MainLayout } from "@/components/layout/MainLayout";
import { PageHeader } from "@/components/common/PageHeader";
import { VerificationWorkspace } from "@/components/verification/VerificationWorkspace";

export function VerificationPage() {
  return <MainLayout><PageHeader title="Cross verification" description="Compare invoice records across multiple supported file formats." /><VerificationWorkspace /></MainLayout>;
}
