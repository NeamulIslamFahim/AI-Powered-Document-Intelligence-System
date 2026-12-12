import { MainLayout } from "@/components/layout/MainLayout";
import { PageHeader } from "@/components/common/PageHeader";
import { FileDropzone } from "@/components/upload/FileDropzone";

export function UploadPage() {
  return <MainLayout><PageHeader title="Upload documents" description="Upload PDFs, images, spreadsheets, and CSVs." /><FileDropzone /></MainLayout>;
}
