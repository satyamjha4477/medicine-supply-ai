"""Request bodies accepted by the API."""
from pydantic import BaseModel, ConfigDict, Field


class Decision(BaseModel):
    """A person approving or rejecting one proposed transfer."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    medicine_id: int = Field(gt=0)
    from_id: int = Field(gt=0)
    to_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    decided_by: str = Field(min_length=2, max_length=60)
