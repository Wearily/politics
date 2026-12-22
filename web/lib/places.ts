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
  // Not states: each sends a delegate to the House who cannot vote on the floor.
  DC: "District of Columbia", AS: "American Samoa", GU: "Guam", MP: "Northern Mariana Islands", VI: "U.S. Virgin Islands",
  PR: "Puerto Rico",
};
export const NON_VOTING = new Set(["DC", "AS", "GU", "MP", "VI", "PR"]);

const ordinal = (n: number) => `${n}${n % 100 >= 11 && n % 100 <= 13 ? "th" : ["th", "st", "nd", "rd"][n % 10] ?? "th"}`;
// "7th District", or "At-large" where the whole state is one seat.
export const districtName = (district: string) => (district === "00" ? "At-large" : `${ordinal(Number(district))} District`);
// A state legislature's district as people say it: "007" -> "7", "1st-suffolk" -> "1st Suffolk".
export const stateDistrict = (district: string) =>
  /^\d+-p\d$/.test(district) ? `${Number(district.split("-p")[0])}, Position ${district.split("-p")[1]}` :
  /^\d+[a-z]?$/.test(district) ? district.replace(/^0+(?=\d)/, "").toUpperCase() : district.split("-").map((word) => word.charAt(0).toUpperCase() + word.slice(1)).join(" ");
// The two chambers of a state legislature, as an office on a race.
export const STATE_CHAMBERS: Record<string, string> = { "state-senate": "State Senate", "state-house": "State House" };
// "State Senate", but Nebraska's one chamber is just the Legislature.
export const chamberName = (state: string, office: string) => (state === "NE" ? "Legislature" : STATE_CHAMBERS[office]);
// "Michigan Senate", "Michigan 7th District", "Wyoming At-large", "Michigan State Senate District 21".
export const seatName = (seat: { state: string; office?: string; district?: string | null }) =>
  seat.office && STATE_CHAMBERS[seat.office] ? `${STATE_NAMES[seat.state]} ${chamberName(seat.state, seat.office)}${seat.district ? ` District ${stateDistrict(seat.district)}` : ""}` :
  seat.office === "president" ? "President" : seat.office === "governor" ? `${STATE_NAMES[seat.state]} Governor` : seat.office === "house" && NON_VOTING.has(seat.state) ? `${STATE_NAMES[seat.state]} Delegate` : seat.office === "house" && seat.district ? `${STATE_NAMES[seat.state]} ${districtName(seat.district)}` : `${STATE_NAMES[seat.state]} Senate`;

// Who a photo comes from: Wikimedia Commons, or the site that shows it ("mgaleg.maryland.gov").
export const photoCredit = (photo: string) =>
  photo.includes("wikimedia.org") ? "Wikimedia Commons" : photo.replace(/^https?:\/\/(www\.)?/, "").split("/")[0];
// Why someone has no votes to show. Votes in Congress are on file from 2013; a
// state's are added one state at a time; a governor or a mayor casts none.
export const noVotes = (office: { title: string; to: number | null } | null) =>
  /^State (Senator|Representative)$/.test(office?.title ?? "") ? "Votes in the legislature not loaded yet"
  : !/^U\.S\. (Senator|Representative)$/.test(office?.title ?? "") ? "No voting record"
  : office!.to !== null && office!.to <= 2013 ? "No votes loaded (served before 2013)" : "No votes loaded";

// The name of a shape on a map, as a screen reader says it and a voice command
// asks for it: it has to hold the letters or number drawn on the shape.
// "Alaska: 1 district" -> "Alaska, AK: 1 district"; "Texas 7th District: …" -> "Texas District 7: …".
export const spoken = (label: string, short: string) =>
  /^\d+$/.test(short) ? label.replace(/(\d+)(st|nd|rd|th) District/, "District $1")
    : new RegExp(`\\b${short}\\b`).test(label) ? label : label.replace(/^[^:]+/, (place) => `${place}, ${short}`);
