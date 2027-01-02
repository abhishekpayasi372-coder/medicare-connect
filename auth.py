import os
import secrets
import time

import jwt
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

load_dotenv()
SECRET = os.environ["JWT_SECRET"]

# Dummy staff numbers. Baaki sab patient
STAFF = {"9000000001": "admin", "9000000002": "receptionist",
         "9000000003": "doctor", "9000000004": "doctor"}
otps = {}
router = APIRouter()


class Phone(BaseModel):
    phone: str = Field(pattern=r"^[0-9]{10}$")


class Verify(Phone):
    otp: str


@router.post("/auth/send-otp")
def send_otp(data: Phone):
    code = f"{secrets.randbelow(1000000):06d}"
    otps[data.phone] = [code, time.time() + 300, 0]  # OTP, expiry, galat tries
    print("MOCK OTP:", code)
    return {"message": "OTP terminal mein dekho"}


@router.post("/auth/verify-otp")
def verify_otp(data: Verify):
    item = otps.get(data.phone)
    if not item or time.time() > item[1] or item[2] >= 3:
        raise HTTPException(401, "Naya OTP mangao")
    if data.otp != item[0]:
        item[2] += 1
        raise HTTPException(401, "Galat OTP")
    del otps[data.phone]
    role = STAFF.get(data.phone, "patient")
    token = jwt.encode(
        {"sub": data.phone, "role": role, "exp": int(time.time()) + 3600},
        SECRET, algorithm="HS256")
    return {"token": token, "role": role}


def require_role(*roles):
    def check(cred: HTTPAuthorizationCredentials = Depends(HTTPBearer())):
        try:
            user = jwt.decode(cred.credentials, SECRET, algorithms=["HS256"])
        except jwt.InvalidTokenError:
            raise HTTPException(401, "Dobara login karo")
        if user["role"] not in roles:
            raise HTTPException(403, "Permission nahi hai")
        return user
    return check