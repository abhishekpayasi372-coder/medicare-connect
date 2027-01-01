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

url = URL.create(
    "postgresql+pg8000",
    username="postgres",
    password=os.getenv("DB_PASSWORD"),
    host="localhost",
    port=5432,
    database="medicare",
)
engine = create_engine(url)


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
    __table_args__ = (
        Index("uq_doctor_slot", "doctor_id", "start_time", unique=True,
              postgresql_where=text("status = 'booked'")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    doctor_id: Mapped[int]
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(default="booked")


Base.metadata.create_all(engine)

app = FastAPI(title="MediCare Connect")
app.include_router(auth_router)


class Patient(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1)
    age: int = Field(ge=0, le=120)
    phone: str = Field(pattern=r"^[0-9]{10}$")


class Appointment(BaseModel):
    patient_id: int
    doctor_id: int = Field(ge=1, le=2)
    start_time: AwareDatetime


@app.get("/book")
def booking_page():
    return FileResponse(Path(__file__).parent / "booking.html")


@app.get("/doctors")
def get_doctors():
    return [
        {"id": 1, "name": "Dr. Test Sharma", "department": "Cardiology"},
        {"id": 2, "name": "Dr. Demo Verma", "department": "Orthopedic"},
    ]


@app.post("/patients", status_code=201)
def add_patient(patient: Patient):
    with Session(engine) as session:
        row = PatientRow(**patient.model_dump())
        session.add(row)
        session.commit()
        return {"id": row.id, **patient.model_dump()}


@app.get("/patients", dependencies=[Depends(require_role("admin", "receptionist"))])
def get_patients():
    with Session(engine) as session:
        rows = session.scalars(select(PatientRow)).all()
        return [
            {"id": r.id, "name": r.name, "age": r.age, "phone": r.phone}
            for r in rows
        ]


@app.get("/patients/{patient_id}")
def get_patient(
    patient_id: int,
    user=Depends(require_role("patient", "admin", "receptionist")),
):
    with Session(engine) as session:
        patient = session.get(PatientRow, patient_id)
        if patient is None:
            raise HTTPException(404, "Patient nahi mila")
        if user["role"] == "patient" and patient.phone != user["sub"]:
            raise HTTPException(403, "Ye aapka record nahi hai")

        rows = session.scalars(
            select(AppointmentRow).where(AppointmentRow.patient_id == patient.id)
        ).all()
        return {
            "id": patient.id,
            "name": patient.name,
            "appointments": [
                {"doctor_id": a.doctor_id,
                 "time_ist": a.start_time.astimezone(IST).isoformat()}
                for a in rows
            ],
        }


@app.post("/appointments", status_code=201)
def book_appointment(data: Appointment):
    start = data.start_time.astimezone(timezone.utc)

    if start < datetime.now(timezone.utc):
        raise HTTPException(400, "Purana time book nahi ho sakta")
    if start.minute not in (0, 30) or start.second or start.microsecond:
        raise HTTPException(400, "Slot :00 ya :30 par hona chahiye")

    with Session(engine) as session:
        if session.get(PatientRow, data.patient_id) is None:
            raise HTTPException(404, "Patient nahi mila")

        row = AppointmentRow(patient_id=data.patient_id,
                             doctor_id=data.doctor_id, start_time=start)
        session.add(row)
        try:
            session.commit()
        except DBAPIError as e:
            if "23505" in str(e.orig):
                raise HTTPException(409, "Ye slot pehle se book hai")
            raise

        return {"id": row.id, "doctor_id": row.doctor_id,
                "start_time_utc": start.isoformat()}