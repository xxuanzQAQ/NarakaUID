from __future__ import annotations

from typing import Final, AsyncIterator
from contextlib import asynccontextmanager

from PIL import Image

from gsuid_core.bot import Bot
from gsuid_core.models import Event
from gsuid_core.segment import MessageSegment
from gsuid_core.utils.image.convert import convert_img

from .api import DEFAULT_SERVER, HeyboxSession, is_role_id
from .cards import notice_panel
from .resolve import temporary_role
from .session import load_session

NOT_LOGGED_IN = "尚未登录小黑盒，请先发送 nb登录"
SERVERS: Final[frozenset[str]] = frozenset({"163", "164", "166", "167", "168"})


async def send_image(bot: Bot, image: Image.Image) -> None:
    await bot.send(MessageSegment.image(await convert_img(image)))


async def send_notice(bot: Bot, message: str, title: str = "操作未完成") -> None:
    await send_image(bot, await notice_panel(message, title))


async def send_login_image(bot: Bot, ev: Event, image: Image.Image) -> None:
    message = MessageSegment.image(await convert_img(image))
    if ev.user_type == "direct":
        await bot.send(message)
        return
    await bot.target_send(message, "direct", ev.user_id)
    await send_notice(bot, "二维码已私聊发送，请在私聊中扫码", "请查看私聊")


async def require_session() -> HeyboxSession | None:
    session = await load_session()
    return session if session.is_logged_in else None


def parse_target(text: str) -> tuple[str, str]:
    args = text.split()
    if len(args) > 1 and args[-1] in SERVERS:
        value = " ".join(args[:-1])
        server = args[-1]
    else:
        value = text.strip()
        server = ""
    if is_role_id(value):
        tail = value[-3:]
        return value, server or (tail if tail in SERVERS else DEFAULT_SERVER)
    return value, server


@asynccontextmanager
async def role_target(session: HeyboxSession, value: str, server: str) -> AsyncIterator[tuple[str, str]]:
    async with temporary_role(session, value, server) as role:
        yield role
