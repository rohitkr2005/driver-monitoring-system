from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Admin, ContactMessage
from backend.schemas import ContactCreate, ContactResponse, ContactStatusUpdate
from backend.security import get_current_admin

router = APIRouter(tags=["contact"])


@router.post("/api/contact", response_model=ContactResponse, status_code=status.HTTP_201_CREATED)
@router.post("/contact/submit", response_model=ContactResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
def submit_contact_message(payload: ContactCreate, db: Session = Depends(get_db)):
    if "@" not in payload.email or "." not in payload.email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")

    msg = ContactMessage(
        name=payload.name.strip(),
        email=payload.email.strip().lower(),
        subject=payload.subject.strip(),
        message=payload.message.strip(),
        status="new",
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg


@router.get("/api/contact", response_model=list[ContactResponse])
def list_contact_messages(
    db: Session = Depends(get_db),
    _: Admin = Depends(get_current_admin),
):
    return db.query(ContactMessage).order_by(ContactMessage.created_at.desc(), ContactMessage.id.desc()).all()


@router.patch("/api/contact/{message_id}", response_model=ContactResponse)
def update_contact_status(
    message_id: int,
    payload: ContactStatusUpdate,
    db: Session = Depends(get_db),
    _: Admin = Depends(get_current_admin),
):
    msg = db.query(ContactMessage).filter(ContactMessage.id == message_id).first()
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found.")
    msg.status = payload.status
    db.commit()
    db.refresh(msg)
    return msg


@router.delete("/api/contact/{message_id}")
def delete_contact_message(
    message_id: int,
    db: Session = Depends(get_db),
    _: Admin = Depends(get_current_admin),
):
    msg = db.query(ContactMessage).filter(ContactMessage.id == message_id).first()
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found.")
    db.delete(msg)
    db.commit()
    return {"message": "Message deleted"}
