import {
  Activity, BadgeCheck, ChartColumn, Files, FileSearch, GitCompare, LayoutDashboard,
  Search, Settings, ShieldCheck, Upload, Workflow,
} from "lucide-react";

export const navigation = [
  { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
  { label: "Upload documents", href: "/upload", icon: Upload },
  { label: "All documents", href: "/documents", icon: Files },
  { label: "Processing queue", href: "/processing", icon: Workflow },
  { label: "Data extraction", href: "/extraction", icon: FileSearch },
  { label: "Data validation", href: "/validation", icon: ShieldCheck },
  { label: "Cross verification", href: "/verification", icon: GitCompare },
  { label: "Manual review", href: "/review", icon: BadgeCheck },
  { label: "Search documents", href: "/search", icon: Search },
  { label: "Reports & analytics", href: "/reports", icon: ChartColumn },
  { label: "Settings", href: "/settings", icon: Settings },
];
