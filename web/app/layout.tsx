import type { Metadata, Viewport } from "next";
import { at } from "../lib/base";
import "./globals.css";

export const metadata: Metadata = {
  title: "Politics",
  description: "See where you stand, issue by issue, and how candidates compare.",
};
export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        {children}
        <footer className="sitefoot"><a href={at("/how/")}>How this works</a></footer>
      </body>
    </html>
  );
}
