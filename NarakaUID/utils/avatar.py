from __future__ import annotations

from typing import Final

from PIL import Image

from gsuid_core.logger import logger
from gsuid_core.models import Event
from gsuid_core.utils.image.image_tools import get_event_avatar

AVATAR_SIZE: Final[int] = 256


async def viewer_avatar(ev: Event) -> Image.Image | None:
    """查询者本人的平台头像：QQ 绑定就是 QQ 头像，其它适配器走各自 sender 头像。

    头像只是面板装饰，取不到就返回 None，由面板退回游戏内头像。
    """
    try:
        image = await get_event_avatar(ev)
    except Exception as exc:  # noqa: BLE001 - 头像失败不能影响查询本身
        logger.warning(f"[NarakaUID] 获取查询者头像失败：{exc}")
        return None
    if image is None:
        return None
    piece = image.convert("RGBA")
    if piece.width > AVATAR_SIZE or piece.height > AVATAR_SIZE:
        piece = piece.resize((AVATAR_SIZE, AVATAR_SIZE), Image.Resampling.LANCZOS)
    return piece
