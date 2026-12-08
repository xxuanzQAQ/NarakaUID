from __future__ import annotations

import io
import uuid
from typing import Final

import qrcode
from pydantic import Field

from gsuid_core.pool import to_thread

from .api import BASE_URL, HeyboxSession
from .models import HeyboxModel
from .resource.RESOURCE_PATH import SESSION_PATH

QR_POLL_INTERVAL: Final[float] = 2.0
QR_MAX_POLLS: Final[int] = 60
QR_WEB_PATH: Final[str] = "/account/heybox_pc/qr_login_web"


class SessionFile(HeyboxModel):
    heybox_id: str = ""
    pkey: str = ""
    device_id: str = ""
    cookies: dict[str, str] = Field(default_factory=dict)


_SESSION: HeyboxSession | None = None


def _write_session(session: HeyboxSession) -> None:
    SESSION_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = SessionFile(
        heybox_id=session.heybox_id,
        pkey=session.pkey,
        device_id=session.device_id,
        cookies=session.cookies,
    )
    SESSION_PATH.write_text(payload.model_dump_json(indent=2), encoding="utf-8")
    SESSION_PATH.chmod(0o600)


@to_thread
def _load_session() -> HeyboxSession:
    if not SESSION_PATH.exists():
        session = HeyboxSession(device_id=uuid.uuid4().hex)
        _write_session(session)
        return session
    data = SessionFile.model_validate_json(SESSION_PATH.read_text(encoding="utf-8"))
    session = HeyboxSession(
        heybox_id=data.heybox_id,
        pkey=data.pkey,
        device_id=data.device_id or uuid.uuid4().hex,
        cookies=dict(data.cookies),
    )
    if not data.device_id:
        _write_session(session)
    return session


@to_thread
def _save_session(session: HeyboxSession) -> None:
    _write_session(session)


@to_thread
def _clear_session() -> None:
    if SESSION_PATH.exists():
        SESSION_PATH.unlink()


async def load_session() -> HeyboxSession:
    global _SESSION
    if _SESSION is None:
        _SESSION = await _load_session()
    return _SESSION


async def save_session(session: HeyboxSession) -> None:
    global _SESSION
    _SESSION = session
    await _save_session(session)


async def clear_session() -> None:
    global _SESSION
    if _SESSION is None:
        _SESSION = await _load_session()
    _SESSION = HeyboxSession(device_id=_SESSION.device_id)
    await _clear_session()
    await _save_session(_SESSION)


def qr_content(qr_token: str) -> str:
    return f"{BASE_URL}{QR_WEB_PATH}?app=heybox_pc&qr={qr_token}"


@to_thread
def render_qr_png(content: str) -> bytes:
    buffer = io.BytesIO()
    qrcode.make(content).save(buffer)
    return buffer.getvalue()
