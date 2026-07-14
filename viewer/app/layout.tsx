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
      <body>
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
