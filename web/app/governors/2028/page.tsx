import { StatewideRaces, statewideTitle } from "../../../components/StatewideRaces";

export const metadata = { title: statewideTitle("governor", 2028) };

export default function GovernorRaces2028() {
  return <StatewideRaces office="governor" cycle={2028} />;
}
