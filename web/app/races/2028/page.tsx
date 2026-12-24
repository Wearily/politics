import { StatewideRaces, statewideTitle } from "../../../components/StatewideRaces";

export const metadata = { title: statewideTitle("senate", 2028) };

export default function SenateRaces2028() {
  return <StatewideRaces office="senate" cycle={2028} />;
}
