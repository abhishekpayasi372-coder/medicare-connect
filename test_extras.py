from test_app import add_patient, client, login


def test_prescription_aur_video_link():
    patient_id = add_patient("8000000001")
    me, doctor = login("8000000001"), login("9000000003")
    for day in range(1, 29):
        res = client.post("/appointments", headers=me, json={
            "patient_id": patient_id, "doctor_id": 1,
            "start_time": f"2036-02-{day:02d}T10:00:00+05:30"})
        if res.status_code == 201:
            break
    appt = res.json()["id"]
    visit = client.post("/visits", headers=doctor, json={
        "appointment_id": appt, "notes": "Demo note"}).json()["id"]
    url = f"/visits/{visit}/prescription"
    res = client.post(url, headers=doctor, json={"medicines": ["Demo Tablet - 1 daily"]})
    assert res.status_code == 201
    pdf = client.get(url, headers=me)
    assert pdf.status_code == 200
    open("demo_prescription.pdf", "wb").write(pdf.content)
    link = client.get(f"/appointments/{appt}/video-link", headers=me).json()["link"]
    assert "meet.jit.si" in link
