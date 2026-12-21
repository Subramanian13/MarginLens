from dataclasses import dataclass

CATEGORIES = {
    "staff": "Staff costs",
    "contractors": "Contractor and subcontractor costs",
    "fuel": "Fuel",
    "maintenance": "Vehicle and equipment maintenance",
    "materials": "Materials and supplies",
    "utilities": "Energy and utilities",
    "premises": "Premises",
    "insurance": "Insurance",
    "other": "Other operating expenses",
}


@dataclass(frozen=True)
class Industry:
    activity: str
    population: int
    turnover_range: tuple[int, int]
    weights: dict[str, int]


INDUSTRIES = {
    "49410": Industry("Freight transport by road", 180, (350_000, 8_000_000),
                      dict(staff=34, fuel=23, maintenance=13, insurance=7, premises=7, other=16)),
    "49420": Industry("Removal services", 70, (180_000, 4_000_000),
                      dict(staff=43, fuel=13, maintenance=8, materials=8, premises=10, insurance=5, other=13)),
    "49320": Industry("Taxi operation", 50, (90_000, 2_000_000),
                      dict(staff=22, contractors=35, fuel=16, maintenance=10, insurance=9, other=8)),
    "41202": Industry("Construction of domestic buildings", 100, (500_000, 12_000_000),
                      dict(staff=19, contractors=30, materials=34, maintenance=4, insurance=4, other=9)),
    "43210": Industry("Electrical installation", 96, (200_000, 6_000_000),
                      dict(staff=38, contractors=16, materials=28, fuel=5, insurance=4, other=9)),
    "43991": Industry("Scaffold erection", 4, (300_000, 2_000_000),
                      dict(staff=38, contractors=12, maintenance=17, materials=13, utilities=3,
                           premises=6, insurance=5, other=6)),
}
