import "./globals.css";
import { Providers } from "./providers";

export const metadata = {
  title: "AI-Powered Document Intelligence System",
  description: "Document extraction and financial validation workspace",
};

export default function RootLayout({ children }) {
  return <html lang="en" suppressHydrationWarning><body><Providers>{children}</Providers></body></html>;
}
