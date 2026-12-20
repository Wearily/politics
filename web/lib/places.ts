// Names of states and seats. No file reading here, so pages and the browser can both use it.
export const STATE_NAMES: Record<string, string> = {
  AL: "Alabama", AK: "Alaska", AZ: "Arizona", AR: "Arkansas", CA: "California", CO: "Colorado", CT: "Connecticut",
  DE: "Delaware", FL: "Florida", GA: "Georgia", HI: "Hawaii", ID: "Idaho", IL: "Illinois", IN: "Indiana", IA: "Iowa",
  KS: "Kansas", KY: "Kentucky", LA: "Louisiana", ME: "Maine", MD: "Maryland", MA: "Massachusetts", MI: "Michigan",
  MN: "Minnesota", MS: "Mississippi", MO: "Missouri", MT: "Montana", NE: "Nebraska", NV: "Nevada", NH: "New Hampshire",
  NJ: "New Jersey", NM: "New Mexico", NY: "New York", NC: "North Carolina", ND: "North Dakota", OH: "Ohio",
  OK: "Oklahoma", OR: "Oregon", PA: "Pennsylvania", RI: "Rhode Island", SC: "South Carolina", SD: "South Dakota",
  TN: "Tennessee", TX: "Texas", UT: "Utah", VT: "Vermont", VA: "Virginia", WA: "Washington", WV: "West Virginia",
  WI: "Wisconsin", WY: "Wyoming",
};

const ordinal = (n: number) => `${n}${n % 100 >= 11 && n % 100 <= 13 ? "th" : ["th", "st", "nd", "rd"][n % 10] ?? "th"}`;
// "7th District", or "At-large" where the whole state is one seat.
export const districtName = (district: string) => (district === "00" ? "At-large" : `${ordinal(Number(district))} District`);
// "Michigan Senate", "Michigan 7th District", "Wyoming At-large".
export const seatName = (seat: { state: string; office?: string; district?: string | null }) =>
  seat.office === "president" ? "President" : seat.office === "governor" ? `${STATE_NAMES[seat.state]} Governor` : seat.office === "house" && seat.district ? `${STATE_NAMES[seat.state]} ${districtName(seat.district)}` : `${STATE_NAMES[seat.state]} Senate`;
