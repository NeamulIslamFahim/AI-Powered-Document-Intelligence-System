import { MainLayout } from "@/components/layout/MainLayout";
import { PageHeader } from "@/components/common/PageHeader";

export function SettingsPage() {
  return <MainLayout><PageHeader title="Settings" description="Local workspace configuration." />
    <section className="panel"><h2>API connection</h2><p className="muted">Application settings are loaded from the root .env file when services start. Groq extracts invoices from PDF and image text; Tesseract OCR handles scanned pages and images. Excel and CSV invoice rows are parsed locally, with a local OCR parser fallback for recognizable PDF/image layouts when Groq is unavailable. Semantic search uses the free local FastEmbed model and PostgreSQL-stored vectors; it sends no embedding requests to an API.</p></section>
  </MainLayout>;
}
