import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "hearth — synthetic manipulation data",
  description:
    "Browse domain-randomized robot manipulation episodes: photorealistic, labeled, filterable by every randomization parameter.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      {/* suppressHydrationWarning: browser extensions (Grammarly, dark-mode
          tools, …) inject attributes into <body> before React hydrates and
          trigger the mismatch warning — suppress it on this one node only */}
      <body suppressHydrationWarning>
        <header className="site-header">
          <a href="/" className="brand">
            hearth<span className="brand-dot">.</span>
          </a>
          <nav>
            <a href="/browse">Episodes</a>
            <a href="/stats">Stats</a>
            <a href="/#dataset-card">Dataset card</a>
          </nav>
        </header>
        {children}
      </body>
    </html>
  );
}
