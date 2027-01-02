import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import URL, DateTime, ForeignKey, Index, create_engine, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from auth import require_role, router as auth_router

load_dotenv()
IST = timezone(timedelta(hours=5, minutes=30))
DOCTOR_IDS = {"9000000003": 1, "9000000004": 2}

engine = create_engine(URL.create(
    "postgresql+pg8000", username="postgres", password=os.getenv("DB_PASSWORD"),
    host="localhost", port=5432, database="medicare"))


class Base(DeclarativeBase):
    pass


class PatientRow(Base):
    __tablename__ = "patients"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    age: Mapped[int]
    phone: Mapped[str]


class AppointmentRow(Base):
    __tablename__ = "appointments"
    __table_args__ = (Index("uq_doctor_slot", "doctor_id", "start_time", unique=True,
                            postgresql_where=text("status = 'booked'")),)
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    doctor_id: Mapped[int]
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(default="booked")


class VisitRow(Base):
    __tablename__ = "visits"
    id: Mapped[int] = mapped_column(primary_key=True)
    appointment_id: Mapped[int] = mapped_column(ForeignKey("appointments.id"), unique=True)
    notes: Mapped[str]


class AuditRow(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_phone: Mapped[str]
    action: Mapped[str]
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


Base.metadata.create_all(engine)
app = FastAPI(title="MediCare Connect")
app.include_router(auth_router)


def audit(session, user, action):
    session.add(AuditRow(user_phone=user["sub"], action=action,
                         at=datetime.now(timezone.utc)))


def commit_or_409(session, message):
    try:
        session.commit()
    except DBAPIError as e:
        if "23505" in str(e.orig):
            raise HTTPException(409, message)
        raise


class Patient(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1)
    age: int = Field(ge=0, le=120)
    phone: str = Field(pattern=r"^[0-9]{10}$")


class Appointment(BaseModel):
    patient_id: int
    doctor_id: int = Field(ge=1, le=2)
    start_time: AwareDatetime


class Visit(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    appointment_id: int
    notes: str = Field(min_length=1, max_length=2000)


@app.get("/book")
def booking_page():
    return FileResponse(Path(__file__).parent / "booking.html")


@app.get("/doctors")
def get_doctors():
    return [{"id": 1, "name": "Dr. Test Sharma", "department": "Cardiology"},
            {"id": 2, "name": "Dr. Demo Verma", "department": "Orthopedic"}]


@app.post("/patients", status_code=201)
def add_patient(patient: Patient,
                user=Depends(require_role("patient", "receptionist", "admin"))):
    if user["role"] == "patient" and patient.phone != user["sub"]:
        raise HTTPException(403, "Sirf apna record bana sakte ho")
    with Session(engine) as session:
        row = session.scalars(select(PatientRow).where(
            PatientRow.phone == patient.phone, PatientRow.name == patient.name)).first()
        if row is None:
            row = PatientRow(**patient.model_dump())
            session.add(row)
            audit(session, user, "patient created")
            session.commit()
        return {"id": row.id, "name": row.name}


@app.get("/patients")
def get_patients(user=Depends(require_role("admin", "receptionist"))):
    with Session(engine) as session:
        rows = session.scalars(select(PatientRow)).all()
        result = [{"id": r.id, "name": r.name, "age": r.age, "phone": r.phone}
                  for r in rows]
        audit(session, user, "viewed patient list")
        session.commit()
        return result


@app.get("/patients/{patient_id}")
def get_patient(patient_id: int,
                user=Depends(require_role("patient", "doctor", "receptionist", "admin"))):
    with Session(engine) as session:
        patient = session.get(PatientRow, patient_id)
        if patient is None:
            raise HTTPException(404, "Patient nahi mila")
        if user["role"] == "patient" and patient.phone != user["sub"]:
            raise HTTPException(403, "Ye aapka record nahi hai")
        query = select(AppointmentRow).where(AppointmentRow.patient_id == patient.id)
        if user["role"] == "doctor":
            query = query.where(AppointmentRow.doctor_id == DOCTOR_IDS[user["sub"]])
        rows = session.scalars(query).all()
        if user["role"] == "doctor" and not rows:
            raise HTTPException(403, "Ye aapka patient nahi hai")

        items = []
        for a in rows:
            item = {"appointment_id": a.id, "doctor_id": a.doctor_id,
                    "time_ist": a.start_time.astimezone(IST).isoformat()}
            # Receptionist ko medical notes nahi dikhte
            if user["role"] != "receptionist":
                visit = session.scalars(select(VisitRow).where(
                    VisitRow.appointment_id == a.id)).first()
                item["notes"] = visit.notes if visit else None
            items.append(item)

        result = {"id": patient.id, "name": patient.name, "appointments": items}
        audit(session, user, f"viewed patient {patient.id}")
        session.commit()
        return result


@app.post("/appointments", status_code=201)
def book_appointment(data: Appointment,
                     user=Depends(require_role("patient", "receptionist", "admin"))):
    start = data.start_time.astimezone(timezone.utc)
    if start < datetime.now(timezone.utc):
        raise HTTPException(400, "Purana time book nahi ho sakta")
    if start.minute not in (0, 30) or start.second or start.microsecond:
        raise HTTPException(400, "Slot :00 ya :30 par hona chahiye")
    with Session(engine) as session:
        patient = session.get(PatientRow, data.patient_id)
        if patient is None:
            raise HTTPException(404, "Patient nahi mila")
        if user["role"] == "patient" and patient.phone != user["sub"]:
            raise HTTPException(403, "Sirf apne liye booking kar sakte ho")
        row = AppointmentRow(patient_id=data.patient_id,
                             doctor_id=data.doctor_id, start_time=start)
        session.add(row)
        audit(session, user, f"booked for patient {patient.id}")
        commit_or_409(session, "Ye slot pehle se book hai")
        return {"id": row.id, "doctor_id": row.doctor_id,
                "start_time_utc": start.isoformat()}


@app.post("/visits", status_code=201)
def add_visit(data: Visit, user=Depends(require_role("doctor"))):
    with Session(engine) as session:
        appt = session.get(AppointmentRow, data.appointment_id)
        if appt is None:
            raise HTTPException(404, "Appointment nahi mili")
        if appt.doctor_id != DOCTOR_IDS[user["sub"]]:
            raise HTTPException(403, "Ye aapki appointment nahi hai")
        row = VisitRow(**data.model_dump())
        session.add(row)
        audit(session, user, f"added notes for appointment {appt.id}")
        commit_or_409(session, "Notes pehle se likhe hain")
        return {"id": row.id}


@app.get("/audit-logs")
def get_audit_logs(user=Depends(require_role("admin"))):
    with Session(engine) as session:
        rows = session.scalars(select(AuditRow).order_by(AuditRow.id.desc()).limit(50))
        return [{"user": r.user_phone, "action": r.action,
                 "time_ist": r.at.astimezone(IST).isoformat()} for r in rows]
import extras
