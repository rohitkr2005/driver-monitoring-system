from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Admin, Vehicle
from backend.schemas import VehicleCreate, VehicleResponse, VehicleUpdate
from backend.security import get_current_admin

router = APIRouter(tags=["vehicles"])


def _create_vehicle_record(
    vehicle_no: str,
    dashcam_id: str,
    db: Session,
    driver_name: str | None = None,
    vehicle_model: str | None = None,
    vehicle_status: str = "active",
) -> Vehicle:
    clean_no = vehicle_no.strip().upper()
    clean_cam = dashcam_id.strip().upper()

    if db.query(Vehicle).filter(Vehicle.vehicle_no == clean_no).first():
        raise HTTPException(status_code=409, detail="Vehicle number is already registered.")
    if db.query(Vehicle).filter(Vehicle.dashcam_id == clean_cam).first():
        raise HTTPException(status_code=409, detail="Dashcam ID is already assigned to another vehicle.")

    vehicle = Vehicle(
        vehicle_no=clean_no,
        dashcam_id=clean_cam,
        driver_name=driver_name.strip() if driver_name and driver_name.strip() else None,
        vehicle_model=vehicle_model.strip() if vehicle_model and vehicle_model.strip() else None,
        status=vehicle_status,
    )
    db.add(vehicle)
    try:
        db.commit()
        db.refresh(vehicle)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Vehicle number or Dashcam ID already exists.")
    return vehicle


@router.get("/api/vehicles", response_model=list[VehicleResponse])
@router.get("/vehicles", response_model=list[VehicleResponse], include_in_schema=False)
def get_vehicles(
    db: Session = Depends(get_db),
    _: Admin = Depends(get_current_admin),
):
    return db.query(Vehicle).order_by(Vehicle.id.desc()).all()


@router.post("/api/vehicles", response_model=VehicleResponse, status_code=status.HTTP_201_CREATED)
@router.post("/vehicles", response_model=VehicleResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
def create_vehicle(
    payload: VehicleCreate,
    db: Session = Depends(get_db),
    _: Admin = Depends(get_current_admin),
):
    return _create_vehicle_record(
        vehicle_no=payload.vehicle_no,
        dashcam_id=payload.dashcam_id,
        driver_name=payload.driver_name,
        vehicle_model=payload.vehicle_model,
        vehicle_status=payload.status,
        db=db,
    )


@router.post("/add_vehicle", response_model=VehicleResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
def add_vehicle_legacy(
    payload: VehicleCreate | None = None,
    vehicle_no: str | None = Query(default=None),
    dashcam_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: Admin = Depends(get_current_admin),
):
    if payload is not None:
        return _create_vehicle_record(
            vehicle_no=payload.vehicle_no,
            dashcam_id=payload.dashcam_id,
            driver_name=payload.driver_name,
            vehicle_model=payload.vehicle_model,
            vehicle_status=payload.status,
            db=db,
        )
    if not vehicle_no or not dashcam_id:
        raise HTTPException(status_code=400, detail="vehicle_no and dashcam_id are required")
    return _create_vehicle_record(vehicle_no=vehicle_no, dashcam_id=dashcam_id, db=db)


@router.put("/api/vehicles/{vehicle_id}", response_model=VehicleResponse)
@router.put("/vehicles/{vehicle_id}", response_model=VehicleResponse, include_in_schema=False)
def update_vehicle(
    vehicle_id: int,
    payload: VehicleUpdate,
    db: Session = Depends(get_db),
    _: Admin = Depends(get_current_admin),
):
    vehicle = db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found.")

    if payload.vehicle_no is not None:
        vehicle.vehicle_no = payload.vehicle_no.strip().upper()
    if payload.dashcam_id is not None:
        vehicle.dashcam_id = payload.dashcam_id.strip().upper()
    if payload.driver_name is not None:
        vehicle.driver_name = payload.driver_name.strip() or None
    if payload.vehicle_model is not None:
        vehicle.vehicle_model = payload.vehicle_model.strip() or None
    if payload.status is not None:
        vehicle.status = payload.status

    try:
        db.commit()
        db.refresh(vehicle)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Vehicle number or Dashcam ID is already in use.")
    return vehicle


@router.delete("/api/vehicles/{vehicle_id}")
@router.delete("/vehicles/{vehicle_id}", include_in_schema=False)
def delete_vehicle(
    vehicle_id: int,
    db: Session = Depends(get_db),
    _: Admin = Depends(get_current_admin),
):
    vehicle = db.query(Vehicle).filter(Vehicle.id == vehicle_id).first()
    if not vehicle:
        raise HTTPException(status_code=404, detail="Vehicle not found.")
    db.delete(vehicle)
    db.commit()
    return {"message": "Vehicle deleted"}
