from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class JointInput(Body):
    station_id: int = Field(ge=1)
    low_tile: int = Field(ge=1)
    high_tile: int = Field(ge=1)


class SurveyInput(Body):
    face: Literal["front", "reverse"]
    seam_offset: float = Field(ge=0, le=10)
    observed_rise: float = Field(ge=0, le=12)
    bow_mm: float = Field(ge=0, le=4)
    shrink_pct: float = Field(ge=0, le=15)
    chamfer_deg: float = Field(ge=0, le=60)


class FillInput(Body):
    fill_mm: float = Field(ge=0, le=12)
    gauge_gap: float = Field(ge=0, le=10)
    material: Literal["clay-slip", "paper-shim"]
