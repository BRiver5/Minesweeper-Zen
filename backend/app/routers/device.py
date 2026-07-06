from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Device
from ..schemas import DeviceRegisterRequest, DeviceResponse

router = APIRouter(prefix="/device", tags=["device"])


@router.post("/register", response_model=DeviceResponse)
def register_device(payload: DeviceRegisterRequest, db: Session = Depends(get_db)) -> Device:
    device = db.scalar(select(Device).where(Device.device_uuid == payload.device_uuid))
    if device is None:
        device = Device(device_uuid=payload.device_uuid)
        db.add(device)
        db.commit()
        db.refresh(device)
    return device
