from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, Integer, String, Text
from backend.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Admin(Base):
    __tablename__ = "admins"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, index=True, nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=True)
    full_name = Column(String(120), nullable=True)
    password = Column(String(255), nullable=False)
    role = Column(String(32), default="admin", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=True)


class Vehicle(Base):
    __tablename__ = "vehicles"

    id = Column(Integer, primary_key=True, index=True)
    vehicle_no = Column(String(64), unique=True, index=True, nullable=False)
    dashcam_id = Column(String(64), unique=True, index=True, nullable=False)
    driver_name = Column(String(120), nullable=True)
    vehicle_model = Column(String(120), nullable=True)
    status = Column(String(32), default="active", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=True)


class Alert(Base):
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    vehicle_id = Column(String(64), index=True, nullable=False)
    alert_type = Column(String(64), index=True, nullable=False)
    severity = Column(String(32), default="warning", nullable=False)
    details = Column(String(500), nullable=True)
    acknowledged = Column(Boolean, default=False, nullable=False)
    acknowledged_at = Column(DateTime(timezone=True), nullable=True)
    timestamp = Column(DateTime(timezone=True), default=utc_now, index=True, nullable=False)


class ContactMessage(Base):
    __tablename__ = "contact_messages"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    email = Column(String(255), nullable=False)
    subject = Column(String(200), nullable=False)
    message = Column(Text, nullable=False)
    status = Column(String(32), default="new", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)


class KeepAlive(Base):
    __tablename__ = "keep_alive"

    id = Column(Integer, primary_key=True)
    last_ping_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    ping_count = Column(Integer, default=1, nullable=False)
