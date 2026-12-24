import {
  Apple, Baby, Banknote, Bird, BookOpen, Bot, Building2, CalendarDays, ClipboardList, Coins, Container, Crosshair,
  Factory, Fence, FileText, Flag, FlaskConical, Footprints, Fuel, Gavel, Globe, GraduationCap, Handshake, Home,
  Hospital, IdCard, Landmark, Leaf, Lock, Map, MapPinned, MessageSquare, Mic, PenLine, PiggyBank, Pill, PlaneLanding,
  Receipt, Scale, School, Shield, Ship, ShoppingCart, Siren, Stethoscope, Sun, Target, Timer, User, Users, Vote, Wrench, MapPin,
  Accessibility, AppWindow, Atom, Backpack, BadgeCheck, Bed, Bitcoin, Blocks, Brain, BrickWall, Briefcase, BriefcaseBusiness, Building, Calculator, Car, ChartLine, Church, ClipboardPlus, CloudLightning, Cog, CreditCard, Droplets, Feather, Gem, HandCoins, HeartHandshake, HeartPulse, Hourglass, Key, KeyRound, LifeBuoy, ListChecks, Medal, Mountain, Package, PawPrint, Presentation, Ruler, Server, Shapes, ShieldAlert, Smartphone, Stamp, Star, Store, Swords, Syringe, ToyBrick, TrainFront, TrendingUp, TriangleAlert, Trophy, Utensils, Wallet, Wheat, Wifi, Wind,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

// A small line drawing for each issue, in the page's ink, to make a page of
// them easier to scan. Chosen to show the subject, never a side of it.
const ICONS: Record<string, LucideIcon> = {
  econ_top_tax: Coins, econ_spending: Landmark, econ_regulation: ClipboardList, econ_trade: Ship, econ_labor: Wrench,
  health_coverage: Hospital, health_drug_prices: Pill, health_medicaid: Stethoscope,
  imm_enforcement: IdCard, imm_legal_levels: PlaneLanding, imm_status: FileText, imm_asylum: Fence,
  repro_legality: CalendarDays, repro_federal: Map, repro_access: FlaskConical,
  guns_purchase: Crosshair, guns_weapons: Target, guns_carry: Footprints, guns_redflag: Flag,
  energy_fossil: Fuel, energy_clean: Sun, energy_emissions: Factory,
  edu_choice: School, edu_federal: Apple, edu_college: GraduationCap, edu_curriculum: BookOpen,
  foreign_defense: Shield, foreign_engagement: Globe, foreign_ukraine: MapPinned, foreign_israel: Bird, foreign_china: Container,
  justice_policing: Siren, justice_sentencing: Timer, justice_drugs: Leaf, justice_death: Gavel,
  rights_trans: User, rights_discrimination: Handshake, rights_dei: Users,
  gov_voting: Vote, gov_money: Banknote, gov_executive: PenLine, gov_filibuster: Mic, gov_courts: Scale,
  tech_ai: Bot, tech_antitrust: Building2, tech_privacy: Lock, tech_speech: MessageSquare,
  safety_retirement: PiggyBank, safety_work: ShoppingCart, safety_family: Baby, safety_housing: Home,
  econ_tips: HandCoins, econ_debt: TrendingUp, econ_banks: CreditCard, econ_crypto: Bitcoin, econ_industry: Cog, econ_state_tax: Calculator,
  health_aca: HeartPulse, health_vaccines: Syringe, health_mental: Brain, health_bills: Receipt,
  imm_border: BrickWall, imm_cities: BadgeCheck, imm_workers: Briefcase, imm_benefits: HeartHandshake, imm_refugees: LifeBuoy,
  repro_funding: Wallet, guns_industry: Store, guns_schools: Backpack,
  energy_nuclear: Atom, energy_permits: Stamp, energy_cars: Car, energy_pollution: Wind,
  edu_teachers: Presentation, edu_preschool: Blocks, edu_meals: Utensils,
  foreign_iran: MapPinned, foreign_war: Swords, foreign_aid: Package, foreign_taiwan: MapPinned,
  justice_bail: KeyRound, justice_fentanyl: TriangleAlert, justice_troops: ShieldAlert,
  rights_sports: Trophy, rights_marriage: Gem, rights_religion: Church, rights_workplace: BriefcaseBusiness, rights_tribes: Feather,
  gov_districts: Shapes, gov_stocks: ChartLine, gov_terms: Hourglass, gov_workers: IdCard, gov_agencies: Building, gov_statehood: Star, gov_electoral: ListChecks,
  tech_kids: Smartphone, tech_datacenters: Server, tech_foreign_apps: AppWindow,
  safety_medicare: ClipboardPlus, safety_childcare: ToyBrick, safety_disability: Accessibility,
  housing_zoning: Ruler, housing_rent: Key, housing_homeless: Bed, housing_investors: Building2,
  infra_transit: TrainFront, infra_internet: Wifi, infra_disasters: CloudLightning,
  land_farms: Wheat, land_public: Mountain, land_wildlife: PawPrint, land_water: Droplets,
  vets_care: Stethoscope, vets_benefits: Medal, vets_social: Users,
};

export function IssueIcon({ axis }: { axis: string }) {
  const Icon = axis.startsWith("race_") ? MapPin : ICONS[axis];     // an issue of one race only
  return Icon ? <Icon className="icon" aria-hidden="true" size={18} strokeWidth={1.75} /> : null;
}
export const ICON_IDS = Object.keys(ICONS);
