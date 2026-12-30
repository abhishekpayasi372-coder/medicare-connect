import os

from dotenv import load_dotenv
from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import URL, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

load_dotenv()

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


Base.metadata.create_all(engine)  # table na ho to bana do

app = FastAPI(title="MediCare Connect")

doctors = [
    {"id": 1, "name": "Dr. Test Sharma", "department": "Cardiology"},
    {"id": 2, "name": "Dr. Demo Verma", "department": "Orthopedic"},
]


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
    with Session(engine) as session:
        row = PatientRow(**patient.model_dump())
        session.add(row)
        session.commit()
        return {"id": row.id, **patient.model_dump()}


@app.get("/patients")
def get_patients():
    with Session(engine) as session:
        rows = session.scalars(select(PatientRow)).all()
        return [
            {"id": r.id, "name": r.name, "age": r.age, "phone": r.phone}
            for r in rows
        ]