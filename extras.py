import hashlib
import hmac

from fastapi import Depends, HTTPException, Response
from fpdf import FPDF
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from auth import SECRET, require_role
from main import (DOCTOR_IDS, IST, AppointmentRow, Base, PatientRow, VisitRow,
                  app, audit, commit_or_409, engine, get_doctors)


class PrescriptionRow(Base):
    __tablename__ = "prescriptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    visit_id: Mapped[int] = mapped_column(ForeignKey("visits.id"), unique=True)
    medicines: Mapped[str]


Base.metadata.create_all(engine)


class Prescription(BaseModel):
    medicines: list[str] = Field(min_length=1)


def check_access(session, appt, user):
    if user["role"] == "doctor" and appt.doctor_id != DOCTOR_IDS[user["sub"]]:
        raise HTTPException(403, "Ye aapki appointment nahi hai")
    patient = session.get(PatientRow, appt.patient_id)
    if user["role"] == "patient" and patient.phone != user["sub"]:
        raise HTTPException(403, "Ye aapka record nahi hai")
    return patient


@app.post("/visits/{visit_id}/prescription", status_code=201)
def add_prescription(visit_id: int, data: Prescription,
                     user=Depends(require_role("doctor"))):
    with Session(engine) as session:
        visit = session.get(VisitRow, visit_id)
        if visit is None:
            raise HTTPException(404, "Visit nahi mili")
        check_access(session, session.get(AppointmentRow, visit.appointment_id), user)
        session.add(PrescriptionRow(visit_id=visit_id,
                                    medicines="\n".join(data.medicines)))
        audit(session, user, f"prescription for visit {visit_id}")
        commit_or_409(session, "Prescription pehle se bani hai")
        return {"message": "Prescription save ho gayi"}


@app.get("/visits/{visit_id}/prescription")
def download_prescription(visit_id: int,
                          user=Depends(require_role("patient", "doctor"))):
    with Session(engine) as session:
        visit = session.get(VisitRow, visit_id)
        row = session.scalars(select(PrescriptionRow).where(
            PrescriptionRow.visit_id == visit_id)).first()
        if visit is None or row is None:
            raise HTTPException(404, "Prescription nahi mili")
        appt = session.get(AppointmentRow, visit.appointment_id)
        patient = check_access(session, appt, user)
        doctor = get_doctors()[appt.doctor_id - 1]
        lines = ["MediCare Connect - Prescription (Demo)",
                 f"Doctor: {doctor['name']} ({doctor['department']})",
                 f"Patient: {patient.name}, Age: {patient.age}",
                 f"Visit: {appt.start_time.astimezone(IST):%d-%m-%Y %H:%M} IST",
                 "", "Medicines:", *row.medicines.split("\n")]
        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Helvetica", size=12)
        for line in lines:
            safe = line.encode("latin-1", "replace").decode("latin-1")
            pdf.multi_cell(0, 8, safe, new_x="LMARGIN", new_y="NEXT")
        audit(session, user, f"downloaded prescription {row.id}")
        session.commit()
        return Response(bytes(pdf.output()), media_type="application/pdf")


@app.get("/appointments/{appointment_id}/video-link")
def video_link(appointment_id: int,
               user=Depends(require_role("patient", "doctor"))):
    with Session(engine) as session:
        appt = session.get(AppointmentRow, appointment_id)
        if appt is None:
            raise HTTPException(404, "Appointment nahi mili")
        check_access(session, appt, user)
        code = hmac.new(SECRET.encode(), str(appt.id).encode(), hashlib.sha256)
        return {"link": "https://meet.jit.si/medicare-" + code.hexdigest()[:16]}