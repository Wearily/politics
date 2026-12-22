import type { Metadata } from "next";
import { Compare } from "../../components/Compare";
import { TopBar } from "../../components/TopBar";

export const metadata: Metadata = { title: "Compare candidates · Politics" };

export default function ComparePage() {
  return (
    <main className="page wide">
      <TopBar />
      <Compare />
    </main>
  );
}
