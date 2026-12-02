from pydantic import BaseModel, ConfigDict, Field


class LotMergeInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    left_lot: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")
    right_lot: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")


class VersionRegisterInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    label: str = Field(min_length=2, max_length=48, pattern=r"^[A-Za-z0-9._-]+$")
    run_id: str = Field(min_length=1, max_length=64)


class ClaimOrderInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    shift_key: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")
    capacity: int = Field(ge=0, le=500)
