"use client";

import { MainLayout } from "@/components/layout/MainLayout";
import { PageHeader } from "@/components/common/PageHeader";
import { ManualReviewWorkspace } from "@/components/review/ManualReviewWorkspace";

export function ReviewPage() {
  return <MainLayout><PageHeader title="Manual review" description="Correct invoice data and retain an audit record." /><ManualReviewWorkspace /></MainLayout>;
}
