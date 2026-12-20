import {
  Apple, Baby, Banknote, Bird, BookOpen, Bot, Building2, CalendarDays, ClipboardList, Coins, Container, Crosshair,
  Factory, Fence, FileText, Flag, FlaskConical, Footprints, Fuel, Gavel, Globe, GraduationCap, Handshake, Home,
  Hospital, IdCard, Landmark, Leaf, Lock, Map, MapPinned, MessageSquare, Mic, PenLine, PiggyBank, Pill, PlaneLanding,
  Receipt, Scale, School, Shield, Ship, ShoppingCart, Siren, Stethoscope, Sun, Timer, User, Users, Vote, Wrench, MapPin } from "lucide-react";
import type { LucideIcon } from "lucide-react";

// A small line drawing for each issue, in the page's ink, to make a page of
// them easier to scan. Chosen to show the subject, never a side of it.
const ICONS: Record<string, LucideIcon> = {
  econ_top_tax: Coins, econ_spending: Landmark, econ_regulation: ClipboardList, econ_trade: Ship, econ_labor: Wrench,
  health_coverage: Hospital, health_drug_prices: Pill, health_medicaid: Stethoscope,
  imm_enforcement: IdCard, imm_legal_levels: PlaneLanding, imm_status: FileText, imm_asylum: Fence,
  repro_legality: CalendarDays, repro_federal: Map, repro_access: FlaskConical,
  guns_purchase: Receipt, guns_weapons: Crosshair, guns_carry: Footprints, guns_redflag: Flag,
  energy_fossil: Fuel, energy_clean: Sun, energy_emissions: Factory,
  edu_choice: School, edu_federal: Apple, edu_college: GraduationCap, edu_curriculum: BookOpen,
  foreign_defense: Shield, foreign_engagement: Globe, foreign_ukraine: MapPinned, foreign_israel: Bird, foreign_china: Container,
  justice_policing: Siren, justice_sentencing: Timer, justice_drugs: Leaf, justice_death: Gavel,
  rights_trans: User, rights_discrimination: Handshake, rights_dei: Users,
  gov_voting: Vote, gov_money: Banknote, gov_executive: PenLine, gov_filibuster: Mic, gov_courts: Scale,
  tech_ai: Bot, tech_antitrust: Building2, tech_privacy: Lock, tech_speech: MessageSquare,
  safety_retirement: PiggyBank, safety_work: ShoppingCart, safety_family: Baby, safety_housing: Home,
};

export function IssueIcon({ axis }: { axis: string }) {
  const Icon = axis.startsWith("race_") ? MapPin : ICONS[axis];     // an issue of one race only
  return Icon ? <Icon className="icon" aria-hidden="true" size={18} strokeWidth={1.75} /> : null;
}
export const ICON_IDS = Object.keys(ICONS);
