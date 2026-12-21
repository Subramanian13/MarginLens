import type { Period } from "./api";

const pounds = new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP", maximumFractionDigits: 2 });
const wholePounds = new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP", maximumFractionDigits: 0 });
const percent = new Intl.NumberFormat("en-GB", { style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2 });
const signedPercent = new Intl.NumberFormat("en-GB", { style: "percent", signDisplay: "exceptZero", maximumFractionDigits: 2 });
const toleranceFormat = new Intl.NumberFormat("en-GB", { style: "percent", maximumFractionDigits: 2 });
const signedNumber = new Intl.NumberFormat("en-GB", { signDisplay: "exceptZero", minimumFractionDigits: 2, maximumFractionDigits: 2 });
const calendar = new Intl.DateTimeFormat("en-GB", { year: "numeric", month: "short", day: "numeric", timeZone: "UTC" });
type Value = string | number | null | undefined;

function format(value: Value, formatter: Intl.NumberFormat) {
  if (value == null || value === "" || !Number.isFinite(Number(value))) return "—";
  return formatter.format(Number(value));
}

export const money = (value: Value, whole = false) => format(value, whole ? wholePounds : pounds);
export const ratio = (value: Value) => format(value, percent);
export const relative = (value: Value) => format(value, signedPercent);
export const tolerance = (value: Value) => format(value, toleranceFormat);
/** These API values are ratios, not percentage-point values. */
export function points(value: Value) {
  if (value == null || value === "" || !Number.isFinite(Number(value))) return "—";
  return `${signedNumber.format(Number(value) * 100)} pp`;
}

export function date(value: string | null) {
  if (value === null) return "—";
  const parsed = new Date(`${value}T00:00:00Z`);
  return Number.isFinite(parsed.getTime()) ? calendar.format(parsed) : "—";
}

export function periodLabel(period: Period) {
  return `${date(period.period_start)} – ${date(period.period_end)}`;
}

export const categoryNames: Record<string, string> = {
  staff: "Staff costs",
  contractors: "Contractor and subcontractor costs",
  fuel: "Fuel",
  maintenance: "Vehicle and equipment maintenance",
  materials: "Materials and supplies",
  utilities: "Energy and utilities",
  premises: "Premises",
  insurance: "Insurance",
  other: "Other operating expenses",
};

export const shortCategories: Record<string, string> = {
  staff: "Staff", contractors: "Contractors", fuel: "Fuel", maintenance: "Maintenance",
  materials: "Materials", utilities: "Utilities", premises: "Premises", insurance: "Insurance", other: "Other",
};

export const limitations: Record<string, string> = {
  CUSTOMER_FINANCIALLY_INELIGIBLE: "The selected statement is ineligible for benchmarking.",
  CUSTOMER_SIC_UNSUPPORTED: "The business classification is unavailable for matching.",
  INSUFFICIENT_ELIGIBLE_PEERS: "Too few comparable businesses met the benchmark criteria.",
  EXPANDED_TURNOVER_TOLERANCE: "The expanded turnover range was used.",
  MEAN_SENSITIVITY_MODERATE: "The peer mean has moderate sensitivity to unusual observations.",
  MEAN_SENSITIVITY_HIGH: "The peer mean has high sensitivity to unusual observations.",
  MEDIAN_SENSITIVITY_EXCEEDS_TOLERANCE: "The peer median also exceeded the sensitivity threshold.",
  SENSITIVITY_DIAGNOSTIC_UNAVAILABLE: "The benchmark reliability check could not be completed.",
  CUSTOMER_PNL_UNAVAILABLE: "Detailed profit and loss data is unavailable for this period.",
  CUSTOMER_PNL_INCOMPARABLE: "The expense categories could not be matched to the benchmark.",
  COMPLETE_PNL_COHORT_INSUFFICIENT: "Too few comparable businesses had complete expense data.",
  PNL_REQUIRES_MEAN_BENCHMARK: "Expense attribution requires an eligible mean benchmark.",
  EXPENSE_SENSITIVITY_MODERATE: "One or more expense ratios have moderate sensitivity.",
  COMPLETE_PNL_COHORT_UNRELIABLE: "The expense comparison did not meet the reliability checks.",
  ATTRIBUTION_RECONCILIATION_FAILED: "The expense breakdown could not be reconciled.",
  SIMULATION_REQUIRES_VERIFIED_CUSTOMER_PNL: "A verified detailed P&L is required to run this simulation.",
  EXPENSE_AMOUNT_NOT_OBSERVED: "An observed expense amount is required for this category.",
  BENCHMARK_REFERENCE_REQUIRES_FULL_ATTRIBUTION: "This scenario requires full expense attribution.",
  EXPENSE_RATIO_NOT_ABOVE_PEER: "This expense ratio is already at or below the peer reference.",
};

export const reliabilityNames: Record<string, string> = {
  low_sensitivity: "Low sensitivity",
  moderate_sensitivity: "Moderate sensitivity",
  median_fallback: "Median used after sensitivity checks",
  customer_ineligible: "Statement ineligible",
  insufficient_peers: "Insufficient comparable peers",
  diagnostic_unavailable: "Reliability check unavailable",
  unstable: "Sensitivity threshold exceeded",
};
