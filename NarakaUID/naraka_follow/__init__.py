from __future__ import annotations

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event

from ..utils.api import (
    HeyboxError,
    get_friends,
    follow_remove,
    get_match_list,
    get_follow_list,
)
from ..utils.reply import (
    NOT_LOGGED_IN,
    send_image,
    role_target,
    send_notice,
    parse_target,
    require_session,
)
from ..utils.avatar import viewer_avatar
from ..utils.panels import friends_panel, match_list_panel, follow_list_panel
from ..utils.resolve import MATCH_LIMIT, followed_role, follow_by_name
from ..utils.teammates import attach_teammates

sv_follow = SV("NarakaUID·关注", priority=4)


@sv_follow.on_fullmatch("关注列表", block=True)
async def show_follow_list(bot: Bot, ev: Event) -> None:
    session = await require_session()
    if session is None:
        await send_notice(bot, NOT_LOGGED_IN, "未登录")
        return
    try:
        data = await get_follow_list(session)
    except HeyboxError as exc:
        await send_notice(bot, str(exc), "查询失败")
        return
    await send_image(bot, await follow_list_panel(data))


@sv_follow.on_prefix("关注", block=True)
async def add_follow(bot: Bot, ev: Event) -> None:
    session = await require_session()
    if session is None:
        await send_notice(bot, NOT_LOGGED_IN, "未登录")
        return
    if not ev.text.strip():
        await send_notice(bot, "用法：nb关注 <昵称>", "参数错误")
        return
    try:
        data = await follow_by_name(session, *parse_target(ev.text))
    except HeyboxError as exc:
        await send_notice(bot, f"{exc}\n关注位最多 3 个，满了先 nb取关 一个", "关注失败")
        return
    await send_image(bot, await follow_list_panel(data))


@sv_follow.on_prefix("取关", block=True)
async def remove_follow(bot: Bot, ev: Event) -> None:
    session = await require_session()
    if session is None:
        await send_notice(bot, NOT_LOGGED_IN, "未登录")
        return
    value = ev.text.strip()
    if not value:
        await send_notice(bot, "用法：nb取关 <昵称>", "参数错误")
        return
    try:
        player = await followed_role(session, value)
        data = await follow_remove(session, player.role_id, player.server)
    except HeyboxError as exc:
        await send_notice(bot, str(exc), "取关失败")
        return
    await send_image(bot, await follow_list_panel(data))


@sv_follow.on_prefix("近期", block=True)
async def show_recent_matches(bot: Bot, ev: Event) -> None:
    session = await require_session()
    if session is None:
        await send_notice(bot, NOT_LOGGED_IN, "未登录")
        return
    if not ev.text.strip():
        await send_notice(bot, "用法：nb近期 <昵称>", "参数错误")
        return
    try:
        async with role_target(session, *parse_target(ev.text)) as target:
            data = await get_match_list(session, target[0], target[1], limit=MATCH_LIMIT)
            mates = await attach_teammates(session, target[0], target[1], data.match_list)
    except HeyboxError as exc:
        await send_notice(bot, str(exc), "查询失败")
        return
    await send_image(bot, await match_list_panel(data, await viewer_avatar(ev), mate_hint=not mates))


@sv_follow.on_command("好友", block=True)
async def show_friends(bot: Bot, ev: Event) -> None:
    session = await require_session()
    if session is None:
        await send_notice(bot, NOT_LOGGED_IN, "未登录")
        return
    try:
        async with role_target(session, "", ""):
            data = await get_friends(session)
    except HeyboxError as exc:
        await send_notice(bot, str(exc), "查询失败")
        return
    await send_image(bot, await friends_panel(data))
