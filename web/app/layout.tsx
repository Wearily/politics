import type { Metadata, Viewport } from "next";
import { at } from "../lib/base";
import { MARK_QUIZ } from "../lib/store";
import "./globals.css";

export const metadata: Metadata = {
  title: "Politics",
  description: "See where you stand, issue by issue, and how candidates compare.",
};
export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body>
        <script dangerouslySetInnerHTML={{ __html: MARK_QUIZ }} />
        {/* Where the browser can, it starts on a page when the pointer rests on its link. */}
        <script type="speculationrules" dangerouslySetInnerHTML={{ __html: '{"prefetch":[{"where":{"href_matches":"/*"},"eagerness":"moderate"}]}' }} />
        {children}
        <footer className="sitefoot"><a href={at("/how/")}>How this works</a></footer>
      </body>
    </html>
  );
}
