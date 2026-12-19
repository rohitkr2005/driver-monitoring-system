from collections import Counter
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Admin, Alert, ContactMessage, Vehicle
from backend.schemas import AlertCreate, AlertResponse
from backend.security import get_current_admin, verify_ingest_access

router = APIRouter(tags=["alerts"])

SEVERITY_BY_TYPE = {
    "DROWSINESS": "critical",
    "PHONE": "critical",
    "PHONE_USAGE": "critical",
    "DISTRACTION": "critical",
    "YAWNING": "warning",
    "HEAD_TILT": "warning",
    "EYES_NOT_VISIBLE": "info",
    "SYSTEM_TEST": "info",
}


def _resolve_severity(alert_type: str, explicit: str | None) -> str:
    if explicit:
        return explicit
    return SEVERITY_BY_TYPE.get(alert_type.upper(), "warning")


@router.post("/api/alert", response_model=AlertResponse, status_code=status.HTTP_201_CREATED)
@router.post("/alert", response_model=AlertResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
def receive_alert(
    payload: AlertCreate | None = None,
    vehicle_id: str | None = Query(default=None),
    alert_type: str | None = Query(default=None),
    details: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: None = Depends(verify_ingest_access),
):
    """Ingest a driver alert from the AI camera module or dashboard simulator."""
    if payload is not None:
        v_id = payload.vehicle_id.strip().upper()
        a_type = payload.alert_type.strip().upper()
        severity = _resolve_severity(a_type, payload.severity)
        clean_details = payload.details.strip() if payload.details else None
    else:
        if not vehicle_id or not alert_type:
            raise HTTPException(status_code=400, detail="vehicle_id and alert_type are required.")
        v_id = vehicle_id.strip().upper()
        a_type = alert_type.strip().upper()
        severity = _resolve_severity(a_type, None)
        clean_details = details.strip() if details else None

    alert = Alert(
        vehicle_id=v_id,
        alert_type=a_type,
        severity=severity,
        details=clean_details,
        acknowledged=False,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


@router.get("/api/alerts", response_model=list[AlertResponse])
@router.get("/alerts", response_model=list[AlertResponse], include_in_schema=False)
def get_alerts(
    limit: int = Query(default=200, ge=1, le=1000),
    vehicle_id: str | None = Query(default=None),
    alert_type: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    acknowledged: bool | None = Query(default=None),
    db: Session = Depends(get_db),
    _: Admin = Depends(get_current_admin),
):
    query = db.query(Alert)
    if vehicle_id:
        query = query.filter(Alert.vehicle_id == vehicle_id.strip().upper())
    if alert_type:
        query = query.filter(Alert.alert_type == alert_type.strip().upper())
    if severity:
        query = query.filter(Alert.severity == severity.strip().lower())
    if acknowledged is not None:
        query = query.filter(Alert.acknowledged == acknowledged)
    return query.order_by(Alert.timestamp.desc(), Alert.id.desc()).limit(limit).all()


@router.patch("/api/alerts/{alert_id}/acknowledge", response_model=AlertResponse)
@router.patch("/alerts/{alert_id}/acknowledge", response_model=AlertResponse, include_in_schema=False)
def acknowledge_alert(
    alert_id: int,
    db: Session = Depends(get_db),
    _: Admin = Depends(get_current_admin),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    alert.acknowledged = True
    alert.acknowledged_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)
    return alert


@router.delete("/api/alerts/{alert_id}")
@router.delete("/alerts/{alert_id}", include_in_schema=False)
def delete_alert(
    alert_id: int,
    db: Session = Depends(get_db),
    _: Admin = Depends(get_current_admin),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    db.delete(alert)
    db.commit()
    return {"message": "Alert deleted"}


@router.get("/api/stats")
@router.get("/stats", include_in_schema=False)
def get_stats(
    db: Session = Depends(get_db),
    _: Admin = Depends(get_current_admin),
):
    vehicles = db.query(Vehicle).all()
    alerts = db.query(Alert).order_by(Alert.timestamp.desc(), Alert.id.desc()).all()
    new_messages = db.query(ContactMessage).filter(ContactMessage.status == "new").count()

    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    def _to_utc(dt: datetime | None) -> datetime:
        if dt is None:
            return now
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

    by_type = Counter(a.alert_type for a in alerts)
    by_severity = Counter(a.severity or "warning" for a in alerts)
    alerts_today = sum(1 for a in alerts if _to_utc(a.timestamp) >= today_start)
    unacknowledged = sum(1 for a in alerts if not a.acknowledged)

    daily_trend = []
    for days_ago in range(6, -1, -1):
        day = (today_start - timedelta(days=days_ago)).date()
        count = sum(1 for a in alerts if _to_utc(a.timestamp).date() == day)
        daily_trend.append({"date": day.strftime("%b %d"), "count": count})

    recent_alerts = [
        AlertResponse.model_validate(a).model_dump(mode="json")
        for a in alerts[:6]
    ]

    return {
        "total_vehicles": len(vehicles),
        "active_vehicles": sum(1 for v in vehicles if (v.status or "active") == "active"),
        "total_alerts": len(alerts),
        "alerts_today": alerts_today,
        "unacknowledged_alerts": unacknowledged,
        "critical_alerts": by_severity.get("critical", 0),
        "new_messages": new_messages,
        "by_type": [{"name": k, "value": v} for k, v in by_type.most_common()],
        "by_severity": dict(by_severity),
        "daily_trend": daily_trend,
        "recent_alerts": recent_alerts,
    }
