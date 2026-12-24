import { StatewideRaces, statewideTitle } from "../../components/StatewideRaces";

export const metadata = { title: statewideTitle("governor", 2026) };

export default function GovernorRaces2026() {
  return <StatewideRaces office="governor" cycle={2026} />;
}
