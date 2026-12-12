"use client";

import { useParams } from "next/navigation";
import { DocumentDetailsPage } from "@/page-views/DocumentDetailsPage";

export default function DocumentRoute() {
  const params = useParams();
  return <DocumentDetailsPage id={params?.id || ""} />;
}
