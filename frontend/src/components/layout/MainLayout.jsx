"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Activity, Plus } from "lucide-react";
import { navigation } from "@/config/navigation";

export function MainLayout({ children }) {
  const pathname = usePathname();
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <Link className="brand" href="/dashboard"><Activity color="#78a3ff" /> AI-Powered Document Intelligence System</Link>
        <div className="nav-label">Workspace</div>
        <nav>{navigation.map(({ label, href, icon: Icon }) => (
          <Link className={`nav-link ${pathname === href ? "active" : ""}`} href={href} key={href}>
            <Icon size={17} /><span>{label}</span>
          </Link>
        ))}</nav>
      </aside>
      <div className="main-area">
        <header className="topbar">
          <span className="muted">Document intelligence workspace</span>
          <Link className="button" href="/upload"><Plus size={16} /> New upload</Link>
        </header>
        <main className="content">{children}</main>
      </div>
    </div>
  );
}
