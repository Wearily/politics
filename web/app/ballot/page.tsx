import type { Metadata } from "next";
import { Ballot } from "../../components/Ballot";
import { TopBar } from "../../components/TopBar";

export const metadata: Metadata = { title: "My ballot · Politics" };

export default function BallotPage() {
  return (
    <main className="page wide">
      <TopBar />
      <h1 className="h">My ballot</h1>
      <Ballot />
    </main>
  );
}
