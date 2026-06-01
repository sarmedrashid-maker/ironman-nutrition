import os
import uuid
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.orm import Session
from typing import List
from database import get_db
from models import ProgressEntry, ProgressPhoto
from schemas import ProgressEntryCreate, ProgressEntryResponse

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "..", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

router = APIRouter(prefix="/progress", tags=["progress"])


@router.get("/", response_model=List[ProgressEntryResponse])
def list_progress(user_id: int = 1, limit: int = 52, db: Session = Depends(get_db)):
    """Return up to 52 weeks of progress entries, newest first."""
    entries = (
        db.query(ProgressEntry)
        .filter(ProgressEntry.user_id == user_id)
        .order_by(ProgressEntry.entry_date.desc())
        .limit(limit)
        .all()
    )
    return entries


@router.post("/", response_model=ProgressEntryResponse)
def add_progress(payload: ProgressEntryCreate, db: Session = Depends(get_db)):
    # If an entry for this date already exists, update it instead of duplicating
    existing = db.query(ProgressEntry).filter(
        ProgressEntry.user_id == payload.user_id,
        ProgressEntry.entry_date == payload.entry_date,
    ).first()

    if existing:
        if payload.weight_lbs is not None:
            existing.weight_lbs = payload.weight_lbs
        if payload.navel_circumference_inches is not None:
            existing.navel_circumference_inches = payload.navel_circumference_inches
        if payload.notes:
            existing.notes = payload.notes
        db.commit()
        db.refresh(existing)
        return existing

    entry = ProgressEntry(
        user_id=payload.user_id,
        entry_date=payload.entry_date,
        weight_lbs=payload.weight_lbs,
        navel_circumference_inches=payload.navel_circumference_inches,
        notes=payload.notes,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


@router.delete("/{entry_id}")
def delete_progress(entry_id: int, db: Session = Depends(get_db)):
    entry = db.query(ProgressEntry).filter(ProgressEntry.id == entry_id).first()
    if not entry:
        raise HTTPException(status_code=404, detail="Entry not found")
    db.delete(entry)
    db.commit()
    return {"ok": True}


@router.post("/photos/upload")
async def upload_photo(
    file: UploadFile = File(...),
    photo_date: date = Form(...),
    user_id: int = Form(1),
    db: Session = Depends(get_db),
):
    ext = os.path.splitext(file.filename or "")[1].lower() or ".jpg"
    if ext not in (".jpg", ".jpeg", ".png", ".heic", ".webp"):
        raise HTTPException(status_code=400, detail="Unsupported image format")
    filename = f"{user_id}_{photo_date}_{uuid.uuid4().hex[:8]}{ext}"
    path = os.path.join(UPLOAD_DIR, filename)
    contents = await file.read()
    with open(path, "wb") as f:
        f.write(contents)
    photo = ProgressPhoto(user_id=user_id, photo_date=photo_date, filename=filename)
    db.add(photo)
    db.commit()
    db.refresh(photo)
    return {"id": photo.id, "filename": filename, "photo_date": str(photo_date), "url": f"/uploads/{filename}"}


@router.get("/photos")
def list_photos(user_id: int = 1, db: Session = Depends(get_db)):
    photos = (
        db.query(ProgressPhoto)
        .filter(ProgressPhoto.user_id == user_id)
        .order_by(ProgressPhoto.photo_date.desc(), ProgressPhoto.created_at.desc())
        .all()
    )
    return [
        {"id": p.id, "filename": p.filename, "photo_date": str(p.photo_date), "url": f"/uploads/{p.filename}"}
        for p in photos
    ]


@router.delete("/photos/{photo_id}")
def delete_photo(photo_id: int, db: Session = Depends(get_db)):
    photo = db.query(ProgressPhoto).filter(ProgressPhoto.id == photo_id).first()
    if not photo:
        raise HTTPException(status_code=404, detail="Photo not found")
    path = os.path.join(UPLOAD_DIR, photo.filename)
    if os.path.exists(path):
        os.remove(path)
    db.delete(photo)
    db.commit()
    return {"ok": True}
