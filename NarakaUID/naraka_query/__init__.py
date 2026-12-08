from __future__ import annotations

from gsuid_core.sv import SV
from gsuid_core.bot import Bot
from gsuid_core.models import Event

from ..utils.api import (
    HeyboxError,
    get_home,
    get_hero_list,
    get_hero_trend,
    get_match_list,
    get_leaderboards,
    get_match_detail,
    get_hero_statistic,
    get_weapon_statistic,
    get_hero_leaderboards,
)
from ..utils.help import help_panel
from ..utils.reply import (
    NOT_LOGGED_IN,
    send_image,
    role_target,
    send_notice,
    parse_target,
    require_session,
)
from ..utils.avatar import viewer_avatar
from ..utils.heroes import hero_id
from ..utils.panels import (
    hero_panel,
    home_panel,
    trend_panel,
    weapon_panel,
    hero_list_panel,
    match_list_panel,
    leaderboard_panel,
    match_detail_panel,
    hero_leaderboard_panel,
)
from ..utils.resolve import MATCH_LIMIT, resolve_match_id
from ..utils.teammates import attach_teammates

sv_detail = SV("NarakaUID·详情", priority=4)
sv_query = SV("NarakaUID·查询", priority=5)


@sv_query.on_fullmatch("帮助", block=True)
async def show_help(bot: Bot, ev: Event) -> None:
    await bot.send(await help_panel())


@sv_query.on_command("信息", block=True)
async def show_home(bot: Bot, ev: Event) -> None:
    session = await require_session()
    if session is None:
        await send_notice(bot, NOT_LOGGED_IN, "未登录")
        return
    try:
        async with role_target(session, *parse_target(ev.text)) as target:
            data = await get_home(session, target[0], target[1])
            mates = await attach_teammates(
                session,
                data.role_id or target[0],
                data.server or target[1],
                data.matches[:5],
            )
    except HeyboxError as exc:
        await send_notice(bot, str(exc), "查询失败")
        return
    await send_image(bot, await home_panel(data, await viewer_avatar(ev), mate_hint=not mates))


@sv_query.on_command("对局", block=True)
async def show_matches(bot: Bot, ev: Event) -> None:
    session = await require_session()
    if session is None:
        await send_notice(bot, NOT_LOGGED_IN, "未登录")
        return
    try:
        async with role_target(session, *parse_target(ev.text)) as target:
            data = await get_match_list(session, target[0], target[1], limit=MATCH_LIMIT)
            mates = await attach_teammates(session, target[0], target[1], data.match_list)
    except HeyboxError as exc:
        await send_notice(bot, str(exc), "查询失败")
        return
    await send_image(bot, await match_list_panel(data, await viewer_avatar(ev), mate_hint=not mates))


@sv_detail.on_prefix("详情", block=True)
async def show_match_detail(bot: Bot, ev: Event) -> None:
    session = await require_session()
    if session is None:
        await send_notice(bot, NOT_LOGGED_IN, "未登录")
        return
    parts = ev.text.split(maxsplit=1)
    value = parts[0] if parts else "1"
    try:
        async with role_target(session, *parse_target(parts[1] if len(parts) > 1 else "")) as target:
            match_id = await resolve_match_id(session, value, target[0], target[1])
            data = await get_match_detail(session, match_id)
    except HeyboxError as exc:
        await send_notice(bot, str(exc), "查询失败")
        return
    await send_image(bot, await match_detail_panel(data, await viewer_avatar(ev)))


@sv_query.on_command("英雄", block=True)
async def show_heroes(bot: Bot, ev: Event) -> None:
    session = await require_session()
    if session is None:
        await send_notice(bot, NOT_LOGGED_IN, "未登录")
        return
    try:
        async with role_target(session, *parse_target(ev.text)) as target:
            data = await get_hero_list(session, target[0], target[1])
    except HeyboxError as exc:
        await send_notice(bot, str(exc), "查询失败")
        return
    await send_image(bot, await hero_list_panel(data, await viewer_avatar(ev)))


@sv_detail.on_prefix("英雄数据", block=True)
async def show_hero_statistic(bot: Bot, ev: Event) -> None:
    session = await require_session()
    if session is None:
        await send_notice(bot, NOT_LOGGED_IN, "未登录")
        return
    parts = ev.text.split(maxsplit=1)
    if not parts:
        await send_notice(bot, "用法：nb英雄数据 <英雄名> [昵称]\n英雄名直接发，比如 胡桃", "参数错误")
        return
    try:
        hero = await hero_id(session, parts[0])
        async with role_target(session, *parse_target(parts[1] if len(parts) > 1 else "")) as target:
            data = await get_hero_statistic(session, hero, target[0], target[1])
    except HeyboxError as exc:
        await send_notice(bot, str(exc), "查询失败")
        return
    await send_image(bot, await hero_panel(data))


@sv_query.on_command("武器", block=True)
async def show_weapons(bot: Bot, ev: Event) -> None:
    session = await require_session()
    if session is None:
        await send_notice(bot, NOT_LOGGED_IN, "未登录")
        return
    try:
        async with role_target(session, *parse_target(ev.text)) as target:
            data = await get_weapon_statistic(session, target[0], target[1])
    except HeyboxError as exc:
        await send_notice(bot, str(exc), "查询失败")
        return
    await send_image(bot, await weapon_panel(data, "武器统计"))


@sv_query.on_command("排行", block=True)
async def show_leaderboards(bot: Bot, ev: Event) -> None:
    session = await require_session()
    if session is None:
        await send_notice(bot, NOT_LOGGED_IN, "未登录")
        return
    args = ev.text.split()
    battle_tid = args[0] if args else ""
    boards_type = args[1] if len(args) > 1 else "rank_score"
    try:
        data = await get_leaderboards(session, battle_tid, boards_type)
    except HeyboxError as exc:
        await send_notice(bot, str(exc), "查询失败")
        return
    await send_image(bot, await leaderboard_panel(data))


@sv_query.on_command("英雄榜", block=True)
async def show_hero_leaderboards(bot: Bot, ev: Event) -> None:
    session = await require_session()
    if session is None:
        await send_notice(bot, NOT_LOGGED_IN, "未登录")
        return
    args = ev.text.split()
    battle_tid = args[0] if args else ""
    level = args[1] if len(args) > 1 else "4500"
    try:
        data = await get_hero_leaderboards(session, battle_tid, level)
    except HeyboxError as exc:
        await send_notice(bot, str(exc), "查询失败")
        return
    await send_image(bot, await hero_leaderboard_panel(data))


@sv_detail.on_prefix("趋势", block=True)
async def show_hero_trend(bot: Bot, ev: Event) -> None:
    session = await require_session()
    if session is None:
        await send_notice(bot, NOT_LOGGED_IN, "未登录")
        return
    args = ev.text.split()
    if not args:
        await send_notice(bot, "用法：nb趋势 <英雄名>\n英雄名直接发，比如 胡桃", "参数错误")
        return
    battle_tid = args[1] if len(args) > 1 else ""
    level = args[2] if len(args) > 2 else "4500"
    try:
        hero = await hero_id(session, args[0])
        data = await get_hero_trend(session, hero, battle_tid, level)
    except HeyboxError as exc:
        await send_notice(bot, str(exc), "查询失败")
        return
    await send_image(bot, await trend_panel(data))
