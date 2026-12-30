from fastapi import FastAPI

app = FastAPI(title="MediCare Connect")

doctors = [
    {"id": 1, "name": "Dr. Test Sharma", "department": "Cardiology"},
    {"id": 2, "name": "Dr. Demo Verma", "department": "Orthopedic"},
]

@app.get("/doctors")
def get_doctors():
    return doctors