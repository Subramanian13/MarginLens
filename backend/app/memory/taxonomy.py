from dataclasses import dataclass
from typing import Literal

Group = Literal["common", "transport", "construction"]
Kind = Literal["integer", "choice", "choices"]
MONTHS = (
    "january", "february", "march", "april", "may", "june", "july", "august",
    "september", "october", "november", "december",
)
TRANSPORT = frozenset({"49320", "49410", "49420"})
CONSTRUCTION = frozenset({"41202", "43210", "43991"})


@dataclass(frozen=True)
class FieldRule:
    group: Group
    kind: Kind
    choices: tuple[str, ...] = ()
    unit: str | None = None
    maximum: int | None = None


EMPLOYMENT = ("directly_employed", "partially_outsourced", "outsourced", "agency", "mixed")
OWNERSHIP = ("owned", "leased", "hired", "mixed")
DEMAND = ("stable", "seasonal", "variable")


FIELDS = {
    "employee_count": FieldRule("common", "integer", unit="people", maximum=100_000),
    "employment_model": FieldRule("common", "choice", EMPLOYMENT),
    "premises_arrangement": FieldRule("common", "choice", (*OWNERSHIP, "remote", "shared")),
    "seasonal_demand_patterns": FieldRule("common", "choice", DEMAND),
    "peak_trading_months": FieldRule("common", "choices", MONTHS),
    "recent_business_changes": FieldRule("common", "choices", (
        "hiring", "relocation", "new_contract", "contract_ended", "acquisition", "restructure", "expansion",
    )),
    "growth_status": FieldRule("common", "choice", ("stable", "growing", "expanding", "contracting")),
    "overtime_patterns": FieldRule("common", "choice", ("none", "occasional", "regular", "seasonal")),
    "overtime_months": FieldRule("common", "choices", MONTHS),
    "fleet_size": FieldRule("transport", "integer", unit="vehicles", maximum=100_000),
    "vehicle_ownership": FieldRule("transport", "choice", OWNERSHIP),
    "driver_employment_model": FieldRule("transport", "choice", EMPLOYMENT),
    "fuel_procurement_model": FieldRule("transport", "choice", ("spot", "fuel_card", "bulk", "contracted", "mixed")),
    "route_characteristics": FieldRule("transport", "choices", (
        "local", "regional", "long_distance", "international", "multi_drop", "fixed_routes", "ad_hoc",
    )),
    "vehicle_utilisation": FieldRule("transport", "integer", unit="percent", maximum=100),
    "driver_utilisation": FieldRule("transport", "integer", unit="percent", maximum=100),
    "maintenance_arrangements": FieldRule("transport", "choice", ("in_house", "outsourced", "mixed")),
    "seasonal_delivery_demand": FieldRule("transport", "choice", DEMAND),
    "project_types": FieldRule("construction", "choices", (
        "residential", "commercial", "renovation", "new_build", "infrastructure", "maintenance",
    )),
    "contract_arrangements": FieldRule("construction", "choice", (
        "fixed_price", "time_and_materials", "cost_plus", "framework", "mixed",
    )),
    "subcontractor_usage": FieldRule("construction", "choice", ("none", "occasional", "regular", "majority")),
    "equipment_ownership": FieldRule("construction", "choice", OWNERSHIP),
    "materials_procurement": FieldRule("construction", "choice", ("direct", "merchant", "client_supplied", "contracted", "mixed")),
    "project_utilisation": FieldRule("construction", "integer", unit="percent", maximum=100),
    "seasonal_workload": FieldRule("construction", "choice", DEMAND),
}


def applicable_fields(sic: str) -> dict[str, FieldRule]:
    group = "transport" if sic in TRANSPORT else "construction" if sic in CONSTRUCTION else "common"
    return {key: rule for key, rule in FIELDS.items() if rule.group in ("common", group)}


def canonical_value(sic: str, key: str, value: int | str | list[str], unit: str | None) -> dict:
    rule = applicable_fields(sic).get(key)
    if rule is None:
        raise ValueError("field_not_applicable")
    if value == "unknown":
        if unit is not None:
            raise ValueError("unknown_value_unit")
    else:
        if unit != rule.unit:
            raise ValueError("invalid_unit")
        if rule.kind == "integer" and (type(value) is not int or not 0 <= value <= rule.maximum):
            raise ValueError("invalid_integer")
        if rule.kind == "choice" and (not isinstance(value, str) or value not in rule.choices):
            raise ValueError("invalid_choice")
        if rule.kind == "choices":
            if (not isinstance(value, list) or not 1 <= len(value) <= 12
                or len(set(value)) != len(value) or any(item not in rule.choices for item in value)):
                raise ValueError("invalid_choices")
            value = [item for item in rule.choices if item in value]
    return {"value": value, "type": rule.kind, "unit": unit}
