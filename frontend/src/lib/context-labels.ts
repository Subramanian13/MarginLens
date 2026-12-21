import type { FactInput } from "./api";
import { date } from "./format";

export function sentenceCode(code: string) {
  const human = code.replaceAll("_", " ");
  return human.charAt(0).toUpperCase() + human.slice(1);
}

const fieldLabels: Record<string, string> = {
  premises_arrangement: "Business premises", vehicle_ownership: "Vehicle ownership",
  employment_model: "Employment arrangements", overtime_patterns: "Overtime pattern",
  driver_employment_model: "Driver employment model", fuel_procurement_model: "Fuel procurement",
};

export function fieldLabel(field: string) { return fieldLabels[field] ?? sentenceCode(field); }

export function factValue({ value, unit }: Pick<FactInput, "value" | "unit">) {
  if (Array.isArray(value)) return value.map(sentenceCode).join(", ");
  if (typeof value === "string") return sentenceCode(value);
  return value.toLocaleString("en-GB") + (unit === "percent" ? "%" : unit ? ` ${unit}` : "");
}

export function effectiveDates(fact: Pick<FactInput, "effective_from" | "effective_until">) {
  if (fact.effective_from === null) return "Effective date unknown";
  return fact.effective_until ? `${date(fact.effective_from)} – ${date(fact.effective_until)}` : `From ${date(fact.effective_from)}`;
}
