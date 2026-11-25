"""Edition (Lite / PRO), cabinet sign-in, activation and app version API."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from services.edition_service import get_edition_service, pro_message
from version import APP_VERSION, release_notes

router = APIRouter()


class ActivationRequest(BaseModel):
    key: str


class LoginRequest(BaseModel):
    provider: str


def _cabinet():
    from services.cabinet_client import get_cabinet_client

    return get_cabinet_client()


def _fail(error) -> HTTPException:
    status = 503 if getattr(error, "code", "") == "offline" else 400
    return HTTPException(status_code=status, detail={"code": getattr(error, "code", "error"),
                                                     "message": getattr(error, "message", str(error))})


def _edition_payload() -> dict:
    state = get_edition_service().state().as_dict()
    state["version"] = APP_VERSION
    try:
        state["login"] = _cabinet().login_state()
    except Exception:
        state["login"] = {"status": "idle", "provider": "", "message": "", "account": {}}
    return state


@router.get("/api/edition")
def edition_status():
    return _edition_payload()


@router.post("/api/account/login")
def account_login(payload: LoginRequest):
    from services.cabinet_client import CabinetError

    try:
        return _cabinet().start_login(payload.provider)
    except CabinetError as error:
        raise _fail(error) from error


class PasswordLoginRequest(BaseModel):
    email: str
    password: str


@router.post("/api/account/login/password")
def account_login_password(payload: PasswordLoginRequest):
    from services.cabinet_client import CabinetError

    try:
        return _cabinet().login_password(payload.email, payload.password)
    except CabinetError as error:
        raise _fail(error) from error


@router.get("/api/account/login")
def account_login_status():
    return _cabinet().login_state()


@router.post("/api/account/logout")
def account_logout():
    _cabinet().logout()
    return _edition_payload()


@router.post("/api/edition/activate")
def edition_activate(payload: ActivationRequest):
    from services.cabinet_client import CabinetError

    try:
        _cabinet().activate(payload.key)
    except CabinetError as error:
        raise _fail(error) from error
    return _edition_payload()


@router.post("/api/edition/check")
def edition_check():
    from services.cabinet_client import CabinetError

    try:
        _cabinet().check_status(force=False)
    except CabinetError as error:
        raise _fail(error) from error
    return _edition_payload()


@router.get("/api/version")
def app_version():
    return {"version": APP_VERSION, "release_notes": release_notes()}


def require_feature(feature: str):
    """FastAPI dependency: 403 with a clear PRO message in Lite."""

    def dependency() -> None:
        if not get_edition_service().allows(feature):
            raise HTTPException(status_code=403, detail=pro_message(feature))

    return dependency
