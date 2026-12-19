from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class SignupRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    password: str = Field(..., min_length=6, max_length=128)
    email: Optional[str] = Field(default=None, max_length=255)
    full_name: Optional[str] = Field(default=None, max_length=120)


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: Optional[str] = None
    full_name: Optional[str] = None
    role: str = "admin"
    created_at: Optional[datetime] = None


class AuthResponse(BaseModel):
    message: str
    token: str
    user: UserResponse


class VehicleCreate(BaseModel):
    vehicle_no: str = Field(..., min_length=2, max_length=64)
    dashcam_id: str = Field(..., min_length=2, max_length=64)
    driver_name: Optional[str] = Field(default=None, max_length=120)
    vehicle_model: Optional[str] = Field(default=None, max_length=120)
    status: str = Field(default="active", pattern="^(active|maintenance|offline)$")


class VehicleUpdate(BaseModel):
    vehicle_no: Optional[str] = Field(default=None, min_length=2, max_length=64)
    dashcam_id: Optional[str] = Field(default=None, min_length=2, max_length=64)
    driver_name: Optional[str] = Field(default=None, max_length=120)
    vehicle_model: Optional[str] = Field(default=None, max_length=120)
    status: Optional[str] = Field(default=None, pattern="^(active|maintenance|offline)$")


class VehicleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    vehicle_no: str
    dashcam_id: str
    driver_name: Optional[str] = None
    vehicle_model: Optional[str] = None
    status: str = "active"
    created_at: Optional[datetime] = None


class AlertCreate(BaseModel):
    vehicle_id: str = Field(..., min_length=1, max_length=64)
    alert_type: str = Field(..., min_length=1, max_length=64)
    severity: Optional[str] = Field(default=None, pattern="^(info|warning|critical)$")
    details: Optional[str] = Field(default=None, max_length=500)


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    vehicle_id: str
    alert_type: str
    severity: str = "warning"
    details: Optional[str] = None
    acknowledged: bool = False
    acknowledged_at: Optional[datetime] = None
    timestamp: datetime


class ContactCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=255)
    subject: str = Field(..., min_length=3, max_length=200)
    message: str = Field(..., min_length=10, max_length=4000)


class ContactStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(new|read|resolved)$")


class ContactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    subject: str
    message: str
    status: str
    created_at: datetime
