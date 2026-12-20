import Link from "next/link";
import { STATE_NAMES, legislatures } from "../../lib/data";
import { Chambers } from "../../components/Chambers";
import { TopBar } from "../../components/TopBar";

export const metadata = { title: "State legislatures · Politics" };

export default function Legislatures() {
  const all = legislatures();
  return (
    <main className="page">
      <TopBar />
      <Chambers current="legislatures" />
      <h1 className="h" style={{ marginTop: "1.25rem" }}>State legislatures</h1>
      <p className="summary">{all.length === 1 ? "One state so far." : `${all.length} states so far.`} Members, their votes and the bills they introduced.</p>
      <ul className="statelist">
        {all.map((item) => (
          <li key={item.state}>
            <Link href={`/legislature/${item.state.toLowerCase()}`}>
              <b>{STATE_NAMES[item.state]}</b>
              <span className="soft small">{item.members} members · {item.roll_calls.toLocaleString("en-US")} recorded votes</span>
            </Link>
          </li>
        ))}
      </ul>
    </main>
  );
}
