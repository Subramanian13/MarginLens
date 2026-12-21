from decimal import Decimal
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Tolerance = Annotated[Decimal, Field(ge=0, le=1, allow_inf_nan=False)]
PercentagePoints = Annotated[Decimal, Field(ge=0, allow_inf_nan=False)]


class BenchmarkPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: str = Field(default="6.4.0", min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    preferred_turnover_tolerance: Tolerance = Decimal("0.25")
    expanded_turnover_tolerance: Tolerance = Decimal("0.50")
    # Three is a configuration floor, not a claim that three records are private.
    minimum_peers: int = Field(default=20, ge=3)
    iqr_multiplier: Decimal = Field(default=Decimal("1.5"), gt=0, allow_inf_nan=False)
    low_mean_sensitivity_pp: PercentagePoints = Decimal("1")
    moderate_mean_sensitivity_pp: PercentagePoints = Decimal("3")
    median_sensitivity_tolerance_pp: PercentagePoints = Decimal("1")

    @model_validator(mode="after")
    def validate_order(self) -> Self:
        if self.expanded_turnover_tolerance <= self.preferred_turnover_tolerance:
            raise ValueError("Expanded tolerance must exceed preferred tolerance")
        if self.moderate_mean_sensitivity_pp <= self.low_mean_sensitivity_pp:
            raise ValueError("Moderate mean sensitivity threshold must exceed the low threshold")
        return self
