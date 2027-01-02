import random
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

import auth
from main import app

client = TestClient(app)


def login(phone):
    client.post("/auth/send-otp", json={"phone": phone})
    otp = auth.otps[phone][0]
    res = client.post("/auth/verify-otp", json={"phone": phone, "otp": otp})
    return {"Authorization": "Bearer " + res.json()["token"]}


def add_patient(phone):
    data = {"name": "Test " + phone, "age": 30, "phone": phone}
    return client.post("/patients", json=data, headers=login(phone)).json()["id"]


def test_login_zaroori_hai():
    assert client.get("/patients").status_code in (401, 403)


def test_patient_sirf_apna_record_dekhe():
    mine, other = add_patient("8000000001"), add_patient("8000000002")
    me = login("8000000001")
    assert client.get(f"/patients/{mine}", headers=me).status_code == 200
    assert client.get(f"/patients/{other}", headers=me).status_code == 403


def test_double_booking_aur_doctor_notes():
    patient_id = add_patient("8000000001")
    slot = datetime.now(timezone.utc) + timedelta(days=random.randint(30, 3000))
    data = {"patient_id": patient_id, "doctor_id": 1,
            "start_time": slot.replace(minute=0, second=0, microsecond=0).isoformat()}
    me = login("8000000001")
    first = client.post("/appointments", json=data, headers=me)
    assert first.status_code == 201
    assert client.post("/appointments", json=data, headers=me).status_code == 409

    visit = {"appointment_id": first.json()["id"], "notes": "Demo visit note"}
    other_doctor = login("9000000004")
    assert client.post("/visits", json=visit, headers=other_doctor).status_code == 403
    doctor = login("9000000003")
    assert client.post("/visits", json=visit, headers=doctor).status_code == 201