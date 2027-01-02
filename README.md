# MediCare Connect
Hospital appointment aur telemedicine platform (demo). Sirf dummy data.

## Features
- Mock OTP login, roles: patient, doctor, receptionist, admin
- Appointment booking, database se double booking block
- Doctor visit notes, patient sirf apna record dekhe
- Prescription PDF, video consult link (Jitsi)
- Audit log

## Tech stack
HTML/CSS/JS, FastAPI, Pydantic, SQLAlchemy, PostgreSQL, pytest

## Architecture
```mermaid
flowchart LR
  A[Browser] --> B[FastAPI] --> C[SQLAlchemy] --> D[(PostgreSQL)]
```

## Setup
1. PostgreSQL mein `medicare` database banao
2. `py -3.14 -m venv venv`
3. `venv\Scripts\python -m pip install -r requirements.txt`
4. `.env` file mein `DB_PASSWORD` aur `JWT_SECRET` daalo
5. `venv\Scripts\python -m fastapi dev main.py`

Booking: http://127.0.0.1:8000/book
API docs: http://127.0.0.1:8000/docs

## Demo logins
Admin 9000000001, Receptionist 9000000002, Doctor 9000000003 / 9000000004.
Baaki number patient. OTP server terminal mein aata hai.

## Test report
`venv\Scripts\python -m pytest -v` : 4 passed (2 Jan 2027)
- Login ke bina patient list band
- Patient doosre ka record nahi khol sakta
- Double booking block, doosra doctor notes nahi likh sakta
- Prescription PDF aur video link

## Future scope
React + TypeScript frontend, live queue, email reminders, report upload,
doctor leave, mock payment, admin reports, Alembic, Docker, CI/CD, deployment.

## Limitations
Demo project hai. HTTPS aur field encryption nahi hai, doctors code mein fixed hain.
DPDP Act compliance ka koi claim nahi.