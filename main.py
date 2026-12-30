from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field

app = FastAPI(title="MediCare Connect")

doctors = [
    {"id": 1, "name": "Dr. Test Sharma", "department": "Cardiology"},
    {"id": 2, "name": "Dr. Demo Verma", "department": "Orthopedic"},
]

patients = []


class Patient(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1)
    age: int = Field(ge=0, le=120)
    phone: str = Field(pattern=r"^[0-9]{10}$")


@app.get("/doctors")
def get_doctors():
    return doctors


@app.post("/patients", status_code=201)
def add_patient(patient: Patient):
    new_patient = {"id": len(patients) + 1, **patient.model_dump()}
    patients.append(new_patient)
    return new_patient


@app.get("/patients")
def get_patients():
    return patients