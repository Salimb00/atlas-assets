from datetime import date
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Category = Literal["Laptop", "Desktop", "Monitor", "Mobile", "Peripheral", "Network", "Other"]
Status = Literal["Available", "Assigned", "Maintenance", "Retired"]

class AssetInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    tag: str = Field(min_length=2, max_length=32, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9-]*$")
    name: str = Field(min_length=2, max_length=120)
    category: Category
    status: Status = "Available"
    assignee: str = Field(default="", max_length=100)
    location: str = Field(min_length=2, max_length=100)
    serial: str = Field(default="", max_length=100)
    purchase_date: date | None = None
    notes: str = Field(default="", max_length=1000)

    @field_validator("tag")
    @classmethod
    def normalize_tag(cls, value: str) -> str:
        return value.upper()

    @model_validator(mode="after")
    def check_assignment(self):
        if self.status == "Assigned" and not self.assignee:
            raise ValueError("An assigned asset must have an assignee.")
        if self.status != "Assigned" and self.assignee:
            raise ValueError("Only assigned assets can have an assignee.")
        return self

class Asset(AssetInput):
    id: int
    created_at: str
    updated_at: str

class Activity(BaseModel):
    id: int
    asset_id: int | None
    asset_tag: str
    asset_name: str
    action: Literal["Created", "Updated", "Deleted"]
    detail: str
    actor: str
    created_at: str


class LoginInput(BaseModel):
    username: str = Field(min_length=1,max_length=64)
    password: str = Field(min_length=1,max_length=256)

class User(BaseModel):
    username: str
    display_name: str
    role: Literal["admin", "viewer"]
