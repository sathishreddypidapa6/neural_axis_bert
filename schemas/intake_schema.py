from pydantic import BaseModel, EmailStr, field_validator
from typing import Optional

class IntakePayload(BaseModel):
    client_name: str
    contact_email: EmailStr
    service_requested: str
    budget_estimate: float
    notes: Optional[str] = ""

    @field_validator("client_name")
    @classmethod
    def validate_name(cls, v):
        if not v or len(v.strip()) < 2:
            raise ValueError("client_name must be meaningful")
        return v.strip()

    @field_validator("service_requested")
    @classmethod
    def validate_service(cls, v):
        if not v or len(v.strip()) < 2:
            raise ValueError("service_requested is invalid")
        return v.strip()

    @field_validator("budget_estimate")
    @classmethod
    def validate_budget(cls, v):
        if v <= 0:
            raise ValueError("budget_estimate must be > 0")
        return v