from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

# Bound path IDs to SQLite's positive signed integer range.
RecordID = Annotated[int, Field(gt=0, le=2**63 - 1)]

# Reserve the @ prefix for system-generated reversal entries.
SOURCE = r"^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,79}$"


class Client(BaseModel):
    # Allow only an opaque reference. Reject names and caller-supplied firm IDs.
    model_config = ConfigDict(extra="forbid")
    client_ref: str = Field(pattern=r"^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,99}$")


class Movement(BaseModel):
    # Require exact decimal strings or whole integers in JSON. Strict validation
    # prevents booleans and floats from becoming integer amounts.
    model_config = ConfigDict(extra="forbid", strict=True)
    source: str = Field(pattern=SOURCE)
    external_id: str
    client_ref: str
    transaction_type: str
    amount: str | int = Field(description="Exact decimal string or whole number")
    currency: str
    effective_date: str


class Reason(BaseModel):
    # Trim the reason before checking its length to reject whitespace-only explanations.
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    reason: str = Field(min_length=1, max_length=500)
