import { StatewideRaces, statewideTitle } from "../../components/StatewideRaces";

export const metadata = { title: statewideTitle("senate", 2026) };

export default function SenateRaces2026() {
  return <StatewideRaces office="senate" cycle={2026} />;
}
