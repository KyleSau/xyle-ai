from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.security import pin as pin_service

router = APIRouter(prefix="/api/security/lock", tags=["security"])


class SetPinRequest(BaseModel):
    pin: str
    current_pin: str | None = None


class VerifyRequest(BaseModel):
    pin: str


class ChangePinRequest(BaseModel):
    current_pin: str
    new_pin: str


class ConfigRequest(BaseModel):
    enabled: bool | None = None
    lock_timeout_seconds: int | None = None
    current_pin: str | None = None


class DisableRequest(BaseModel):
    current_pin: str


@router.get("/status")
def lock_status() -> dict:
    return pin_service.get_status()


@router.post("/set-pin")
def lock_set_pin(req: SetPinRequest) -> dict:
    try:
        return pin_service.set_pin(req.pin, current_pin=req.current_pin)
    except pin_service.PinError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/verify")
def lock_verify(req: VerifyRequest) -> dict:
    try:
        return pin_service.verify_pin(req.pin)
    except pin_service.PinError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/change-pin")
def lock_change_pin(req: ChangePinRequest) -> dict:
    try:
        return pin_service.change_pin(req.current_pin, req.new_pin)
    except pin_service.PinError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/config")
def lock_config(req: ConfigRequest) -> dict:
    try:
        return pin_service.set_config(
            enabled=req.enabled,
            lock_timeout_seconds=req.lock_timeout_seconds,
            current_pin=req.current_pin,
        )
    except pin_service.PinError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/disable")
def lock_disable(req: DisableRequest) -> dict:
    try:
        return pin_service.disable(req.current_pin)
    except pin_service.PinError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
