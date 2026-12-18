// A small picture for each issue, to make a page of them easier to scan.
// Chosen to show the subject, never a side of it.
const ICONS: Record<string, string> = {
  econ_top_tax: "💰", econ_spending: "🏛️", econ_regulation: "📋", econ_trade: "🚢", econ_labor: "🛠️",
  health_coverage: "🏥", health_drug_prices: "💊", health_medicaid: "🩺",
  imm_enforcement: "🛂", imm_legal_levels: "🛬", imm_status: "📄", imm_asylum: "🚧",
  repro_legality: "🗓️", repro_federal: "🗺️", repro_access: "🧪",
  guns_purchase: "🧾", guns_weapons: "🎯", guns_carry: "🚶", guns_redflag: "🚩",
  energy_fossil: "🛢️", energy_clean: "☀️", energy_emissions: "🏭",
  edu_choice: "🏫", edu_federal: "🍎", edu_college: "🎓", edu_curriculum: "📚",
  foreign_defense: "🪖", foreign_engagement: "🌍", foreign_ukraine: "🇺🇦", foreign_israel: "🕊️", foreign_china: "🇨🇳",
  justice_policing: "🚓", justice_sentencing: "⛓️", justice_drugs: "🌿", justice_death: "⚖️",
  rights_trans: "⚧️", rights_discrimination: "🤝", rights_dei: "👥",
  gov_voting: "🗳️", gov_money: "💵", gov_executive: "🖋️", gov_filibuster: "🎙️", gov_courts: "🧑‍⚖️",
  tech_ai: "🤖", tech_antitrust: "🏢", tech_privacy: "🔒", tech_speech: "💬",
  safety_retirement: "👵", safety_work: "🛒", safety_family: "👶", safety_housing: "🏠",
};

export const icon = (axisId: string): string => ICONS[axisId] ?? "•";
